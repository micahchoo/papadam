/** Putting the app on the home screen. */

import { writable } from 'svelte/store';

/** Chromium only, and not in lib.dom */
interface InstallEvent extends Event {
	prompt(): Promise<void>;
	userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

export const INSTALL_REFUSED = 'papadam:install-refused';

/** button: the browser can ask. steps: an iPhone, where only the person can do it. */
export const invitation = writable<'button' | 'steps' | null>(null);
let saved: InstallEvent | null = null;

/** Call it early: the browser says only once that it can install. */
export function watchInstall(): void {
	if (
		localStorage.getItem(INSTALL_REFUSED) ||
		window.matchMedia?.('(display-mode: standalone)').matches
	)
		return;
	window.addEventListener('beforeinstallprompt', (event) => {
		event.preventDefault();
		saved = event as InstallEvent;
		invitation.set('button');
	});
	window.addEventListener('appinstalled', () => invitation.set(null));
	const standalone = (navigator as Navigator & { standalone?: boolean }).standalone;
	if (/iPhone|iPad/.test(navigator.userAgent) && !standalone) invitation.set('steps');
}

export async function install(): Promise<void> {
	await saved?.prompt();
	if ((await saved?.userChoice)?.outcome === 'dismissed') refuseInstall();
	saved = null;
	invitation.set(null);
}

/** Do not ask again on this device */
export function refuseInstall(): void {
	localStorage.setItem(INSTALL_REFUSED, '1');
	invitation.set(null);
}
