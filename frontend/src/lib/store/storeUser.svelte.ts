import { browser } from '$app/environment';
import { baseUrl } from '$lib/constants';
import type { UserType } from '$lib/types/userType';

type StoredUser = { user: UserType; expiresAt: number };

interface LoggedUserStore {
	user: UserType;

	login(email: string, password: string): Promise<boolean>;
	register(user: UserType): Promise<boolean>;
	deleteAccount(email: string): Promise<boolean>;
	logout(): Promise<boolean>;
}

let LOGGED_USER_KEY = 'loggedUser';

function saveUser(user: UserType) {
  if (!browser) return;
  const payload: StoredUser = {
    user,
    expiresAt: Date.now() + 60 * 60 * 1000 * 2
  };
  localStorage.setItem(LOGGED_USER_KEY, JSON.stringify(payload));
}

function readStoredUser(): UserType | null {
  if (!browser) return null;
  const raw = localStorage.getItem(LOGGED_USER_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredUser;
    if (Date.now() > parsed.expiresAt) {
      localStorage.removeItem(LOGGED_USER_KEY);
      return null;
    }
    return parsed.user;
  } catch {
    return null;
  }
}

function clearUser() {
	if (!browser) return;
	localStorage.removeItem(LOGGED_USER_KEY);
}

export const storeLoggedUser: LoggedUserStore = $state({
	user: readStoredUser() ?? {
		ruolo: '',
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
			user.ruolo = 'utente';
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
					ruolo: '',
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
		this.user = { ruolo: '', nome: '', cognome: '', email: '', password: '' };
		clearUser();
		return true;
	}
});
