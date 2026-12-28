/** The parts of an exhibit with what they show. */

import { annotations, archive } from '#lib/api.ts';
import type { Annotation, ExhibitBlock, MediaStore } from '#lib/api.ts';

export interface Step {
	block: ExhibitBlock;
	recording?: MediaStore;
	note?: Annotation;
}

/** A part that the visitor may not open, or that is gone, stays as an empty step */
export const stepsOf = (blocks: ExhibitBlock[]): Promise<Step[]> =>
	Promise.all(
		blocks.map(async (block): Promise<Step> => {
			try {
				if (block.media_uuid)
					return { block, recording: (await archive.get(block.media_uuid)).data };
				if (block.annotation_uuid)
					return { block, note: (await annotations.get(block.annotation_uuid)).data };
			} catch {
				// As said above
			}
			return { block };
		})
	);

/** A note holds HTML from the editor */
export const plainText = (html: string): string =>
	new DOMParser().parseFromString(html, 'text/html').body.textContent.trim();

export const nameOfStep = ({ recording, note }: Step): string =>
	recording?.name ?? plainText(note?.annotation_text ?? '');
