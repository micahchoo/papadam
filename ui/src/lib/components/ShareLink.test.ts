import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import * as m from '#lib/i18n/messages.js';

vi.mock('#lib/api.ts', () => ({
	shareAddress: (kind: string, uuid: string) => `https://songs.example/share/${kind}/${uuid}/`
}));

import ShareLink from './ShareLink.svelte';

const message = () =>
	new URL(
		screen.getByRole('link', { name: m.share_whatsapp() }).getAttribute('href') ?? ''
	).searchParams.get('text');

describe('ShareLink', () => {
	it('opens WhatsApp with the name and the link that has a preview', () => {
		render(ShareLink, { props: { kind: 'media', uuid: 'u1', name: 'Rain' } });
		expect(message()).toBe('Rain\nhttps://songs.example/share/media/u1/');
	});

	it('keeps a name with signs that have a meaning in an address', () => {
		const name = 'Rain & wind? 100% #1 ಮಳೆ';
		render(ShareLink, { props: { kind: 'exhibit', uuid: 'u2', name } });
		expect(message()).toBe(`${name}\nhttps://songs.example/share/exhibit/u2/`);
	});
});
