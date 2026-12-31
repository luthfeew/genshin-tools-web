import { authApi } from './api';
import type { User } from './types';

class AuthState {
	user = $state<User | null>(null);
	loaded = $state(false);

	async ensure(): Promise<User | null> {
		if (this.loaded) return this.user;
		return this.refresh();
	}

	async refresh(): Promise<User | null> {
		try {
			this.user = await authApi.me();
		} catch {
			this.user = null;
		} finally {
			this.loaded = true;
		}
		return this.user;
	}

	setUser(user: User | null): void {
		this.user = user;
		this.loaded = true;
	}

	async logout(): Promise<void> {
		try {
			await authApi.logout();
		} catch {
			// ignore network errors on logout
		}
		this.user = null;
		this.loaded = true;
	}
}

export const auth = new AuthState();
