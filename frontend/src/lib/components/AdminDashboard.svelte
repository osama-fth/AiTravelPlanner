<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import PlaneIcon from './icons/PlaneIcon.svelte';
	import { baseUrl } from '$lib/constants';
	import type { UserType } from '$lib/types/userType';

	let users: UserType[] = $state([]);

	let isUploading = $state(false);
	let fileInput: HTMLInputElement;

	async function loadUsers() {
		try {
			const res = await fetch(baseUrl + '/AiTravelPlanner/auth/users');
			if (!res.ok) throw new Error('Errore fetch utenti');
			users = await res.json();
		} catch (e) {
			console.error(e);
			users = [];
		}
	}

	onMount(() => {
		if (storeLoggedUser.user.ruolo !== 'admin') {
			goto('/dashboard');
			return;
		}
		loadUsers();
	});

	async function handleFileUpload(event: Event) {
		const target = event.target as HTMLInputElement;
		const file = target.files?.[0];

		if (!file) return;

		isUploading = true;
		const formData = new FormData();
		formData.append('file', file);

		try {
			const res = await fetch(`${baseUrl}/AiTravelPlanner/rt_rag/upload-temp`, {
				method: 'POST',
				body: formData
			});

			if (res.ok) {
				alert('File caricato con successo nella cartella temp!');
			} else {
				throw new Error('Caricamento fallito');
			}
		} catch (e) {
			console.error(e);
			alert('Errore durante il caricamento');
		} finally {
			isUploading = false;
			target.value = '';
		}
	}

	function handleBackToChat() {
		goto('/dashboard');
	}
</script>

<div class="admin-layout">
	<!-- HEADER -->
	<header class="admin-header">
		<div class="brand">
			<span class="brand-icon"><PlaneIcon /></span>
			<span class="brand-name">Area Amministrazione</span>
		</div>

		<div class="header-actions">
			<input
				type="file"
				bind:this={fileInput}
				onchange={handleFileUpload}
				style="display: none;"
				accept=".pdf,.doc,.docx,.txt"
			/>
			<button class="upload-btn" onclick={() => fileInput.click()} disabled={isUploading}>
				{isUploading ? 'Caricamento...' : '📁 Carica Documentazione'}
			</button>
			<button class="back-btn" onclick={handleBackToChat}> ← Torna alla Chat </button>
		</div>
	</header>

	<main class="admin-content">
		<div class="content-card">
			<div class="card-header">
				<h2>Elenco Utenti</h2>
				<span class="user-count">{users.length} utenti registrati</span>
			</div>

			<div class="table-container">
				{#if users.length === 0}
					<p style="padding: 1rem; color: #666;">Nessun utente trovato.</p>
				{:else}
					<table>
						<thead>
							<tr>
								<th>Nome</th>
								<th>Email</th>
								<th>Ruolo</th>
							</tr>
						</thead>
						<tbody>
							{#each users as u (u.id_utente)}
								<tr>
									<td>
										<div class="user-cell">
											<div class="mini-avatar">{u.nome[0]}{u.cognome[0]}</div>
											<span>{u.nome} {u.cognome}</span>
										</div>
									</td>
									<td>{u.email}</td>
									<td>
										<span class="badge" class:admin={u.ruolo === 'admin'}>
											{u.ruolo}
										</span>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		</div>
	</main>
</div>

<style>
	.admin-layout {
		display: flex;
		flex-direction: column;
		height: 100vh;
		background: #0a0a0f;
		color: #e8e8f0;
		font-family: 'system-ui', serif;
	}

	/* ---- HEADER ---- */
	.admin-header {
		height: 64px;
		background: #0d0d14;
		border-bottom: 1px solid #1e1e2e;
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 0 2rem;
		flex-shrink: 0;
	}

	.brand {
		display: flex;
		align-items: center;
		gap: 0.8rem;
	}

	.brand-icon {
		color: #e8d5a3;
	}
	.brand-name {
		font-weight: bold;
		color: #e8d5a3;
		letter-spacing: 0.05em;
		text-transform: uppercase;
		font-size: 0.9rem;
	}

	.header-actions {
		display: flex;
		gap: 1rem;
	}

	.upload-btn,
	.back-btn {
		padding: 0.5rem 1rem;
		border-radius: 8px;
		font-size: 0.85rem;
		cursor: pointer;
		transition: all 0.2s;
		font-family: inherit;
	}

	.upload-btn {
		background: #e8d5a3;
		color: #0a0a0f;
		border: none;
		font-weight: 600;
	}

	.upload-btn:hover {
		background: #d4c18a;
	}

	.back-btn {
		background: transparent;
		border: 1px solid #2a2a3a;
		color: #666;
	}

	.back-btn:hover {
		border-color: #e8d5a360;
		color: #e8d5a3;
	}

	/* ---- CONTENT ---- */
	.admin-content {
		flex: 1;
		padding: 2rem;
		overflow-y: auto;
	}

	.content-card {
		background: #0d0d14;
		border: 1px solid #1e1e2e;
		border-radius: 12px;
		overflow: hidden;
	}

	.card-header {
		padding: 1.5rem;
		border-bottom: 1px solid #1e1e2e;
		display: flex;
		align-items: center;
		justify-content: space-between;
	}

	.card-header h2 {
		margin: 0;
		font-size: 1.2rem;
		color: #e8d5a3;
	}

	.user-count {
		font-size: 0.8rem;
		color: #444;
	}

	/* ---- TABLE STYLE ---- */
	.table-container {
		width: 100%;
		overflow-x: auto;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		text-align: left;
		font-size: 0.9rem;
	}

	th {
		background: #111118;
		padding: 1rem;
		color: #444;
		font-weight: 600;
		text-transform: uppercase;
		font-size: 0.75rem;
		letter-spacing: 0.05em;
	}

	td {
		padding: 1rem;
		border-bottom: 1px solid #1a1a28;
		color: #c0c0d8;
	}

	tr:hover td {
		background: #14141f;
	}

	.user-cell {
		display: flex;
		align-items: center;
		gap: 0.75rem;
	}

	.mini-avatar {
		width: 28px;
		height: 28px;
		border-radius: 50%;
		background: #1e1e2e;
		color: #e8d5a3;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.7rem;
		font-weight: bold;
	}

	.badge {
		padding: 0.25rem 0.6rem;
		border-radius: 4px;
		font-size: 0.75rem;
		background: #1a1a2e;
		color: #888;
	}

	.badge.admin {
		background: #e8d5a320;
		color: #e8d5a3;
		border: 1px solid #e8d5a340;
	}
</style>
