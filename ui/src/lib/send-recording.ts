import { archive } from '$lib/api';
import type { MediaCreateResponse } from '$lib/api';
import { forgetUpload, sendInParts, untilItWorks, WORTH_PARTS } from '$lib/upload-parts';
import { whileWorking } from '$lib/shared-phone';
import type { Progress } from '$lib/upload-parts';

/** Send one recording: a large file in parts, a small one at once. The form holds the rest. */
export const sendRecording = (file: File, form: FormData, signal: AbortSignal, onprogress: (p: Progress) => void): Promise<MediaCreateResponse> =>
	whileWorking(send(file, form, signal, onprogress));

async function send(file: File, form: FormData, signal: AbortSignal, onprogress: (p: Progress) => void): Promise<MediaCreateResponse> {
	if (file.size <= WORTH_PARTS) {
		form.append('upload', file);
		return (await archive.create(form)).data;
	}
	form.append('upload_id', await sendInParts(file, signal, (p) => onprogress({ ...p })));
	// Safe to repeat: the server makes one recording of one upload
	const create = () => archive.create(form);
	const { data } = await untilItWorks(create, signal, (waiting) => onprogress({ share: 1, waiting }));
	forgetUpload(file);
	return data;
}
