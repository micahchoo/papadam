import { expect, it } from 'vitest';
import { wifiCode } from './wifi-code';

it('writes a name and a password that a phone can read', () => {
	expect(wifiCode('papadam', 'song song')).toBe('WIFI:T:WPA;S:papadam;P:song song;;');
	expect(wifiCode('open', '')).toBe('WIFI:T:nopass;S:open;;');
});

it('does not let a sign in the name end the name', () => {
	expect(wifiCode('a;b:c', 'x\\y"z,1')).toBe('WIFI:T:WPA;S:a\\;b\\:c;P:x\\\\y\\"z\\,1;;');
});
