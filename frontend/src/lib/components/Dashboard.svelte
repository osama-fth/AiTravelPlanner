<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import { storeConversation } from '$lib/store/storeConversation.svelte';
	import Chat from '$lib/components/Chat.svelte';
	import AddIcon from './icons/AddIcon.svelte';
	import DeleteIcon from './icons/DeleteIcon.svelte';
	import LogOutIcon from './icons/LogOutIcon.svelte';
	import PlaneIcon from './icons/PlaneIcon.svelte';
	import SettingsIcon from './icons/SettingsIcon.svelte';

	let titolo = $state('Pianifichiamo un nuovo viaggio insieme!');
	let showDeleteConfirm = $state(false);
	let deleteEmail = $state('');
	let deleteError = $state('');
	let sidebarOpen = $state(true);

	const user = $derived(storeLoggedUser.user);
	const userId = $derived(user.id_utente!);

	onMount(async () => {
		if (!user.email) {
			goto('/login');
			return;
		}
		// Inizializza sessione e carica storico
		storeConversation.newChat(userId);
		await storeConversation.fetchSessions(userId);
		titolo = `Ciao ${user.nome}, pianifichiamo un nuovo viaggio!`;
	});

	async function handleDeleteSession(e: MouseEvent, sessionId: string) {
		e.stopPropagation();
		const ok = await storeConversation.deleteChat(sessionId);
		if (ok) {
			await storeConversation.fetchSessions(userId);
			if (storeConversation.currentSessionId === sessionId) {
				storeConversation.newChat(userId);
				titolo = `Ciao ${user.nome}, pianifichiamo un nuovo viaggio!`;
			}
		}
	}

	async function handleNewChat() {
		if (storeConversation.loading) return;
		storeConversation.newChat(userId);
		titolo = `Ciao ${user.nome}, pianifichiamo un nuovo viaggio!`;
	}

	async function handleSelectSession(sessionId: string, sessionTitolo: string) {
		titolo = sessionTitolo;
		await storeConversation.selectSession(userId, sessionId);
	}

	async function handleLogout() {
		if (storeConversation.loading) return;
		await storeLoggedUser.logout();
		goto('/login');
	}

	async function handleDeleteAccount() {
		if (storeConversation.loading) return;
		if (deleteEmail !== user.email) {
			deleteError = 'Email non corrisponde.';
			return;
		}
		const ok = await storeLoggedUser.deleteAccount(deleteEmail);
		if (ok) goto('/login');
		else deleteError = 'Errore durante la cancellazione.';
	}
</script>

<div class="layout">
	<!-- SIDEBAR -->
	<aside class="sidebar" class:closed={!sidebarOpen}>
		<div class="sidebar-header">
			<div class="brand">
				<div class="brand-icon-container">
					<PlaneIcon />
				</div>
				{#if sidebarOpen}
					<span class="brand-name">AiTravelPlanner</span>
				{/if}
			</div>
			<button
				class="toggle-btn"
				onclick={() => (sidebarOpen = !sidebarOpen)}
				aria-label="Toggle sidebar"
			>
				<svg width="18" height="18" viewBox="0 0 24 24" fill="none">
					{#if sidebarOpen}
						<path
							d="M15 18L9 12L15 6"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
						/>
					{:else}
						<path
							d="M9 18L15 12L9 6"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
						/>
					{/if}
				</svg>
			</button>
		</div>

		{#if sidebarOpen}
			<!-- Nuova chat -->
			<div class="sidebar-actions">
				<button
					class="new-chat-btn"
					onclick={handleNewChat}
					style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
					aria-label="Nuova conversazione"
				>
					<AddIcon />
					<span>Nuova Chat</span>
				</button>

				{#if storeLoggedUser.user.ruolo === 'admin'}
					<button
						class="admin-btn"
						onclick={() => goto('/admin')}
						style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
						aria-label="Pannello amministrazione"
					>
						<SettingsIcon />
						<span>Amministrazione</span>
					</button>
				{/if}
			</div>

			<!-- Sessioni -->
			<div class="sessions-section">
				<span class="sessions-label">Cronologia</span>
				<div class="sessions-list">
					{#each storeConversation.sessions as session (session.session_id)}
						<div class="session-row">
							<button
								class="session-btn"
								class:active={session.session_id === storeConversation.currentSessionId}
								style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
								onclick={() =>
									!storeConversation.loading &&
									handleSelectSession(session.session_id, session.titolo)}
							>
								<span class="session-dot"></span>
								<span class="session-title">{session.titolo}</span>
							</button>

							<button
								class="session-delete"
								style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
								aria-label="Elimina conversazione"
								onclick={(e) =>
									!storeConversation.loading && handleDeleteSession(e, session.session_id)}
							>
								<DeleteIcon />
							</button>
						</div>
					{:else}
						<p class="no-sessions">Nessuna conversazione</p>
					{/each}
				</div>
			</div>

			<!-- Footer sidebar -->
			<div class="sidebar-footer">
				<!-- Info utente -->
				<div class="user-info">
					<div class="user-avatar">{user.nome?.[0]}{user.cognome?.[0]}</div>
					<div class="user-details">
						<span class="user-name">{user.nome} {user.cognome}</span>
						<span class="user-email">{user.email}</span>
					</div>
				</div>

				<!-- Elimina account -->
				<button class="danger-toggle" onclick={() => (showDeleteConfirm = !showDeleteConfirm)}>
					<SettingsIcon />
					<span>Impostazioni</span>
				</button>

				{#if showDeleteConfirm}
					<div class="delete-zone">
						<p class="danger-label">⚠ Zona Pericolosa</p>
						<input type="email" bind:value={deleteEmail} placeholder="Conferma email" />
						{#if deleteError}
							<p class="delete-error">{deleteError}</p>
						{/if}
						<button
							class="delete-btn"
							onclick={handleDeleteAccount}
							style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
						>
							Elimina Account
						</button>
					</div>
				{/if}

				<button
					class="logout-btn"
					onclick={handleLogout}
					style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
					aria-label="Esci"
				>
					<LogOutIcon />
					<span>Logout</span>
				</button>
			</div>
		{/if}
	</aside>

	<!-- MAIN -->
	<main class="main">
		<Chat {titolo} />
	</main>
</div>

<style>
	:global(body) {
		margin: 0;
		background: #0a0a0f;
		color: #e8e8f0;
		font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue',
			sans-serif;
	}

	.layout {
		display: flex;
		height: 100vh;
		overflow: hidden;
	}

	/* ---- SIDEBAR ---- */
	.sidebar {
		width: 280px;
		min-width: 280px;
		background: linear-gradient(180deg, #0d0d14 0%, #0a0a0f 100%);
		border-right: 1px solid #1e1e2e;
		display: flex;
		flex-direction: column;
		transition:
			width 0.3s cubic-bezier(0.4, 0, 0.2, 1),
			min-width 0.3s cubic-bezier(0.4, 0, 0.2, 1);
		overflow: hidden;
		box-shadow: 2px 0 8px rgba(0, 0, 0, 0.2);
	}

	.sidebar.closed {
		width: 60px;
		min-width: 60px;
	}

	.sidebar-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 1.25rem 1rem;
		border-bottom: 1px solid #1a1a28;
		flex-shrink: 0;
		height: 32px;
	}

	.brand {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		overflow: hidden;
	}

	.brand-icon-container {
		width: 32px;
		height: 32px;
		background: linear-gradient(135deg, #e8d5a3 0%, #d4c18a 100%);
		border-radius: 10px;
		display: flex;
		align-items: center;
		justify-content: center;
		color: #0a0a0f;
		flex-shrink: 0;
		box-shadow: 0 4px 12px rgba(232, 213, 163, 0.2);
	}

	.brand-name {
		font-size: 1rem;
		font-weight: 700;
		color: #e8d5a3;
		white-space: nowrap;
		letter-spacing: -0.01em;
	}

	.toggle-btn {
		background: transparent;
		border: 1px solid transparent;
		color: #555;
		cursor: pointer;
		padding: 0.35rem;
		display: flex;
		align-items: center;
		border-radius: 8px;
		flex-shrink: 0;
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
	}

	.toggle-btn:hover {
		color: #e8d5a3;
		border-color: #2a2a3a;
	}

	.sidebar-actions {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		padding: 1rem;
		flex-shrink: 0;
	}

	.new-chat-btn,
	.admin-btn {
		padding: 0.75rem 1rem;
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 10px;
		color: #e8d5a3;
		cursor: pointer;
		font-family: inherit;
		font-size: 0.9rem;
		font-weight: 500;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
		letter-spacing: 0.01em;
	}

	.new-chat-btn:hover,
	.admin-btn:hover {
		background: #1a1a28;
		border-color: #e8d5a360;
		color: #f0f0f8;
	}

	.new-chat-btn:active,
	.admin-btn:active {
		transform: scale(0.98);
	}

	.sessions-section {
		flex: 1;
		display: flex;
		flex-direction: column;
		overflow: hidden;
		padding: 0 0.75rem;
	}

	.sessions-label {
		font-size: 0.7rem;
		text-transform: uppercase;
		letter-spacing: 0.1em;
		color: #555;
		padding: 0 0.5rem;
		margin: 0.75rem 0 0.5rem;
		flex-shrink: 0;
		font-weight: 600;
	}

	.sessions-list {
		flex: 1;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
		gap: 0.25rem;
		scrollbar-width: thin;
		scrollbar-color: #2a2a3a transparent;
	}

	.sessions-list::-webkit-scrollbar {
		width: 4px;
	}

	.sessions-list::-webkit-scrollbar-thumb {
		background: #2a2a3a;
		border-radius: 4px;
	}

	.session-row {
		position: relative;
		display: flex;
		align-items: center;
	}

	.session-btn {
		width: 100%;
		background: transparent;
		border: 1px solid transparent;
		border-radius: 10px;
		padding: 0.65rem 0.75rem;
		color: #666;
		cursor: pointer;
		font-family: inherit;
		font-size: 0.85rem;
		text-align: left;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
		overflow: hidden;
	}

	.session-btn:hover {
		background: #111118;
		color: #a0a0c0;
		border-color: #2a2a3a;
	}

	.session-btn.active {
		background: linear-gradient(135deg, #1a1a2e 0%, #17172a 100%);
		border-color: #e8d5a340;
		color: #e8d5a3;
		box-shadow: 0 2px 8px rgba(232, 213, 163, 0.1);
	}

	.session-dot {
		width: 5px;
		height: 5px;
		border-radius: 50%;
		background: currentColor;
		flex-shrink: 0;
		opacity: 0.5;
		transition: opacity 0.2s;
	}

	.session-btn.active .session-dot {
		opacity: 1;
	}

	.session-title {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		flex: 1;
	}

	.session-delete {
		position: absolute;
		right: 6px;
		opacity: 0;
		pointer-events: none;
		background: transparent;
		border: 1px solid transparent;
		color: #888;
		padding: 0.25rem 0.4rem;
		border-radius: 6px;
		cursor: pointer;
		display: flex;
		align-items: center;
		justify-content: center;
		transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
	}

	.session-row:hover .session-delete {
		opacity: 1;
		pointer-events: auto;
	}

	.session-delete:hover {
		color: #f08080;
		border-color: #f0808050;
		background: rgba(208, 70, 60, 0.1);
	}

	.no-sessions {
		font-size: 0.8rem;
		color: #444;
		text-align: center;
		margin: 1.5rem 0;
	}

	/* Sidebar footer */
	.sidebar-footer {
		border-top: 1px solid #1a1a28;
		padding: 1rem;
		display: flex;
		flex-direction: column;
		gap: 0.75rem;
		flex-shrink: 0;
		background: linear-gradient(180deg, transparent 0%, rgba(232, 213, 163, 0.02) 100%);
	}

	.user-info {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		overflow: hidden;
	}

	.user-avatar {
		width: 32px;
		height: 32px;
		border-radius: 50%;
		background: linear-gradient(135deg, #e8d5a3 0%, #d4c18a 100%);
		color: #0a0a0f;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.75rem;
		font-weight: 700;
		flex-shrink: 0;
		box-shadow: 0 2px 8px rgba(232, 213, 163, 0.15);
	}

	.user-details {
		display: flex;
		flex-direction: column;
		overflow: hidden;
		flex: 1;
	}

	.user-name {
		font-size: 0.82rem;
		color: #c0c0d8;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		font-weight: 600;
	}

	.user-email {
		font-size: 0.7rem;
		color: #555;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.danger-toggle {
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 8px;
		color: #888;
		font-size: 0.85rem;
		cursor: pointer;
		text-align: left;
		padding: 0.65rem 0.75rem;
		font-family: inherit;
		transition: all 0.2s;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		font-weight: 500;
	}

	.danger-toggle:hover {
		color: #d4a574;
		border-color: #d4a57460;
	}

	.delete-zone {
		display: flex;
		flex-direction: column;
		gap: 0.6rem;
		background: linear-gradient(135deg, rgba(208, 70, 60, 0.08), rgba(208, 70, 60, 0.04));
		border: 1px solid #5a2a25;
		border-radius: 10px;
		padding: 0.85rem;
		animation: slideDown 0.2s cubic-bezier(0.34, 1.56, 0.64, 1);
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

	.danger-label {
		font-size: 0.75rem;
		color: #d0604a;
		margin: 0;
		font-weight: 700;
		letter-spacing: 0.05em;
	}

	.delete-zone input {
		background: #0d0a0a;
		border: 1px solid #3a1a1a;
		border-radius: 8px;
		padding: 0.6rem 0.8rem;
		color: #e8e8f0;
		font-size: 0.8rem;
		outline: none;
		font-family: inherit;
		transition: border-color 0.2s;
	}

	.delete-zone input:focus {
		border-color: #d0463c;
	}

	.delete-error {
		font-size: 0.75rem;
		color: #f5a5a0;
		margin: 0;
	}

	.delete-btn {
		background: linear-gradient(135deg, #3a1010, #2a0a0a);
		border: 1px solid #5a2020;
		border-radius: 8px;
		color: #f08080;
		padding: 0.6rem;
		cursor: pointer;
		font-size: 0.8rem;
		font-family: inherit;
		font-weight: 600;
		transition: all 0.2s;
		letter-spacing: 0.01em;
	}

	.delete-btn:hover {
		background: linear-gradient(135deg, #4a1818, #3a0f0f);
		border-color: #8a3030;
		box-shadow: 0 4px 12px rgba(208, 70, 60, 0.2);
	}

	.logout-btn {
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 10px;
		color: #888;
		padding: 0.65rem 0.75rem;
		cursor: pointer;
		font-family: inherit;
		font-size: 0.85rem;
		font-weight: 500;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
		width: 100%;
		letter-spacing: 0.01em;
	}

	.logout-btn:hover {
		border-color: #f0808060;
		color: #f08080;
		background: rgba(208, 70, 60, 0.05);
	}

	/* ---- MAIN ---- */
	.main {
		flex: 1;
		overflow: hidden;
		background: #0a0a0f;
	}
</style>

