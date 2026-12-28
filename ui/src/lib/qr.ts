/**
 * A QR code (ISO/IEC 18004) for a short text, such as a link: byte mode, error
 * correction level M, up to 213 bytes. All ten sizes were read back with zbar; the
 * test keeps the pictures the same. After a change, read them with a decoder again.
 */

const ECC_PER_BLOCK = [10, 16, 26, 18, 24, 16, 18, 22, 22, 26];
const BLOCKS = [1, 1, 1, 2, 2, 4, 4, 4, 5, 5];

/** Modules for data and error correction, without the fixed patterns */
function rawModules(version: number): number {
	let count = (16 * version + 128) * version + 64;
	if (version >= 2) {
		const align = Math.floor(version / 7) + 2;
		count -= (25 * align - 10) * align - 55;
		if (version >= 7) count -= 36;
	}
	return count;
}

const at = (list: readonly number[], i: number): number => list[i] ?? 0;

function multiply(x: number, y: number): number {
	let z = 0;
	for (let i = 7; i >= 0; i--) {
		z = (z << 1) ^ ((z >>> 7) * 0x11d);
		z ^= ((y >>> i) & 1) * x;
	}
	return z;
}

/** Reed-Solomon error correction for one block */
function correction(data: readonly number[], degree: number): number[] {
	const divisor = Array<number>(degree).fill(0);
	divisor[degree - 1] = 1;
	let root = 1;
	for (let i = 0; i < degree; i++) {
		for (let j = 0; j < degree; j++)
			divisor[j] = multiply(at(divisor, j), root) ^ at(divisor, j + 1);
		root = multiply(root, 2);
	}
	const rest = Array<number>(degree).fill(0);
	for (const byte of data) {
		const factor = byte ^ at(rest, 0);
		rest.shift();
		rest.push(0);
		divisor.forEach((d, i) => (rest[i] = at(rest, i) ^ multiply(d, factor)));
	}
	return rest;
}

function codewords(bytes: Uint8Array, version: number, room: number): number[] {
	const bits: number[] = [];
	const put = (value: number, length: number) => {
		for (let i = length - 1; i >= 0; i--) bits.push((value >>> i) & 1);
	};
	put(4, 4);
	put(bytes.length, version < 10 ? 8 : 16);
	bytes.forEach((b) => put(b, 8));
	put(0, Math.min(4, room * 8 - bits.length));
	put(0, (8 - (bits.length % 8)) % 8);
	for (let pad = 0xec; bits.length < room * 8; pad ^= 0xec ^ 0x11) put(pad, 8);

	const data = Array.from({ length: room }, (_, i) =>
		bits.slice(i * 8, i * 8 + 8).reduce((n, b) => n * 2 + b, 0)
	);
	const count = at(BLOCKS, version - 1);
	const ecc = at(ECC_PER_BLOCK, version - 1);
	const long = room % count; // the last blocks hold one byte more
	const short = Math.floor(room / count);
	const blocks: number[][] = [];
	for (let i = 0, from = 0; i < count; i++) {
		const size = short + (i >= count - long ? 1 : 0);
		blocks.push(data.slice(from, (from += size)));
	}
	const corrections = blocks.map((b) => correction(b, ecc));
	const mixed: number[] = [];
	for (let i = 0; i <= short; i++) blocks.forEach((b) => i < b.length && mixed.push(at(b, i)));
	for (let i = 0; i < ecc; i++) corrections.forEach((c) => mixed.push(at(c, i)));
	return mixed;
}

/** Rows of dark (true) and light modules, without the empty border of 4 modules. */
export function qrCode(text: string): boolean[][] {
	const bytes = new TextEncoder().encode(text);
	let version = 1;
	let room = 0;
	for (; ; version++) {
		if (version > BLOCKS.length) throw new Error('[dev] too long for a QR code');
		room =
			Math.floor(rawModules(version) / 8) -
			at(ECC_PER_BLOCK, version - 1) * at(BLOCKS, version - 1);
		if (bytes.length + (version < 10 ? 2 : 3) <= room) break;
	}
	const size = version * 4 + 17;
	const grid = Array.from({ length: size }, () => Array<boolean | null>(size).fill(null));
	const set = (x: number, y: number, dark: boolean) => {
		const row = grid[y];
		if (row && x >= 0 && x < size) row[x] = dark;
	};

	for (let i = 0; i < size; i++) {
		set(6, i, i % 2 === 0);
		set(i, 6, i % 2 === 0);
	}
	const square = (cx: number, cy: number, radius: number, light: number[]) => {
		for (let dy = -radius; dy <= radius; dy++)
			for (let dx = -radius; dx <= radius; dx++)
				set(cx + dx, cy + dy, !light.includes(Math.max(Math.abs(dx), Math.abs(dy))));
	};
	for (const [x, y] of [
		[3, 3],
		[size - 4, 3],
		[3, size - 4]
	] as const)
		square(x, y, 4, [2, 4]);
	if (version > 1) {
		const align = Math.floor(version / 7) + 2;
		const step = Math.ceil((version * 4 + 4) / (align * 2 - 2)) * 2;
		const places = [
			6,
			...Array.from({ length: align - 1 }, (_, i) => size - 7 - (align - 2 - i) * step)
		];
		for (const x of places)
			for (const y of places) {
				const corner =
					(x === 6 && y === 6) || (x === 6 && y === size - 7) || (x === size - 7 && y === 6);
				if (!corner) square(x, y, 2, [1]);
			}
	}
	// Level M with mask 0 is always this word
	const format = (i: number) => ((0x5412 >>> i) & 1) === 1;
	for (let i = 0; i <= 5; i++) set(8, i, format(i));
	set(8, 7, format(6));
	set(8, 8, format(7));
	set(7, 8, format(8));
	for (let i = 9; i < 15; i++) set(14 - i, 8, format(i));
	for (let i = 0; i < 8; i++) set(size - 1 - i, 8, format(i));
	for (let i = 8; i < 15; i++) set(8, size - 15 + i, format(i));
	set(8, size - 8, true);
	if (version >= 7) {
		let rest = version;
		for (let i = 0; i < 12; i++) rest = (rest << 1) ^ ((rest >>> 11) * 0x1f25);
		const word = (version << 12) | rest;
		for (let i = 0; i < 18; i++) {
			const [a, b] = [size - 11 + (i % 3), Math.floor(i / 3)];
			set(a, b, ((word >>> i) & 1) === 1);
			set(b, a, ((word >>> i) & 1) === 1);
		}
	}

	const words = codewords(bytes, version, room);
	let bit = 0;
	for (let right = size - 1; right >= 1; right -= 2) {
		if (right === 6) right = 5; // the timing column
		const up = ((right + 1) & 2) === 0;
		for (let step = 0; step < size; step++)
			for (const x of [right, right - 1]) {
				const y = up ? size - 1 - step : step;
				if (grid[y]?.[x] !== null) continue;
				const dark = ((at(words, bit >>> 3) >>> (7 - (bit & 7))) & 1) === 1;
				set(x, y, dark !== ((x + y) % 2 === 0));
				bit++;
			}
	}
	return grid.map((row) => row.map((dark) => dark === true));
}
