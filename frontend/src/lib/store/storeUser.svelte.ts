import { browser } from '$app/environment';
import { baseUrl } from '$lib/constants';
import type { UserType } from '$lib/types/userType';

interface LoggedUserStore {
	user: UserType;
	login(email: string, password: string): Promise<boolean>;
	register(user: UserType): Promise<boolean>;
	deleteAccount(email: string): Promise<boolean>;
	logout(): Promise<boolean>;
}

let LOGGED_USER_KEY = 'loggedUser';

function readStoredUser(): UserType | null {
    if (!browser) return null;
    const raw = localStorage.getItem(LOGGED_USER_KEY);
    if (!raw) return null;
    try {
        return JSON.parse(raw) as UserType;
    } catch {
        return null;
    }
}

function saveUser(user: UserType) {
    if (!browser) return;
    localStorage.setItem(LOGGED_USER_KEY, JSON.stringify(user));
}

function clearUser() {
    if (!browser) return;
    localStorage.removeItem(LOGGED_USER_KEY);
}

export const storeLoggedUser: LoggedUserStore = $state({
	user: readStoredUser() ?? {
        nome: '',
        cognome: '',
        email: '',
        password: ''
    },
	async login(email: string, password: string): Promise<boolean> {
		try {
			const response = await fetch(baseUrl + '/AiTravelPlanner/auth/login', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ email, password })
			});
			if (response.ok) {
				const data = await response.json();
				this.user = data;
				saveUser(data);
				return true;
			} else {
				return false;
			}
		} catch (error) {
			console.error('Login error:', error);
			return false;
		}
	},
	async register(user: UserType): Promise<boolean> {
		try {
			const response = await fetch(baseUrl + '/AiTravelPlanner/auth/register', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify(user)
			});
			return response.ok;
		} catch (error) {
			console.error('Registration error:', error);
			return false;
		}
	},
	async deleteAccount(email: string): Promise<boolean> {
		try {
			const response = await fetch(baseUrl + '/AiTravelPlanner/auth/delete', {
				method: 'DELETE',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ email })
			});
			if (response.ok) {
				this.user = {
					nome: '',
					cognome: '',
					email: '',
					password: ''
				};
				clearUser();
				return true;
			} else {
				return false;
			}
		} catch (error) {
			console.error('Account deletion error:', error);
			return false;
		}
	},
	async logout(): Promise<boolean> {
		this.user = { nome: '', cognome: '', email: '', password: '' };
		clearUser();
		return true;
	}
});
