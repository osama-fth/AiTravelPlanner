<script lang="ts">
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';
	import MarkdownIt from 'markdown-it';
	import DOMPurify from 'isomorphic-dompurify';
	import PlaneIcon from './icons/PlaneIcon.svelte';

	interface Props {
		role: 'user' | 'assistant';
		content: string;
		reasoning?: string | null;
		status?: string | null;
	}

	const { role, content, reasoning = null, status = null }: Props = $props();
	const hasReasoning = $derived(!!reasoning && reasoning.trim().length > 0);
	const isSystemMessage = $derived(
		role === 'assistant' &&
		!!status &&
		['error', 'timeout', 'cancelled', 'blocked', 'empty', 'validation', 'exception'].includes(status)
	);

	const md = new MarkdownIt({
		breaks: true,
		linkify: false,
		html: false
	});

	function renderContent(text: string): string {
		const rawHtml = md.render(text ?? '');
		return DOMPurify.sanitize(rawHtml);
	}
</script>

<div class="message-row {role}">
	{#if role === 'assistant'}
		<div class="avatar assistant-avatar"><PlaneIcon /></div>
	{/if}
	{#if role === 'user'}
		<div class="avatar user-avatar">
			{storeLoggedUser?.user.nome.charAt(0)}{storeLoggedUser?.user.cognome.charAt(0)}
		</div>
	{/if}

	<div class="message-column {role}">
		{#if role === 'assistant' && hasReasoning}
			<details class="reasoning">
				<summary>Ragionamento</summary>
				<div class="reasoning-content markdown">{@html renderContent(reasoning)}</div>
			</details>
		{/if}

		<div class="bubble {role}" class:alert={isSystemMessage}>
			{#if role === 'assistant'}
				<div class="content markdown">{@html renderContent(content)}</div>
			{:else}
				<div class="content">{content}</div>
			{/if}
		</div>
	</div>
</div>

<style>
	.message-row {
		display: flex;
		align-items: flex-start;
		gap: 0.75rem;
		max-width: 100%;
		animation: fadeUp 0.3s ease forwards;
	}

	.message-row.user {
		flex-direction: row-reverse;
	}

	@keyframes fadeUp {
		from {
			opacity: 0;
			transform: translateY(8px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.message-column {
		display: flex;
		flex-direction: column;
		gap: 0.4rem;
		max-width: 72%;
	}

	.message-column.user {
		align-items: flex-end;
	}

	.avatar {
		width: 34px;
		height: 34px;
		border-radius: 50%;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.8rem;
		flex-shrink: 0;
		margin-top: 2px;
	}

	.assistant-avatar {
		background: #1e1e2e;
		border: 1px solid #e8d5a3;
		color: #e8d5a3;
		font-size: 1rem;
	}

	.user-avatar {
		background: #e8d5a3;
		color: #0a0a0f;
		font-weight: bold;
		font-family: 'system-ui', serif;
	}

	.bubble {
		padding: 0.85rem 1.1rem;
		border-radius: 16px;
		line-height: 1.6;
		font-size: 0.93rem;
	}

	.reasoning {
		background: #0f0f18;
		border: 1px dashed #2a2a3a;
		border-radius: 10px;
		padding: 0.5rem 0.75rem;
		color: #b0b0c8;
		font-size: 0.82rem;
	}

	.reasoning summary {
		cursor: pointer;
		color: #e8d5a3;
		font-weight: 600;
		list-style: none;
	}

	.reasoning summary::-webkit-details-marker {
		display: none;
	}

	.reasoning-content {
		margin-top: 0.4rem;
	}

	.bubble.assistant {
		background: #111118;
		border: 1px solid #2a2a3a;
		color: #d0d0e0;
		border-top-left-radius: 4px;
		font-family: 'system-ui', serif;
	}

	.bubble.assistant.alert {
		background: #1a0f12;
		border: 1px solid #4a2a31;
		color: #f0c6cc;
	}

	.bubble.user {
		background: #e8d5a3;
		color: #0a0a0f;
		border-top-right-radius: 4px;
		font-family: 'system-ui', serif;
		font-weight: 500;
	}

	.content.markdown :global(h2) {
		font-size: 1.05rem;
		color: #e8d5a3;
		margin: 0.8rem 0 0.4rem;
		font-family: 'system-ui', serif;
	}

	.content.markdown :global(h3) {
		font-size: 0.95rem;
		color: #c8b88a;
		margin: 0.6rem 0 0.3rem;
	}

	.content.markdown :global(ul) {
		padding-left: 1.2rem;
		margin: 0.4rem 0;
	}

	.content.markdown :global(li) {
		margin: 0.2rem 0;
		color: #b0b0c8;
	}

	.content.markdown :global(strong) {
		color: #e8d5a3;
		font-weight: 600;
	}

	.content.markdown :global(p) {
		margin: 0.4rem 0;
	}

	.content.markdown :global(a) {
		color: #d6c18a;
		text-decoration: underline;
	}

	.content.markdown :global(code) {
		background: #1a1a24;
		padding: 0.1rem 0.3rem;
		border-radius: 4px;
		font-family:
			ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New',
			monospace;
		font-size: 0.85em;
	}

	.content.markdown :global(pre) {
		background: #0f0f18;
		padding: 0.7rem 0.9rem;
		border-radius: 8px;
		overflow-x: auto;
	}
</style>
