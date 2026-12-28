/** The first visit: says a sentence aloud, plays a tune, and remembers that it was shown. */

import { writable } from 'svelte/store';

const SEEN = 'papadam:guide-seen';

function seen(): boolean {
	try {
		return localStorage.getItem(SEEN) === '1';
	} catch {
		return true;
	}
}
/** Of the person, not of the phone: the next one who logs in is new again */
export const guideSeen = writable(seen());

export function closeGuide(): void {
	try {
		localStorage.setItem(SEEN, '1');
	} catch {
		// Then only for this visit
	}
	guideSeen.set(true);
}

const speech = (): SpeechSynthesis | undefined =>
	(globalThis as { speechSynthesis?: SpeechSynthesis }).speechSynthesis;

/** Browsers know their voices only after a moment */
async function voiceFor(language: string): Promise<SpeechSynthesisVoice | undefined> {
	const find = () =>
		speech()
			?.getVoices()
			.find((v) => v.lang.toLowerCase().split(/[-_]/)[0] === language);
	if (!speech() || find()) return find();
	await new Promise<void>((resolve) => {
		speech()?.addEventListener('voiceschanged', () => resolve(), { once: true });
		setTimeout(resolve, 1_000);
	});
	return find();
}

export const beQuiet = (): void => speech()?.cancel();

/** False when this phone has no voice for the language: a voice of another one only confuses */
export async function say(text: string, language: string): Promise<boolean> {
	beQuiet();
	const voice = await voiceFor(language);
	if (!voice) return false;
	const words = new SpeechSynthesisUtterance(text);
	words.voice = voice;
	words.lang = voice.lang;
	words.rate = 0.9;
	speech()?.speak(words);
	return true;
}

/** Five notes, made here: it works without a network */
export async function playTune(): Promise<void> {
	const context = new AudioContext();
	const NOTE = 0.35;
	const notes = [262, 294, 330, 392, 440];
	notes.forEach((frequency, n) => {
		const tone = new OscillatorNode(context, { type: 'triangle', frequency });
		const loud = new GainNode(context, { gain: 0 });
		const at = context.currentTime + n * NOTE;
		loud.gain.setValueAtTime(0.4, at);
		loud.gain.exponentialRampToValueAtTime(0.001, at + NOTE * 1.5);
		tone.connect(loud).connect(context.destination);
		tone.start(at);
		tone.stop(at + NOTE * 1.5);
	});
	await new Promise((resolve) => setTimeout(resolve, notes.length * NOTE * 1000 + 300));
	await context.close();
}
