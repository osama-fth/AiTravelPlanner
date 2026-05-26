<script lang="ts">
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';
	import type { UserType } from '$lib/types/userType';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import PlaneIcon from '$lib/components/icons/PlaneIcon.svelte';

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
	<div class="background-effect"></div>
	<div class="card">
		<div class="logo-container">
			<div class="logo-icon">
				<PlaneIcon />
			</div>
			<h1 class="logo-text">AiTravelPlanner</h1>
		</div>

		<div class="tabs-container">
			<div class="tabs">
				<button
					class="tab-btn"
					class:active={mode === 'login'}
					onclick={() => switchMode('login')}
				>
					Accedi
				</button>
				<button
					class="tab-btn"
					class:active={mode === 'register'}
					onclick={() => switchMode('register')}
				>
					Registrati
				</button>
			</div>
		</div>

		<div class="form-content">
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
				<div class="error-box">
					<svg class="error-icon" viewBox="0 0 24 24">
						<path
							d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"
						/>
					</svg>
					<span>{error}</span>
				</div>
			{/if}

			<button
				class="submit-btn"
				disabled={loading}
				onclick={mode === 'login' ? handleLogin : handleRegister}
			>
				{#if loading}
					<span class="spinner"></span>
					<span>Attendere...</span>
				{:else}
					<span>{mode === 'login' ? 'Accedi' : 'Registrati'}</span>
				{/if}
			</button>
		</div>
	</div>
</div>

<style>
	.page {
		min-height: 100vh;
		display: flex;
		align-items: center;
		justify-content: center;
		background: #0a0a0f;
		font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif;
		position: relative;
		overflow: hidden;
	}

	.background-effect {
		position: absolute;
		width: 800px;
		height: 800px;
		background: radial-gradient(circle, rgba(232, 213, 163, 0.08) 0%, rgba(232, 213, 163, 0) 70%);
		border-radius: 50%;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		pointer-events: none;
	}

	.card {
		background: #0d0d14;
		border: 1px solid #1e1e2e;
		border-radius: 20px;
		padding: 3rem;
		width: 100%;
		max-width: 440px;
		display: flex;
		flex-direction: column;
		gap: 2.5rem;
		box-shadow:
			0 10px 40px rgba(0, 0, 0, 0.4),
			inset 0 1px 0 rgba(232, 213, 163, 0.05);
		position: relative;
		z-index: 1;
		animation: slideUp 0.6s cubic-bezier(0.16, 1, 0.3, 1);
	}

	@keyframes slideUp {
		from {
			opacity: 0;
			transform: translateY(24px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.logo-container {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 1rem;
		text-align: center;
	}

	.logo-icon {
		width: 48px;
		height: 48px;
		background: #d4c18a;
		border-radius: 12px;
		display: flex;
		align-items: center;
		justify-content: center;
		color: #0a0a0f;
		animation: scaleIn 0.5s cubic-bezier(0.34, 1.56, 0.64, 1) 0.1s both;
	}

	@keyframes scaleIn {
		from {
			transform: scale(0.8);
			opacity: 0;
		}
		to {
			transform: scale(1);
			opacity: 1;
		}
	}

	.logo-text {
		font-size: 1.8rem;
		font-weight: 700;
		color: #e8d5a3;
		margin: 0;
		animation: fadeIn 0.5s ease-out 0.2s both;
	}

	@keyframes fadeIn {
		from {
			opacity: 0;
		}
		to {
			opacity: 1;
		}
	}

	.tabs-container {
		animation: fadeIn 0.5s ease-out 0.3s both;
	}

	.tabs {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 0.5rem;
		background: #111118;
		border: 1px solid #2a2a3a;
		border-radius: 12px;
		padding: 0.35rem;
	}

	.tab-btn {
		padding: 0.75rem 1rem;
		background: transparent;
		border: none;
		color: #555;
		cursor: pointer;
		font-size: 0.95rem;
		font-weight: 500;
		transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
		border-radius: 10px;
		letter-spacing: 0.01em;
	}

	.tab-btn.active {
		background: #1e1e2e;
		color: #e8d5a3;
	}

	.tab-btn:hover:not(.active) {
		color: #888;
	}

	.form-content {
		display: flex;
		flex-direction: column;
		gap: 1.5rem;
		animation: fadeIn 0.5s ease-out 0.4s both;
	}

	.field-row {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 1rem;
	}

	.field {
		display: flex;
		flex-direction: column;
		gap: 0.6rem;
	}

	label {
		font-size: 0.8rem;
		color: #888;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		font-weight: 600;
	}

	input {
		background: #111118;
		border: 1px solid #2a2a3a;
		border-radius: 10px;
		padding: 0.8rem 1rem;
		color: #e8e8f0;
		font-size: 0.95rem;
		outline: none;
		transition:
			border-color 0.25s,
			box-shadow 0.25s,
			background-color 0.25s;
		font-family: inherit;
	}

	input::placeholder {
		color: #444;
	}

	input:focus {
		border-color: #e8d5a3;
		box-shadow: 0 0 0 3px rgba(232, 213, 163, 0.1);
		background: #131318;
	}

	.error-box {
		background: linear-gradient(135deg, rgba(208, 70, 60, 0.1), rgba(208, 70, 60, 0.05));
		border: 1px solid #5a2a25;
		border-radius: 10px;
		padding: 1rem;
		color: #f5a5a0;
		font-size: 0.9rem;
		display: flex;
		align-items: center;
		gap: 0.75rem;
		animation: slideDown 0.3s cubic-bezier(0.34, 1.56, 0.64, 1);
	}

	@keyframes slideDown {
		from {
			opacity: 0;
			transform: translateY(-8px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.error-icon {
		width: 20px;
		height: 20px;
		fill: #d0463c;
		flex-shrink: 0;
	}

	.submit-btn {
		background:  #d4c18a 100%;
		color: #0a0a0f;
		border: none;
		border-radius: 10px;
		padding: 0.95rem 1.5rem;
		font-size: 1rem;
		font-weight: 700;
		cursor: pointer;
		transition:
			all 0.25s cubic-bezier(0.4, 0, 0.2, 1),
			box-shadow 0.25s;
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.6rem;
		letter-spacing: 0.01em;
	}

	.submit-btn:disabled {
		opacity: 0.5;
		cursor: not-allowed;
	}

	.submit-btn:hover:not(:disabled) {
		transform: translateY(-2px);
	}

	.submit-btn:active:not(:disabled) {
		transform: translateY(0);
	}

	.spinner {
		width: 16px;
		height: 16px;
		border: 2.5px solid rgba(10, 10, 15, 0.3);
		border-top-color: #0a0a0f;
		border-radius: 50%;
		animation: spin 0.75s linear infinite;
		display: inline-block;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}
</style>
