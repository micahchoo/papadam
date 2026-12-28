import type { Annotation } from '#lib/api.ts';

/** One note and everything said below it: each answer directly after what it answers. */
export function inOrder(notes: Annotation[], first: string): Annotation[] {
	const seen = new Set<number>();
	const follow = (note: Annotation): Annotation[] => {
		if (seen.has(note.id)) return [];
		seen.add(note.id);
		const answers = notes.filter((n) => n.reply_to === note.id);
		return [
			note,
			...answers.sort((a, b) => a.created_at.localeCompare(b.created_at)).flatMap(follow)
		];
	};
	return notes.filter((n) => n.uuid === first).flatMap(follow);
}
