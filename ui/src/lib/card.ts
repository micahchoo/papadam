/** A printed card with a QR code opens an account. See users/login_card.py. */

import { resolve } from '$app/paths';

/** After "#": this part of an address never goes to a server, and is in no log */
export const cardAddress = (secret: string): string =>
	`${window.location.origin}${resolve('')}auth/card#${secret}`;

/** The secret in what a camera read, or null when it is another code */
export function secretIn(text: string): string | null {
	return /\/auth\/card#([\w-]{20,})$/.exec(text.trim())?.[1] ?? null;
}

interface CodeReader {
	detect(picture: HTMLVideoElement): Promise<{ rawValue: string }[]>;
}
type CodeReaderClass = new (options: { formats: string[] }) => CodeReader;

/** Only some browsers can read a code themselves. The others leave it to the camera app. */
export function codeReader(): CodeReader | null {
	const Reader = (globalThis as { BarcodeDetector?: CodeReaderClass }).BarcodeDetector;
	const camera =
		typeof (navigator.mediaDevices as MediaDevices | undefined)?.getUserMedia === 'function';
	return Reader && camera ? new Reader({ formats: ['qr_code'] }) : null;
}
