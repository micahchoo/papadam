/** Two players that run together: the second one follows the first. */

type Player = Pick<
	HTMLMediaElement,
	'currentTime' | 'duration' | 'paused' | 'ended' | 'play' | 'pause'
>;

/** Nobody hears a smaller gap, and each jump is heard */
const GAP = 0.25;

/**
 * Bring the second player to where it belongs. ahead: the second of the follower
 * that belongs to the start of the leader; negative when it comes in later.
 */
export function follow(leader: Player, follower: Player, ahead: number): void {
	// The longer one goes on alone
	if (leader.ended) return;
	const wanted = leader.currentTime + ahead;
	if (wanted < 0 || wanted >= (follower.duration || Infinity)) {
		if (!follower.paused) follower.pause();
		return;
	}
	if (Math.abs(follower.currentTime - wanted) > GAP) follower.currentTime = wanted;
	if (leader.paused && !follower.paused) follower.pause();
	// A browser can refuse it; then the next look tries again
	if (!leader.paused && follower.paused) void follower.play().catch(() => undefined);
}

/** The first second at which both can play */
export const startOf = (ahead: number): number => Math.max(0, -ahead);
