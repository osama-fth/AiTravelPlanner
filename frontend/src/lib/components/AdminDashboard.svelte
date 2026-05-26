<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import PlaneIcon from './icons/PlaneIcon.svelte';
	import DocumentIcon from './icons/DocumentIcon.svelte';
	import UsersIcon from './icons/UsersIcon.svelte';
	import GlobeIcon from './icons/GlobeIcon.svelte';
	import CheckIcon from './icons/CheckIcon.svelte';
	import ChevronLeftIcon from './icons/ChevronLeftIcon.svelte';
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
		<div class="header-brand">
			<button class="back-btn" onclick={() => goto('/dashboard')} aria-label="Torna a Chat">
				<ChevronLeftIcon />
			</button>
			<div class="brand-content">
				<div class="brand-icon">
					<PlaneIcon />
				</div>
				<h1>Pannello Amministrazione</h1>
			</div>
		</div>
	</header>

	<main>
		<section class="section-box">
			<div class="section-header">
				<div class="section-title-group">
					<div class="section-icon doc-icon">
						<DocumentIcon />
					</div>
					<h2>Indicizza nuovo Paese</h2>
				</div>
			</div>
			<div class="upload-area">
				<input
					type="file"
					bind:this={fileInput}
					onchange={handleFileUpload}
					style="display: none;"
					accept=".pdf,.md"
				/>
				<button
					class="upload-btn"
					onclick={() => fileInput.click()}
					disabled={isUploading}
					aria-label="Carica documento"
				>
					{#if isUploading}
						<span class="spinner"></span>
						<span>Caricamento...</span>
					{:else if uploadDone}
						<CheckIcon />
						<span>Caricato</span>
					{:else}
						<span>Scegli File</span>
					{/if}
				</button>
			</div>
		</section>

		<section class="section-box">
			<div class="section-header">
				<div class="section-title-group">
					<div class="section-icon users-icon">
						<UsersIcon />
					</div>
					<h2>Utenti</h2>
				</div>
			</div>
			<div class="table-wrap">
				{#if users.length === 0}
					<p class="empty-msg">Nessun utente registrato</p>
				{:else}
					<table class="data-table">
						<thead>
							<tr>
								<th>Nome</th>
								<th>Email</th>
								<th>Ruolo</th>
							</tr>
						</thead>
						<tbody>
							{#each users as u (u.id_utente)}
								<tr class="table-row">
									<td>{u.nome} {u.cognome}</td>
									<td>{u.email}</td>
									<td
										><span class="role-badge" class:admin-badge={u.ruolo === 'admin'}
											>{u.ruolo}</span
										></td
									>
								</tr>
							{/each}
						</tbody>
					</table>
				{/if}
			</div>
		</section>

		<section class="section-box">
			<div class="section-header">
				<div class="section-title-group">
					<div class="section-icon globe-icon">
						<GlobeIcon />
					</div>
					<h2>Paesi Indicizzati</h2>
				</div>
			</div>
			<div class="table-wrap">
				{#if paesi.length === 0}
					<p class="empty-msg">Nessun paese indicizzato</p>
				{:else}
					<table class="data-table">
						<thead>
							<tr>
								<th>Paese</th>
								<th>Chunk Indicizzati</th>
							</tr>
						</thead>
						<tbody>
							{#each paesi as p (p.paese)}
								<tr class="table-row">
									<td>{p.paese}</td>
									<td>
										<span class="chunk-badge">{p.numChunk}</span>
									</td>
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
	* {
		font-family:
			-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif;
	}

	.admin-layout {
		display: flex;
		flex-direction: column;
		height: 100vh;
		background: #0a0a0f;
		color: #e8e8f0;
		overflow: hidden;
	}

	header {
		background: #0d0d14;
		border-bottom: 1px solid #1e1e2e;
		padding: 1.5rem 2rem;
		flex-shrink: 0;
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
	}

	.header-brand {
		display: flex;
		align-items: center;
		gap: 1.5rem;
		max-width: 1400px;
		margin: 0 auto;
		width: 100%;
	}

	.back-btn {
		width: 40px;
		height: 40px;
		background: transparent;
		border: 1px solid #2a2a3a;
		border-radius: 10px;
		color: #888;
		cursor: pointer;
		display: flex;
		align-items: center;
		justify-content: center;
		transition: all 0.25s;
		flex-shrink: 0;
	}

	.back-btn:hover {
		border-color: #e8d5a3;
		color: #e8d5a3;
		background: #111118;
	}

	.brand-content {
		display: flex;
		align-items: center;
		gap: 1rem;
	}

	.brand-icon {
		width: 40px;
		height: 40px;
		background: #d4c18a;
		border-radius: 10px;
		display: flex;
		align-items: center;
		justify-content: center;
		color: #0a0a0f;
	}

	.brand-content h1 {
		margin: 0;
		font-size: 1.3rem;
		font-weight: 700;
		color: #e8d5a3;
		letter-spacing: -0.01em;
	}

	main {
		flex: 1;
		overflow-y: auto;
		padding: 2rem;
		display: flex;
		flex-direction: column;
		gap: 2rem;
		max-width: 1400px;
		margin: 0 auto;
		width: 100%;
		scrollbar-width: thin;
		scrollbar-color: #2a2a3a transparent;
	}

	main::-webkit-scrollbar {
		width: 6px;
	}

	main::-webkit-scrollbar-track {
		background: transparent;
	}

	main::-webkit-scrollbar-thumb {
		background: #2a2a3a;
		border-radius: 3px;
	}

	.section-box {
		background: #111118;
		border: 1px solid #1e1e2e;
		border-radius: 16px;
		padding: 2rem;
		box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
		animation: fadeInUp 0.4s ease-out;
	}

	@keyframes fadeInUp {
		from {
			opacity: 0;
			transform: translateY(16px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.section-header {
		margin-bottom: 1.5rem;
		display: flex;
		align-items: center;
		justify-content: space-between;
	}

	.section-title-group {
		display: flex;
		align-items: center;
		gap: 1rem;
	}

	.section-icon {
		width: 36px;
		height: 36px;
		border-radius: 10px;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 1.2rem;
		flex-shrink: 0;
		color: #0a0a0f;
	}

	.doc-icon {
		background: #c89760;
	}

	.users-icon {
		background: #5a9fb8;
	}

	.globe-icon {
		background: #6ab9a6;
	}

	.section-box h2 {
		margin: 0;
		font-size: 1.25rem;
		color: #e8d5a3;
		font-weight: 700;
		letter-spacing: -0.01em;
	}

	.upload-area {
		display: flex;
		gap: 1rem;
		flex-wrap: wrap;
	}

	.upload-btn {
		padding: 1rem 1.5rem;
		background: #d4c18a;
		color: #0a0a0f;
		border: none;
		border-radius: 10px;
		cursor: pointer;
		font-size: 1rem;
		font-weight: 700;
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.6rem;
		min-width: 140px;
		transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
	}

	.upload-btn:hover:not(:disabled) {
		transform: translateY(-2px);
	}

	.upload-btn:active:not(:disabled) {
		transform: translateY(0);
	}

	.upload-btn:disabled {
		opacity: 0.6;
		cursor: not-allowed;
	}

	.spinner {
		width: 16px;
		height: 16px;
		border: 2.5px solid rgba(10, 10, 15, 0.3);
		border-top-color: #0a0a0f;
		border-radius: 50%;
		animation: spin 0.8s linear infinite;
		display: inline-block;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}

	.empty-msg {
		color: #555;
		font-size: 0.95rem;
		padding: 2rem 0;
		text-align: center;
		margin: 0;
	}

	.table-wrap {
		overflow-x: auto;
		border-radius: 10px;
		border: 1px solid #1a1a28;
	}

	.data-table {
		width: 100%;
		border-collapse: collapse;
		font-size: 0.95rem;
	}

	thead tr {
		background: #111118;
		border-bottom: 2px solid #1e1e2e;
	}

	th {
		padding: 1rem;
		text-align: left;
		color: #888;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		font-size: 0.8rem;
	}

	.table-row {
		border-bottom: 1px solid #1a1a28;
		transition: background-color 0.2s;
	}

	.table-row:hover {
		background: #14141f;
	}

	td {
		padding: 1rem;
		color: #c0c0d8;
	}

	.role-badge,
	.chunk-badge {
		display: inline-block;
		padding: 0.4rem 0.8rem;
		border-radius: 8px;
		font-size: 0.8rem;
		font-weight: 600;
		letter-spacing: 0.05em;
		text-transform: uppercase;
	}

	.role-badge {
		background: #1a1a2e;
		color: #b0b0c8;
	}

	.role-badge.admin-badge {
		background: linear-gradient(135deg, #4a3a6a 0%, #3a2a5a 100%);
		color: #d8b8ff;
	}

	.chunk-badge {
		background: #1e2e2a;
		color: #a8d8c8;
	}
</style>
