/** What a phone reads as "join this Wi-Fi" */
export function wifiCode(name: string, password: string): string {
	const safe = (text: string): string => text.replace(/[\\;,:"]/g, '\\$&');
	return `WIFI:T:${password ? 'WPA' : 'nopass'};S:${safe(name)};${password ? `P:${safe(password)};` : ''};`;
}
