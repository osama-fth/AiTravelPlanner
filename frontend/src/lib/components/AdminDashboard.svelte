<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import PlaneIcon from './icons/PlaneIcon.svelte';
	import { baseUrl } from '$lib/constants';
	import type { UserType } from '$lib/types/userType';

	let users: UserType[] = $state([]);
	let paesi: { paese: string; numChunk: number }[] = $state([]);
	let isUploading = $state(false);
	let uploadDone = $state(false);
	let fileInput: HTMLInputElement;

	async function loadUsers() {
		try {
			let res = await fetch(baseUrl + '/AiTravelPlanner/auth/users');
			if (!res.ok) throw new Error('Errore');
			users = await res.json();
		} catch (e) {
			console.error(e);
		}
	}

	async function loadPaesi() {
		try {
			let res = await fetch(baseUrl + '/AiTravelPlanner/auth/paesi');
			if (!res.ok) throw new Error('Errore');
			paesi = await res.json();
		} catch (e) {
			console.error(e);
		}
	}

	onMount(() => {
		if (storeLoggedUser.user.ruolo !== 'admin') {
			goto('/dashboard');
			return;
		}
		loadUsers();
		loadPaesi();
	});

	async function handleFileUpload(event: Event) {
		const target = event.target as HTMLInputElement;
		const file = target.files?.[0];
		if (!file) return;

		const ext = file.name.toLowerCase().split('.').pop();
		if (!['pdf', 'md'].includes(ext || '')) return;

		isUploading = true;
		uploadDone = false;

		const formData = new FormData();
		formData.append('file', file);

		try {
			const res = await fetch(`${baseUrl}/AiTravelPlanner/rt_rag/upload`, {
				method: 'POST',
				body: formData
			});
			if (res.ok) {
				uploadDone = true;
			}
		} catch (e) {
			console.error(e);
		} finally {
			isUploading = false;
			target.value = '';
			setTimeout(() => {
				uploadDone = false;
			}, 2000);
		}
	}

	$inspect(paesi);
</script>

<div class="admin-layout">
	<header>
		<div>
			<PlaneIcon />
			<h1>Admin</h1>
		</div>
		<button onclick={() => goto('/dashboard')}>← Chat</button>
	</header>

	<main>
		<section>
			<h2>📄 Carica Documento</h2>
			<div class="upload-area">
				<input
					type="file"
					bind:this={fileInput}
					onchange={handleFileUpload}
					style="display: none;"
					accept=".pdf,.md"
				/>
				<button onclick={() => fileInput.click()} disabled={isUploading}>
					{#if isUploading}
						<span class="spinner"></span>
					{:else if uploadDone}
						✓
					{:else}
						📤 Scegli
					{/if}
				</button>
			</div>
		</section>

		<section>
			<h2>👥 Utenti</h2>
			<div class="table-wrap">
				{#if users.length === 0}
					<p>Nessun utente.</p>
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
									<td>{u.nome} {u.cognome}</td>
									<td>{u.email}</td>
									<td><span class="badge" class:admin={u.ruolo === 'admin'}>{u.ruolo}</span></td>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		</section>
		<section>
			<h2>🌍 Paesi indicizzati</h2>
			<div class="table-wrap">
				{#if paesi.length === 0}
					<p>Nessun paese.</p>
				{:else}
					<table>
						<thead>
							<tr>
								<th>Paese</th>
								<th>Numero chunk</th>
							</tr>
						</thead>
						<tbody>
							{#each paesi as p (p.paese)}
								<tr>
									<td>{p.paese}</td>
									<td>{p.numChunk}</td>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		</section>
	</main>
</div>

<style>
    *{
        font-family: 'system-ui', serif;
    }
	.admin-layout {
		display: flex;
		flex-direction: column;
		height: 100vh;
		background: #0a0a0f;
		color: #e8e8f0;
	}

	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 1rem 2rem;
		background: #0d0d14;
		border-bottom: 1px solid #1e1e2e;
	}

	header div {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		color: #e8d5a3;
	}

	header h1 {
		margin: 0;
		font-size: 1.2rem;
	}

	header button {
		padding: 0.5rem 1rem;
		background: transparent;
		border: 1px solid #2a2a3a;
		color: #666;
		border-radius: 6px;
		cursor: pointer;
	}

	header button:hover {
		border-color: #e8d5a3;
		color: #e8d5a3;
	}

	main {
		flex: 1;
		padding: 2rem;
		overflow-y: auto;
		display: flex;
		flex-direction: column;
		gap: 2rem;
	}

	section {
		background: #0d0d14;
		border: 1px solid #1e1e2e;
		border-radius: 8px;
		padding: 1.5rem;
	}

	section h2 {
		margin: 0 0 1rem 0;
		font-size: 1.1rem;
		color: #e8d5a3;
	}

	.upload-area {
		display: flex;
		gap: 1rem;
	}

	.upload-area button {
		padding: 1rem 2rem;
		background: #e8d5a3;
		color: #0a0a0f;
		border: none;
		border-radius: 6px;
		cursor: pointer;
		font-size: 1rem;
		font-weight: 600;
		display: flex;
		align-items: center;
		justify-content: center;
		min-width: 100px;
	}

	.upload-area button:hover:not(:disabled) {
		background: #d4c18a;
	}

	.upload-area button:disabled {
		opacity: 0.6;
		cursor: not-allowed;
	}

	.spinner {
		width: 16px;
		height: 16px;
		border: 2px solid #0a0a0f;
		border-top: 2px solid #d4c18a;
		border-radius: 50%;
		animation: spin 0.8s linear infinite;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}

	.table-wrap {
		overflow-x: auto;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 0.9rem;
	}

	th {
		background: #111118;
		padding: 0.75rem;
		text-align: left;
		color: #666;
		font-weight: 600;
		text-transform: uppercase;
		font-size: 0.7rem;
	}

	td {
		padding: 0.75rem;
		border-bottom: 1px solid #1a1a28;
		color: #c0c0d8;
	}

	tr:hover td {
		background: #14141f;
	}

	.badge {
		padding: 0.25rem 0.5rem;
		border-radius: 4px;
		font-size: 0.7rem;
		background: #1a1a2e;
		color: #999;
	}

	.badge.admin {
		background: #2a2a5a;
		color: #b0b0ff;
	}
</style>
