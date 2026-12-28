import { archive } from '#lib/api.ts';
import type { MediaCreateResponse } from '#lib/api.ts';
import { forgetUpload, sendInParts, untilItWorks, WORTH_PARTS } from '#lib/upload-parts.ts';
import { whileWorking } from '#lib/shared-phone.ts';
import type { Progress } from '#lib/upload-parts.ts';
import { connection, waitsForWifi } from '#lib/outbox.ts';

/** The outbox sends a file in one piece, which servers do not take at every size */
const ONE_PIECE = 90 * 1024 * 1024;

async function untilWifi(signal: AbortSignal): Promise<void> {
	while (await waitsForWifi()) {
		await new Promise<void>((resolve) => {
			// Not every phone tells about a change, so look by itself too
			const timer = setTimeout(resolve, 10_000);
			for (const [target, kind] of [
				[connection(), 'change'],
				[signal, 'abort']
			] as const)
				target?.addEventListener(
					kind,
					() => {
						clearTimeout(timer);
						resolve();
					},
					{ once: true }
				);
		});
		signal.throwIfAborted();
	}
}

/** Send one recording: a large file in parts, a small one at once. The form holds the rest. */
export const sendRecording = (
	file: File,
	form: FormData,
	signal: AbortSignal,
	onprogress: (p: Progress) => void
): Promise<MediaCreateResponse> => whileWorking(send(file, form, signal, onprogress));

async function send(
	file: File,
	form: FormData,
	signal: AbortSignal,
	onprogress: (p: Progress) => void
): Promise<MediaCreateResponse> {
	const later = await waitsForWifi();
	// On mobile data create() puts it into the outbox
	if (file.size <= WORTH_PARTS || (later && file.size <= ONE_PIECE)) {
		form.append('upload', file);
		return (await archive.create(form)).data;
	}
	if (later) {
		onprogress({ share: 0, waiting: true, wifi: true });
		await untilWifi(signal);
	}
	form.append('upload_id', await sendInParts(file, signal, (p) => onprogress({ ...p })));
	// Safe to repeat: the server makes one recording of one upload
	const create = () => archive.create(form);
	const { data } = await untilItWorks(create, signal, (waiting) =>
		onprogress({ share: 1, waiting })
	);
	forgetUpload(file);
	return data;
}
