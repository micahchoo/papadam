/** The part of a file to keep, in seconds; null at an end means: no cut there */
export interface Part {
	start: number | null;
	end: number | null;
}
