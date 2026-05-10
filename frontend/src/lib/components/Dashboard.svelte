<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import { storeConversation } from '$lib/store/storeConversation.svelte';
	import Chat from '$lib/components/Chat.svelte';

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
				<span class="brand-icon">✈</span>
				{#if sidebarOpen}
					<span class="brand-name">AiTravelPlanner</span>
				{/if}
			</div>
			<button
				class="toggle-btn"
				onclick={() => (sidebarOpen = !sidebarOpen)}
				aria-label="Toggle sidebar"
			>
				<svg width="16" height="16" viewBox="0 0 24 24" fill="none">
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
			<button
				class="new-chat-btn"
				onclick={handleNewChat}
				style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
			>
				<svg width="14" height="14" viewBox="0 0 24 24" fill="none">
					<path
						d="M12 5v14M5 12h14"
						stroke="currentColor"
						stroke-width="2.5"
						stroke-linecap="round"
					/>
				</svg>
				Nuova chat
			</button>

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
								aria-label="Elimina chat"
								onclick={(e) =>
									!storeConversation.loading && handleDeleteSession(e, session.session_id)}
							>
								🗑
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
					⚙ Impostazioni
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
							🗑 Elimina account
						</button>
					</div>
				{/if}

				<button
					class="logout-btn"
					onclick={handleLogout}
					style:cursor={storeConversation.loading ? 'not-allowed' : 'pointer'}
				>
					<svg width="14" height="14" viewBox="0 0 24 24" fill="none">
						<path
							d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
						/>
						<path
							d="M16 17l5-5-5-5M21 12H9"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
						/>
					</svg>
					Logout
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
		font-family: 'system-ui', serif;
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
		background: #0d0d14;
		border-right: 1px solid #1e1e2e;
		display: flex;
		flex-direction: column;
		transition:
			width 0.25s ease,
			min-width 0.25s ease;
		overflow: hidden;
	}

	.sidebar.closed {
		width: 56px;
		min-width: 56px;
	}

	.sidebar-header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 1.25rem 1rem;
		border-bottom: 1px solid #1a1a28;
		flex-shrink: 0;
		height: 25px;
	}

	.brand {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		overflow: hidden;
	}

	.brand-icon {
		font-size: 1.2rem;
		flex-shrink: 0;
		color: #e8d5a3;
	}

	.brand-name {
		font-size: 1rem;
		font-weight: bold;
		color: #e8d5a3;
		white-space: nowrap;
		letter-spacing: 0.02em;
	}

	.toggle-btn {
		background: transparent;
		border: none;
		color: #555;
		cursor: pointer;
		padding: 0.25rem;
		display: flex;
		align-items: center;
		border-radius: 4px;
		flex-shrink: 0;
		transition: color 0.2s;
	}

	.toggle-btn:hover {
		color: #e8d5a3;
	}

	.new-chat-btn {
		margin: 1rem;
		padding: 0.65rem 1rem;
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 8px;
		color: #e8d5a3;
		cursor: pointer;
		font-family: 'system-ui', serif;
		font-size: 0.88rem;
		display: flex;
		align-items: center;
		gap: 0.5rem;
		transition:
			background 0.2s,
			border-color 0.2s;
		flex-shrink: 0;
	}

	.new-chat-btn:hover {
		background: #1a1a28;
		border-color: #e8d5a360;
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
		color: #444;
		padding: 0 0.25rem;
		margin-bottom: 0.5rem;
		flex-shrink: 0;
	}

	.sessions-list {
		flex: 1;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
		gap: 0.2rem;
		scrollbar-width: thin;
		scrollbar-color: #2a2a3a transparent;
	}

	.sessions-list::-webkit-scrollbar {
		width: 3px;
	}
	.sessions-list::-webkit-scrollbar-thumb {
		background: #2a2a3a;
		border-radius: 3px;
	}

	.session-btn {
		width: 100%;
		background: transparent;
		border: 1px solid transparent;
		border-radius: 8px;
		padding: 0.6rem 0.75rem;
		color: #666;
		cursor: pointer;
		font-family: 'system-ui', serif;
		font-size: 0.83rem;
		text-align: left;
		display: flex;
		align-items: center;
		gap: 0.6rem;
		transition: all 0.15s;
		overflow: hidden;
	}

	.session-btn:hover {
		background: #111118;
		color: #a0a0c0;
		border-color: #2a2a3a;
	}

	.session-btn.active {
		background: #1a1a2e;
		border-color: #e8d5a340;
		color: #e8d5a3;
	}

	.session-dot {
		width: 5px;
		height: 5px;
		border-radius: 50%;
		background: currentColor;
		flex-shrink: 0;
		opacity: 0.5;
	}

	.session-btn.active .session-dot {
		opacity: 1;
	}

	.session-title {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.no-sessions {
		font-size: 0.8rem;
		color: #333;
		text-align: center;
		margin-top: 1rem;
	}

	/* Sidebar footer */
	.sidebar-footer {
		border-top: 1px solid #1a1a28;
		padding: 1rem;
		display: flex;
		flex-direction: column;
		gap: 0.75rem;
		flex-shrink: 0;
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
		background: #e8d5a3;
		color: #0a0a0f;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.72rem;
		font-weight: bold;
		flex-shrink: 0;
	}

	.user-details {
		display: flex;
		flex-direction: column;
		overflow: hidden;
	}

	.user-name {
		font-size: 0.83rem;
		color: #c0c0d8;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.user-email {
		font-size: 0.72rem;
		color: #444;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}

	.danger-toggle {
		background: transparent;
		border: none;
		color: #555;
		font-size: 0.78rem;
		cursor: pointer;
		text-align: left;
		padding: 0;
		font-family: 'system-ui', serif;
		transition: color 0.2s;
	}

	.danger-toggle:hover {
		color: #888;
	}

	.delete-zone {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		background: #1a0e0e;
		border: 1px solid #3a1a1a;
		border-radius: 8px;
		padding: 0.75rem;
	}

	.danger-label {
		font-size: 0.75rem;
		color: #c05050;
		margin: 0;
	}

	.delete-zone input {
		background: #0d0a0a;
		border: 1px solid #3a1a1a;
		border-radius: 6px;
		padding: 0.5rem 0.7rem;
		color: #e8e8f0;
		font-size: 0.8rem;
		outline: none;
		font-family: 'system-ui', serif;
	}

	.delete-zone input:focus {
		border-color: #c05050;
	}

	.delete-error {
		font-size: 0.75rem;
		color: #f08080;
		margin: 0;
	}

	.delete-btn {
		background: #3a1010;
		border: 1px solid #5a2020;
		border-radius: 6px;
		color: #f08080;
		padding: 0.5rem;
		cursor: pointer;
		font-size: 0.8rem;
		font-family: 'system-ui', serif;
		transition: background 0.2s;
	}

	.delete-btn:hover {
		background: #4a1818;
	}

	.logout-btn {
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 8px;
		color: #666;
		padding: 0.55rem 0.9rem;
		cursor: pointer;
		font-family: 'system-ui', serif;
		font-size: 0.83rem;
		display: flex;
		align-items: center;
		gap: 0.5rem;
		transition: all 0.2s;
		width: 100%;
	}

	.logout-btn:hover {
		border-color: #f0808050;
		color: #f08080;
	}

	/* ---- MAIN ---- */
	.main {
		flex: 1;
		overflow: hidden;
		background: #0a0a0f;
	}

	.session-row {
		position: relative;
		display: flex;
		align-items: center;
	}

	.session-delete {
		position: absolute;
		right: 6px;
		opacity: 0;
		pointer-events: none;
		background: transparent;
		border: 1px solid transparent;
		color: #888;
		font-size: 0.8rem;
		padding: 0.2rem 0.35rem;
		border-radius: 6px;
		cursor: pointer;
		transition:
			opacity 0.15s,
			color 0.15s,
			border-color 0.15s;
	}

	.session-row:hover .session-delete {
		opacity: 1;
		pointer-events: auto;
	}

	.session-delete:hover {
		color: #f08080;
		border-color: #f0808050;
	}
</style>
