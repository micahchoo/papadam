/** Turn a photo of paper, and make faded writing clear. All on this device. */

const MOST = 2600;

/**
 * Paper is never equally bright: a lamp or a hand makes shadows. Each point is
 * compared with the paper around it, so shadows go and the ink stays.
 */
export function clearWriting(pixels: Uint8ClampedArray, width: number, height: number): void {
	const cell = Math.max(8, Math.round(Math.max(width, height) / 40));
	const cols = Math.ceil(width / cell);
	const rows = Math.ceil(height / cell);
	const light = (i: number): number =>
		0.3 * (pixels[i] ?? 0) + 0.59 * (pixels[i + 1] ?? 0) + 0.11 * (pixels[i + 2] ?? 0);

	// The paper is the bright part of each cell
	const paper = new Float32Array(cols * rows);
	for (let r = 0; r < rows; r++) {
		for (let c = 0; c < cols; c++) {
			const seen: number[] = [];
			for (let y = r * cell; y < Math.min(height, (r + 1) * cell); y += 2) {
				for (let x = c * cell; x < Math.min(width, (c + 1) * cell); x += 2)
					seen.push(light((y * width + x) * 4));
			}
			seen.sort((a, b) => a - b);
			paper[r * cols + c] = seen[Math.floor(seen.length * 0.85)] ?? 255;
		}
	}
	const at = (r: number, c: number): number =>
		paper[Math.min(rows - 1, Math.max(0, r)) * cols + Math.min(cols - 1, Math.max(0, c))] ?? 255;

	for (let y = 0; y < height; y++) {
		const fr = y / cell - 0.5;
		const r = Math.floor(fr);
		for (let x = 0; x < width; x++) {
			const fc = x / cell - 0.5;
			const c = Math.floor(fc);
			const [dy, dx] = [fr - r, fc - c];
			const around =
				(at(r, c) * (1 - dx) + at(r, c + 1) * dx) * (1 - dy) +
				(at(r + 1, c) * (1 - dx) + at(r + 1, c + 1) * dx) * dy;
			const i = (y * width + x) * 4;
			// 0.55 of the paper is full ink, 0.95 is clean paper
			const value = ((light(i) / Math.max(around, 1) - 0.55) / 0.4) * 255;
			pixels[i] = pixels[i + 1] = pixels[i + 2] = value;
		}
	}
}

/** A new file, turned by quarters to the right. Null when this browser cannot read the picture. */
export async function changePaper(
	file: File,
	quarters: number,
	clear: boolean
): Promise<File | null> {
	try {
		const picture = await createImageBitmap(file);
		const scale = Math.min(1, MOST / Math.max(picture.width, picture.height));
		const [w, h] = [Math.round(picture.width * scale), Math.round(picture.height * scale)];
		const canvas = document.createElement('canvas');
		[canvas.width, canvas.height] = quarters % 2 ? [h, w] : [w, h];
		const pen = canvas.getContext('2d');
		if (!pen) return null;
		pen.translate(canvas.width / 2, canvas.height / 2);
		pen.rotate((quarters * Math.PI) / 2);
		pen.drawImage(picture, -w / 2, -h / 2, w, h);
		if (clear) {
			const image = pen.getImageData(0, 0, canvas.width, canvas.height);
			clearWriting(image.data, canvas.width, canvas.height);
			pen.putImageData(image, 0, 0);
		}
		const blob = await new Promise<Blob | null>((resolve) =>
			canvas.toBlob(resolve, 'image/jpeg', 0.9)
		);
		return (
			blob && new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' })
		);
	} catch {
		return null;
	}
}
