<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import type { UserType } from '$lib/types/userType';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';

	onMount(() => {
		if (storeLoggedUser.user.email) goto('/dashboard');
	});

	let mode = $state<'login' | 'register'>('login');
	let loading = $state(false);
	let error = $state('');

	let email = $state('');
	let password = $state('');
	let nome = $state('');
	let cognome = $state('');

	async function handleLogin() {
		loading = true;
		error = '';
		const ok = await storeLoggedUser.login(email, password);
		if (ok) goto('/dashboard');
		else error = 'Credenziali errate.';
		loading = false;
	}

	async function handleRegister() {
		if (!nome.trim() || !cognome.trim() || !email.trim() || !password.trim()) {
			error = 'Tutti i campi sono obbligatori.';
			return;
		}
		loading = true;
		error = '';
		const newUser: UserType = { nome, cognome, email, password };
		const ok = await storeLoggedUser.register(newUser);
		if (ok) {
			const logged = await storeLoggedUser.login(email, password);
			if (logged) goto('/dashboard');
			else error = 'Registrazione ok, ma login fallito.';
		} else {
			error = 'Registrazione fallita. Email già in uso?';
		}
		loading = false;
	}

	function switchMode(m: 'login' | 'register') {
		mode = m;
		error = '';
	}
</script>

<div class="page">
	<div class="card">
		<div class="logo">✈️ AiTravelPlanner</div>

		<div class="tabs">
			<button class:active={mode === 'login'} onclick={() => switchMode('login')}> Accedi </button>
			<button class:active={mode === 'register'} onclick={() => switchMode('register')}>
				Registrati
			</button>
		</div>

		{#if mode === 'register'}
			<div class="field-row">
				<div class="field">
					<label for="name">Nome</label>
					<input
						id="name"
						bind:value={nome}
						placeholder="Mario"
						onkeydown={(e) => {
							if (e.key === 'Enter') {
								handleRegister();
							}
						}}
					/>
				</div>
				<div class="field">
					<label for="surname">Cognome</label>
					<input
						id="surname"
						bind:value={cognome}
						placeholder="Rossi"
						onkeydown={(e) => {
							if (e.key === 'Enter') {
								handleRegister();
							}
						}}
					/>
				</div>
			</div>
		{/if}

		<div class="field">
			<label for="email">Email</label>
			<input
				id="email"
				type="email"
				bind:value={email}
				placeholder="mario@example.com"
				onkeydown={(e) => {
					if (e.key === 'Enter') {
						mode === 'login' ? handleLogin() : handleRegister();
					}
				}}
			/>
		</div>

		<div class="field">
			<label for="password">Password</label>
			<input
				id="password"
				type="password"
				bind:value={password}
				placeholder="••••••••"
				onkeydown={(e) => {
					if (e.key === 'Enter') {
						mode === 'login' ? handleLogin() : handleRegister();
					}
				}}
			/>
		</div>

		{#if error}
			<div class="error">{error}</div>
		{/if}

		<button
			class="submit"
			disabled={loading}
			onclick={mode === 'login' ? handleLogin : handleRegister}
		>
			{#if loading}
				<span class="spinner"></span> Attendere...
			{:else}
				{mode === 'login' ? 'Accedi' : 'Registrati'}
			{/if}
		</button>
	</div>
</div>

<style>
	.page {
		min-height: 100vh;
		display: flex;
		align-items: center;
		justify-content: center;
		background: #0a0a0f;
		font-family: 'system-ui', serif;
	}

	.card {
		background: #111118;
		border: 1px solid #2a2a3a;
		border-radius: 16px;
		padding: 2.5rem;
		width: 100%;
		max-width: 420px;
		display: flex;
		flex-direction: column;
		gap: 1.25rem;
		box-shadow: 0 0 60px rgba(232, 213, 163, 0.04);
	}

	.logo {
		font-size: 1.5rem;
		font-weight: bold;
		color: #e8d5a3;
		text-align: center;
		letter-spacing: 0.02em;
	}

	.tabs {
		display: flex;
		border: 1px solid #2a2a3a;
		border-radius: 8px;
		overflow: hidden;
	}

	.tabs button {
		flex: 1;
		padding: 0.6rem;
		background: transparent;
		border: none;
		color: #666;
		cursor: pointer;
		font-size: 0.9rem;
		transition: all 0.2s;
	}

	.tabs button.active {
		background: #1e1e2e;
		color: #e8d5a3;
	}

	.field-row {
		display: flex;
		gap: 0.75rem;
	}

	.field {
		display: flex;
		flex-direction: column;
		gap: 0.4rem;
		flex: 1;
	}

	label {
		font-size: 0.8rem;
		color: #888;
		text-transform: uppercase;
		letter-spacing: 0.05em;
	}

	input {
		background: #0d0d14;
		border: 1px solid #2a2a3a;
		border-radius: 8px;
		padding: 0.65rem 0.9rem;
		color: #e8e8f0;
		font-size: 0.95rem;
		outline: none;
		transition: border-color 0.2s;
		width: 100%;
		box-sizing: border-box;
	}

	input:focus {
		border-color: #e8d5a3;
	}

	.error {
		background: #2a1010;
		border: 1px solid #5a2020;
		border-radius: 8px;
		padding: 0.65rem 0.9rem;
		color: #f08080;
		font-size: 0.85rem;
	}

	.submit {
		background: #e8d5a3;
		color: #0a0a0f;
		border: none;
		border-radius: 8px;
		padding: 0.8rem;
		font-size: 1rem;
		font-weight: bold;
		cursor: pointer;
		transition: opacity 0.2s;
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.5rem;
	}

	.submit:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}
	.submit:hover:not(:disabled) {
		opacity: 0.9;
	}

	.spinner {
		width: 14px;
		height: 14px;
		border: 2px solid #0a0a0f;
		border-top-color: transparent;
		border-radius: 50%;
		animation: spin 0.7s linear infinite;
		display: inline-block;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}
</style>
