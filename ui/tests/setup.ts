import '@testing-library/jest-dom/vitest';
import '@testing-library/svelte/vitest';
import { vi } from 'vitest';

// No real browser storage and no network in unit tests. "new" needs a class.
vi.mock('y-indexeddb', () => ({
	IndexeddbPersistence: class {
		whenSynced = Promise.resolve();
		destroy = vi.fn();
	}
}));

vi.mock('y-websocket', () => ({
	WebsocketProvider: vi.fn(
		class {
			awareness = {
				setLocalState: vi.fn(),
				getLocalState: vi.fn(() => ({
					user_id: 'u1',
					username: 'alice',
					color: '#aed581',
					cursor: 0
				})),
				getStates: vi.fn(() => new Map())
			};
			destroy = vi.fn();
			disconnect = vi.fn();
			connect = vi.fn();
			on = vi.fn();
		}
	)
}));

// It refuses the pretend finger of a test
HTMLElement.prototype.setPointerCapture = () => undefined;
