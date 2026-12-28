/** Old recorders write names that the browser does not know */
const KNOWN =
	/\.(jpe?g|png|webp|mp3|wav|m4a|aac|ogg|oga|opus|flac|amr|3gp|3ga|wma|aif|aiff|mp4|m4v|mov|avi|mkv|webm|mpg|mpeg|mts|wmv)$/i;

export const isRecording = (file: File): boolean =>
	// A Mac puts a hidden "._song.mp3" next to each song on a card
	!file.name.startsWith('.') && (/^(audio|video|image)\//.test(file.type) || KNOWN.test(file.name));

/** "Old_songs.mp3" becomes "Old songs" */
export const nameOf = (file: File): string =>
	file.name
		.replace(/\.[^.]+$/, '')
		.replaceAll('_', ' ')
		.trim()
		.slice(0, 300) || file.name.slice(0, 300);

/** Two files with this in common are the same recording */
export const markOf = (name: string, size: number): string => `${size} ${name}`;
