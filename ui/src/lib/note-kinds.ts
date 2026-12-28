import type { AnnotationType } from '#lib/api.ts';
import * as m from '#lib/i18n/messages.js';

const NAMES: Record<AnnotationType, () => string> = {
	text: m.note_kind_text,
	image: m.note_kind_image,
	audio: m.note_kind_audio,
	video: m.note_kind_video,
	media_ref: m.note_kind_media_ref
};

/** The kind of a note in the language of the screens */
export const kindName = (kind: AnnotationType): string => NAMES[kind]();
