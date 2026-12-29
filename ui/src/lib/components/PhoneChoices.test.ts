import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/dom';
import * as m from '#lib/i18n/messages.js';

/** What the browser says about the network */
class Connection extends EventTarget {
	constructor(public saveData: boolean) {
		super();
	}
	becomes(saveData: boolean): void {
		this.saveData = saveData;
		this.dispatchEvent(new Event('change'));
	}
}

/** The app starts again on this phone, with what it has stored */
async function open(connection?: object): Promise<HTMLInputElement> {
	document.body.innerHTML = '';
	vi.resetModules();
	Object.defineProperty(navigator, 'connection', { value: connection, configurable: true });
	// Of the same start as the component, else each has a Svelte of its own
	const { render } = await import('@testing-library/svelte');
	const { default: PhoneChoices } = await import('./PhoneChoices.svelte');
	render(PhoneChoices);
	return screen.getByLabelText<HTMLInputElement>(m.phone_low());
}
const reason = () => screen.queryByText(m.phone_low_by_phone());

beforeEach(() => localStorage.clear());

describe('"use little data" when nobody chose', () => {
	it('is off in a browser that tells nothing about the network', async () => {
		expect((await open()).checked).toBe(false);
		expect(reason()).toBeNull();
	});

	it('is on while the phone saves data, says why, and follows the phone', async () => {
		const phone = new Connection(true);
		const low = await open(phone);
		expect(low.checked).toBe(true);
		expect(reason()).not.toBeNull();
		phone.becomes(false);
		await waitFor(() => expect(low.checked).toBe(false));
		expect(reason()).toBeNull();
		phone.becomes(true);
		await waitFor(() => expect(low.checked).toBe(true));
		// Nobody chose: the next visit on another network must be free to differ
		expect((await open(new Connection(false))).checked).toBe(false);
	});

	it('works in an older browser that cannot tell about a change', async () => {
		expect((await open({ saveData: true })).checked).toBe(true);
	});
});

describe('"use little data" when a person chose', () => {
	it('stays off, though the phone saves data', async () => {
		await fireEvent.click(await open(new Connection(true)));
		expect(reason()).toBeNull();
		const phone = new Connection(true);
		const low = await open(phone);
		expect(low.checked).toBe(false);
		phone.becomes(false);
		phone.becomes(true);
		await Promise.resolve();
		expect(low.checked).toBe(false);
	});

	it('stays on, though the phone does not save data', async () => {
		await fireEvent.click(await open(new Connection(false)));
		const low = await open(new Connection(false));
		expect(low.checked).toBe(true);
		expect(reason()).toBeNull();
	});

	it('is still on for a person who chose that in an older version', async () => {
		localStorage.setItem('papadam:low-data', '1');
		expect((await open(new Connection(true))).checked).toBe(true);
		expect(reason()).toBeNull();
	});
});
