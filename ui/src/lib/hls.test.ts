import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { attachHls as Attach } from '#lib/hls.ts';

const STREAM = 'https://cdn.example.com/stream/master.m3u8';
const FILE = 'https://cdn.example.com/video.mp4';

/** Stands in for the library, and remembers which player got which stream */
class Library {
	static players: Library[] = [];
	static supported = true;
	static Events = { ERROR: 'hlsError' };
	static isSupported = (): boolean => Library.supported;
	static DefaultConfig = { maxMaxBufferLength: 600 };

	url = '';
	media: HTMLMediaElement | null = null;
	autoLevelCapping = -1;
	fail: (event: string, data: { fatal: boolean; type: string }) => void = () => undefined;
	config: Record<string, unknown> & { maxMaxBufferLength: number };

	constructor(config: Record<string, unknown>) {
		this.config = { ...Library.DefaultConfig, ...config };
		Library.players.push(this);
	}
	loadSource(url: string): void {
		this.url = url;
		// The real one also forgets the limit with each new stream
		this.autoLevelCapping = -1;
	}
	attachMedia(media: HTMLMediaElement): void {
		this.media = media;
	}
	on(_event: string, listener: Library['fail']): void {
		this.fail = listener;
	}
	destroy(): void {
		this.media = null;
	}
}

const player = (): HTMLMediaElement => document.createElement('audio');
/** What a person can hear from this element through the library */
const streamOf = (el: HTMLMediaElement): string | undefined =>
	Library.players.find((p) => p.media === el)?.url;
const streams = (el: HTMLMediaElement, url = STREAM): Promise<void> =>
	vi.waitFor(() => expect(streamOf(el)).toBe(url));

const arrives = vi.fn(() => ({ default: Library }));
let attachHls: typeof Attach;
let lowData: { set: (on: boolean) => void };

beforeEach(async () => {
	Library.players = [];
	Library.supported = true;
	arrives.mockClear();
	localStorage.clear();
	vi.stubGlobal('MediaSource', class {});
	HTMLMediaElement.prototype.load = vi.fn();
	// Each test is a page that was just opened: the library is not there yet
	vi.resetModules();
	vi.doMock('hls.js', arrives);
	({ attachHls } = await import('#lib/hls.ts'));
	({ lowData } = await import('#lib/this-phone.ts'));
	return () => vi.unstubAllGlobals();
});

describe('attachHls', () => {
	it('plays a stream through the library', async () => {
		const el = player();
		attachHls(el, STREAM);
		await streams(el);
		expect(el).not.toHaveAttribute('src');
	});

	it.each([FILE, ''])('gives "%s" to the element at once, without the library', async (url) => {
		const el = player();
		const { destroy } = attachHls(el, url);
		expect(el.getAttribute('src')).toBe(url);
		destroy();
		await new Promise((done) => setTimeout(done));
		expect(el.getAttribute('src')).toBe(url);
		expect(arrives).not.toHaveBeenCalled();
	});

	it('leaves the stream to a browser that has nothing the library needs', () => {
		vi.unstubAllGlobals();
		const el = player();
		attachHls(el, STREAM);
		expect(el.src).toBe(STREAM);
		expect(arrives).not.toHaveBeenCalled();
	});

	it('uses the library on an iPhone, which has only ManagedMediaSource', async () => {
		vi.unstubAllGlobals();
		vi.stubGlobal('ManagedMediaSource', class {});
		const el = player();
		attachHls(el, STREAM);
		await streams(el);
	});

	it('leaves the stream to the browser when the library says that it cannot play here', async () => {
		Library.supported = false;
		const el = player();
		attachHls(el, STREAM);
		await vi.waitFor(() => expect(el.src).toBe(STREAM));
		expect(streamOf(el)).toBeUndefined();
	});

	it.each([
		[undefined, -1],
		[0, 0],
		[Infinity, Infinity]
	])('starts at the quality that was asked for (%s)', async (asked, level) => {
		const el = player();
		attachHls(el, STREAM, asked);
		await streams(el);
		expect(Library.players[0]?.config).toMatchObject({ startLevel: level });
	});

	/** The largest quality that this element may fetch (-1: any), and how far ahead */
	const limits = (
		el: HTMLMediaElement
	): Partial<Record<'quality' | 'ahead', number | undefined>> => {
		const p = Library.players.find((x) => x.media === el);
		return { quality: p?.autoLevelCapping, ahead: p?.config.maxMaxBufferLength };
	};
	const normal = { quality: -1, ahead: Library.DefaultConfig.maxMaxBufferLength };
	const press = (el: HTMLMediaElement): boolean => el.dispatchEvent(new Event('play'));

	describe('before a person presses play', () => {
		/** Seconds in the shortest full piece that the server makes. A second piece comes
		 * when the first one is shorter than the limit. */
		const PIECE = 9.98;

		it('fetches one piece, and the rest after the press', async () => {
			const el = player();
			attachHls(el, STREAM);
			await streams(el);
			expect(limits(el).ahead).toBeLessThan(PIECE);
			press(el);
			expect(limits(el)).toEqual(normal);
		});

		it('does not fetch the first piece twice to measure the line', async () => {
			const el = player();
			attachHls(el, STREAM);
			await streams(el);
			expect(Library.players[0]?.config).toMatchObject({ testBandwidth: false });
		});

		it('still fetches one piece when a person looks for a place', async () => {
			const el = player();
			attachHls(el, STREAM);
			await streams(el);
			el.dispatchEvent(new Event('seeking'));
			el.dispatchEvent(new Event('seeked'));
			expect(limits(el).ahead).toBeLessThan(PIECE);
		});

		it('knows a press that came before the library', async () => {
			const el = player();
			attachHls(el, STREAM);
			vi.spyOn(el, 'paused', 'get').mockReturnValue(false);
			press(el);
			await streams(el);
			expect(limits(el)).toEqual(normal);
		});

		it('waits again for a press when the next recording comes', async () => {
			const el = player();
			const { destroy } = attachHls(el, STREAM);
			await streams(el);
			press(el);
			destroy();
			attachHls(el, 'https://cdn.example.com/b/master.m3u8');
			await streams(el, 'https://cdn.example.com/b/master.m3u8');
			expect(limits(el).ahead).toBeLessThan(PIECE);
		});

		it('keeps the limits of a phone that uses little data, also after the press', async () => {
			const el = player();
			lowData.set(true);
			attachHls(el, STREAM);
			await streams(el);
			expect(limits(el).quality).toBe(0);
			expect(limits(el).ahead).toBeLessThan(PIECE);
			press(el);
			expect(limits(el).quality).toBe(0);
			expect(limits(el).ahead).toBeGreaterThan(PIECE);
			expect(limits(el).ahead).toBeLessThan(normal.ahead);
		});

		it('leaves a stream alone that was closed', async () => {
			const el = player();
			const { destroy } = attachHls(el, STREAM);
			await streams(el);
			const before = Library.players[0]?.config.maxMaxBufferLength;
			destroy();
			press(el);
			expect(Library.players[0]?.config.maxMaxBufferLength).toBe(before);
		});
	});

	describe('on a phone that uses little data', () => {
		it('stays at the smallest stream, and fetches less ahead', async () => {
			const el = player();
			lowData.set(true);
			attachHls(el, STREAM, Infinity);
			await streams(el);
			expect(Library.players[0]?.config).toMatchObject({ startLevel: 0 });
			expect(limits(el).quality).toBe(0);
			expect(limits(el).ahead).toBeLessThan(normal.ahead);
		});

		it('has no limit when the phone does not ask for it', async () => {
			const el = player();
			attachHls(el, STREAM);
			await streams(el);
			press(el);
			expect(limits(el)).toEqual(normal);
		});

		it('follows the choice while a stream plays', async () => {
			const el = player();
			attachHls(el, STREAM);
			await streams(el);
			press(el);
			lowData.set(true);
			expect(limits(el).quality).toBe(0);
			expect(limits(el).ahead).toBeLessThan(normal.ahead);
			lowData.set(false);
			expect(limits(el)).toEqual(normal);
		});

		it('leaves a stream alone that was closed', async () => {
			const el = player();
			const { destroy } = attachHls(el, STREAM);
			await streams(el);
			destroy();
			lowData.set(true);
			expect(Library.players[0]?.autoLevelCapping).toBe(-1);
		});
	});

	it('stops the stream when it is destroyed', async () => {
		const el = player();
		const { destroy } = attachHls(el, STREAM);
		await streams(el);
		destroy();
		expect(streamOf(el)).toBeUndefined();
	});

	it('tells about an error that ends the stream, and only about that', async () => {
		const el = player();
		const onError = vi.fn();
		attachHls(el, STREAM, undefined, onError);
		await streams(el);
		Library.players[0]?.fail('hlsError', { fatal: false, type: 'networkError' });
		expect(onError).not.toHaveBeenCalled();
		Library.players[0]?.fail('hlsError', { fatal: true, type: 'networkError' });
		expect(onError).toHaveBeenCalledExactlyOnceWith('Playback error: networkError');
	});

	it('does not touch a player that was closed before the library arrived', async () => {
		const [closed, open] = [player(), player()];
		const onError = vi.fn();
		attachHls(closed, STREAM, undefined, onError).destroy();
		attachHls(open, STREAM);
		await streams(open);
		expect(Library.players).toHaveLength(1);
		expect(closed).not.toHaveAttribute('src');
		expect(onError).not.toHaveBeenCalled();
	});

	it('plays only the last one when the recording changes before the library arrives', async () => {
		const el = player();
		attachHls(el, STREAM).destroy();
		attachHls(el, 'https://cdn.example.com/b/master.m3u8');
		await streams(el, 'https://cdn.example.com/b/master.m3u8');
		expect(Library.players).toHaveLength(1);
	});

	it('leaves the file alone that came after a stream', async () => {
		const [el, other] = [player(), player()];
		attachHls(el, STREAM).destroy();
		attachHls(el, FILE);
		attachHls(other, STREAM);
		await streams(other);
		expect(el.src).toBe(FILE);
		expect(streamOf(el)).toBeUndefined();
	});

	it('does not let the recording from before play while the library is on its way', async () => {
		const el = player();
		attachHls(el, FILE).destroy();
		attachHls(el, STREAM);
		expect(el).not.toHaveAttribute('src');
		await streams(el);
	});

	describe('when the library does not arrive', () => {
		beforeEach(() => {
			vi.doMock('hls.js', () => {
				throw new Error('offline');
			});
		});

		it('says so, and the original file can play', async () => {
			const el = player();
			attachHls(el, STREAM, undefined, () => attachHls(el, FILE));
			await vi.waitFor(() => expect(el.src).toBe(FILE));
		});

		it('is silent for a player that was closed', async () => {
			const [closed, open] = [vi.fn(), vi.fn()];
			attachHls(player(), STREAM, undefined, closed).destroy();
			attachHls(player(), STREAM, undefined, open);
			await vi.waitFor(() => expect(open).toHaveBeenCalledOnce());
			expect(closed).not.toHaveBeenCalled();
		});
	});
});
