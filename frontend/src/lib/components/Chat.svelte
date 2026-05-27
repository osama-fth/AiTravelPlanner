<script lang="ts">
	import { onDestroy, tick } from 'svelte';
	import Message from '$lib/components/Message.svelte';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import { storeConversation, PERSISTED_STATUSES } from '$lib/store/storeConversation.svelte';
	import SendIcon from './icons/SendIcon.svelte';
	import StopIcon from './icons/StopIcon.svelte';
	import PlaneIcon from './icons/PlaneIcon.svelte';

	interface Props {
		titolo: string;
	}
	const { titolo: titoloIniziale }: Props = $props();
	let titolo = $derived(titoloIniziale);

	let inputValue = $state('');
	let chatContainer: HTMLDivElement;
	let cancelRequested = false;
	let toastMessage = $state('');
	let toastVisible = $state(false);
	let toastTimeout: ReturnType<typeof setTimeout> | null = null;

	const fraseCaricamento = [
		'Stiamo elaborando la tua richiesta',
		'Un momento, stiamo processando',
		'Analizziamo il tuo messaggio',
		'Cercando la risposta migliore',
		'Stiamo riflettendo sulla tua domanda',
		'Elaborazione in corso',
		'Attendiamo un istante',
		'Stiamo raccogliendo le informazioni',
		'Processamento in corso'
	];

	let indicefraseAttuale = $state(0);
	let fraseAttuale = $derived(fraseCaricamento[indicefraseAttuale]);
	let timerFrase: ReturnType<typeof setInterval> | null = null;
	let timerTitolo: ReturnType<typeof setInterval> | null = null;
	const titoloRefreshMs = 60000; // 60 sec

	async function scrollToBottom() {
		await tick();
		if (chatContainer) {
			chatContainer.scrollTop = chatContainer.scrollHeight;
		}
	}

	async function handleSend() {
		const message = inputValue.trim();
		if (!message || storeConversation.loading) return;

		const userId = storeLoggedUser.user.id_utente!;
		const sessionId = storeConversation.currentSessionId;
		const isFirst = storeConversation.nuovaChat;

		// messaggio utente: sempre visibile in chat
		storeConversation.messages.push({ role: 'user', content: message });
		inputValue = '';

		// Titolo provvisorio immediato (testo utente troncato)
		if (isFirst) {
			titolo = message.length > 60 ? message.slice(0, 57) + '...' : message;
		}

		const result = await storeConversation.sendMessage(userId, sessionId, message);

		if (result) {
			storeConversation.messages.push({
				role: 'assistant',
				content: result.response,
				reasoning: result.reasoning ?? null,
				status: result.status ?? 'ok'
			});
		}

		// Considero la sessione "esistente" su DB solo se la run è stata persistita
		// (ok dal modello oppure blocked dal guardrail e salvata manualmente).
		const isPersisted = !!result && PERSISTED_STATUSES.has(result.status ?? '');

		if (isFirst && isPersisted) {
			// Titolo definitivo dall'LLM (lo legge dal DB)
			const llmName = await storeConversation.fetchSessionName(sessionId);
			if (llmName) titolo = llmName;

			await storeConversation.fetchSessions(userId);
			storeConversation.nuovaChat = false;
		}

		// Se invece il primo messaggio ha generato un errore tecnico/timeout/cancel,
		// non flippiamo nuovaChat: l'utente al refresh non vedrà nulla (coerente),
		// e in questa stessa pagina può riprovare. Se vuole "abbandonare" il
		// messaggio user effimero, basta cliccare "Nuova chat".

		cancelRequested = false;
		await scrollToBottom();
	}

	async function handleStop() {
		if (!storeConversation.loading) return;
		cancelRequested = true;
		const userId = storeLoggedUser.user.id_utente!;
		const sessionId = storeConversation.currentSessionId;
		await storeConversation.cancelRun(userId, sessionId);
		cancelRequested = false;
		showToast('La richiesta è stata interrotta.');
	}

	function showToast(message: string) {
		toastMessage = message;
		toastVisible = true;
		if (toastTimeout) {
			clearTimeout(toastTimeout);
		}
		toastTimeout = setTimeout(() => {
			toastVisible = false;
		}, 5000);
	}

	function handleKeydown(e: KeyboardEvent) {
		if (e.key === 'Enter' && !e.shiftKey) {
			e.preventDefault();
			handleSend();
		}
	}

	let textareaEl: HTMLTextAreaElement;

	function autoResize() {
		if (!textareaEl) return;
		textareaEl.style.height = '0px';
		textareaEl.style.height = `${textareaEl.scrollHeight}px`;
	}

	async function refreshTitolo() {
		const sessionId = storeConversation.currentSessionId;
		if (!sessionId) return;
		const llmName = await storeConversation.fetchSessionName(sessionId);
		if (llmName && llmName !== titolo) {
			titolo = llmName;
		}
		storeConversation.fetchSessions(storeLoggedUser.user.id_utente!);
	}

	$effect(() => {
		storeConversation.messages.length;
		scrollToBottom();
	});

	$effect(() => {
		if (storeConversation.loading) {
			if (!timerFrase) {
				indicefraseAttuale = Math.floor(Math.random() * fraseCaricamento.length);
				timerFrase = setInterval(() => {
					indicefraseAttuale = Math.floor(Math.random() * fraseCaricamento.length);
				}, 4000);
			}
		} else {
			if (timerFrase) {
				clearInterval(timerFrase);
				timerFrase = null;
			}
		}
	});

	$effect(() => {
		if (!timerTitolo) {
			refreshTitolo();
			timerTitolo = setInterval(refreshTitolo, titoloRefreshMs);
		}
	});

	onDestroy(() => {
		if (timerFrase) clearInterval(timerFrase);
		if (timerTitolo) clearInterval(timerTitolo);
	});
</script>

<div class="chat-wrapper">
	<!-- Header fisso -->
	<div class="chat-header">
		<h2 class="chat-title">{titolo}</h2>
	</div>

	<!-- Area messaggi -->
	<div class="messages-area" bind:this={chatContainer}>
		{#if storeConversation.messages.length === 0}
			<div class="empty-state">
				<div class="empty-icon"><PlaneIcon /></div>
				<p class="empty-title">Pianifichiamo un viaggio?</p>
				<p class="empty-sub">Dimmi dove vuoi andare e ti aiuterò a organizzare tutto.</p>
			</div>
		{:else}
			<div class="messages-list">
				{#each storeConversation.messages as message}
					<Message
						role={message.role}
						content={message.content}
						reasoning={message.reasoning}
						status={message.status}
					/>
				{/each}

				{#if storeConversation.loading}
					<div class="message-row assistant">
						<div class="avatar assistant-avatar"><PlaneIcon /></div>
						<div class="bubble assistant typing">
							<span class="typing-text">{fraseAttuale}</span>
							<span class="dots-1">.</span>
							<span class="dots-2">.</span>
							<span class="dots-3">.</span>
						</div>
					</div>
				{/if}
			</div>
		{/if}
	</div>

	<!-- Input area -->
	<div class="input-area">
		<div class="input-wrapper">
			<textarea
				bind:this={textareaEl}
				bind:value={inputValue}
				oninput={autoResize}
				onkeydown={handleKeydown}
				rows="1"
				style="overflow: hidden;"
				placeholder="Come posso aiutarti?"
			></textarea>
			{#if storeConversation.loading}
				<button onclick={handleStop} class="stop-btn" aria-label="Stop">
					<StopIcon />
				</button>
			{:else}
				<button
					onclick={handleSend}
					disabled={!inputValue.trim()}
					class="send-btn"
					aria-label="Invia"
				>
					<SendIcon />
				</button>
			{/if}
		</div>
		<p class="input-hint">Premi Invio per inviare, Shift+Invio per andare a capo</p>
	</div>

	{#if toastVisible}
		<div class="toast" role="status" aria-live="polite">{toastMessage}</div>
	{/if}
</div>

<style>
	.chat-wrapper {
		display: flex;
		flex-direction: column;
		height: 100vh;
		overflow: hidden;
		position: relative;
	}

	.chat-header {
		padding: 1.25rem 2rem;
		border-bottom: 1px solid #1e1e2e;
		backdrop-filter: blur(12px);
		background: rgba(10, 10, 15, 0.8);
		flex-shrink: 0;
        height: 32px;
        display: flex;
        align-items: center;
        
	}

	.chat-title {
		font-family: 'system-ui', serif;
		font-size: 1.1rem;
		color: #e8d5a3;
		font-weight: normal;
		margin: 0;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		height: 25px;
	}

	.messages-area {
		flex: 1;
		overflow-y: auto;
		padding: 2rem;
		scrollbar-width: thin;
		scrollbar-color: #2a2a3a transparent;
	}

	.messages-area::-webkit-scrollbar {
		width: 4px;
	}
	.messages-area::-webkit-scrollbar-track {
		background: transparent;
	}
	.messages-area::-webkit-scrollbar-thumb {
		background: #2a2a3a;
		border-radius: 4px;
	}

	.empty-state {
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		height: 100%;
		gap: 0.75rem;
		color: #444;
	}

	.empty-icon {
		font-size: 3rem;
		opacity: 0.4;
		animation: fly 2s ease-in-out infinite;
	}

	@keyframes fly {
		0% {
			transform: translateY(12px);
		}
		25% {
			transform: translateY(0);
		}
		50% {
			transform: translateY(12px);
		}
		75% {
			transform: translateY(0);
		}
		100% {
			transform: translateY(12px);
		}
	}

	.empty-title {
		font-family: 'system-ui', serif;
		font-size: 1.2rem;
		color: #555;
		margin: 0;
	}

	.empty-sub {
		font-size: 0.85rem;
		color: #444;
		margin: 0;
		text-align: center;
		max-width: 300px;
	}

	.messages-list {
		display: flex;
		flex-direction: column;
		gap: 1.25rem;
		width: 70%;
		margin: 0 auto;
	}

	.message-row {
		display: flex;
		align-items: flex-start;
		gap: 0.75rem;
	}

	.avatar {
		width: 34px;
		height: 34px;
		border-radius: 50%;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
	}

	.assistant-avatar {
		background: #1e1e2e;
		border: 1px solid #e8d5a3;
		color: #e8d5a3;
		font-size: 1rem;
	}

	.bubble.assistant.typing {
		background:  #0f0f18;
		border: 1px solid #2a2a3a;
		padding: 1rem 1.25rem;
		border-radius: 16px;
		border-top-left-radius: 4px;
		display: flex;
		align-items: center;
		box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
        animation: pulse 1.5s ease-in-out infinite;
	}

	.typing-text {
		color: #d0d0e0;
		font-size: 0.95rem;
		line-height: 1.5;
		animation: fadeInOut 0.5s cubic-bezier(0.4, 0, 0.2, 1);
	}

	@keyframes fadeInOut {
		0% {
			opacity: 0.3;
		}
		50% {
			opacity: 1;
		}
		100% {
			opacity: 0.8;
		}
	}

	@keyframes bounce {
		0%,
		80%,
		100% {
			transform: translateY(0);
		}
		40% {
			transform: translateY(-6px);
		}
	}

	/* Input */
	.input-area {
		height: fit-content;
		padding: 20px 60px;
		display: flex;
		flex-direction: column;
		align-items: center;
	}

	.input-wrapper {
		display: flex;
		align-items: center;
		height: fit-content;
		width: 60%;
		gap: 0.75rem;
		background: #111118;
		border: 1px solid #2a2a3a;
		border-radius: 12px;
		padding: 0.75rem 0.75rem 0.75rem 1rem;
		transition: border-color 0.2s;
	}

	.input-wrapper:focus-within {
		border-color: #e8d5a350;
	}

	textarea {
		width: 100%;
		height: fit-content;
		background: transparent;
		border: none;
		outline: none;
		color: #e8e8f0;
		font-family: 'system-ui', serif;
		font-size: 0.95rem;
		resize: none;
		line-height: 1.5;
	}

	textarea::placeholder {
		color: #444;
	}

	.send-btn {
		width: 36px;
		height: 36px;
		border-radius: 8px;
		border: none;
		background: #e8d5a3;
		color: #0a0a0f;
		cursor: pointer;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
		transition:
			opacity 0.2s,
			transform 0.15s;
	}

	.send-btn:hover:not(:disabled) {
		opacity: 0.85;
		transform: scale(1.05);
	}
	.send-btn:disabled {
		opacity: 0.3;
		cursor: not-allowed;
	}

	.stop-btn {
		width: 36px;
		height: 36px;
		border-radius: 8px;
		border: 1px solid #632b25;
		background: #d26459;
		color: #0a0a0f;
		cursor: pointer;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
		transition:
			opacity 0.2s,
			transform 0.15s;
	}

	.stop-btn:hover {
		opacity: 0.85;
		transform: scale(1.05);
	}

	.input-hint {
		margin: 0.4rem 0 0;
		font-size: 0.72rem;
		color: #333;
		text-align: center;
	}

	.toast {
		position: absolute;
		right: 24px;
		top: 24px;
		background: #b32924;
		border: 1px solid #7e1a17;
		color: #fff2f2;
		padding: 0.85rem 1.1rem;
		border-radius: 12px;
		font-size: 0.95rem;
		z-index: 10;
	}
	@keyframes dots-loading {
		0%,
		60%,
		100% {
			opacity: 0.3;
		}
		30% {
			opacity: 1;
		}
	}

	.dots-1 {
		animation: dots-loading 1.2s infinite;
		animation-delay: 0s;
	}

	.dots-2 {
		animation: dots-loading 1.2s infinite;
		animation-delay: 0.2s;
	}

	.dots-3 {
		animation: dots-loading 1.2s infinite;
		animation-delay: 0.4s;
	}

    @keyframes pulse {
    0%, 100% {
        opacity: 1;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15);
    }
    50% {
        opacity: 0.7;
        box-shadow: 0 4px 20px rgba(232, 213, 163, 0.1);
    }
}

</style>
