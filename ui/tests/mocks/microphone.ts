/** A stand-in for the microphone: jsdom has none. */

import { vi } from 'vitest';

export function fakeMicrophone() {
	const mic = {
		mimeType: 'audio/webm',
		refuse: null as Error | null,
		on: 0,
		current: null as FakeRecorder | null,
		isOn: () => mic.on > 0,
		speak: (text: string) => {
			if (mic.current?.state === 'recording')
				mic.current.ondataavailable?.({ data: new Blob([text]) });
		},
		unplug: () => mic.current?.stop()
	};

	class FakeRecorder {
		static isTypeSupported = () => false;
		state = 'inactive';
		mimeType = mic.mimeType;
		ondataavailable: ((e: { data: Blob }) => void) | null = null;
		onstop: (() => void) | null = null;
		constructor() {
			mic.current = this;
		}
		start() {
			this.state = 'recording';
		}
		pause() {
			this.state = 'paused';
		}
		resume() {
			this.state = 'recording';
		}
		stop() {
			this.state = 'inactive';
			this.onstop?.();
		}
	}

	vi.stubGlobal('MediaRecorder', FakeRecorder);
	vi.stubGlobal('navigator', {
		mediaDevices: {
			getUserMedia: () => {
				if (mic.refuse) return Promise.reject(mic.refuse);
				mic.on += 1;
				return Promise.resolve({ getTracks: () => [{ stop: () => (mic.on -= 1) }] });
			}
		}
	});
	return mic;
}
