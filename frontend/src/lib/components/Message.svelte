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
		loadingText?: string | null;
	}

	const { role, content, reasoning = null, status = null, loadingText = null }: Props = $props();
	const hasReasoning = $derived(!!reasoning && reasoning.trim().length > 0);
	const isSystemMessage = $derived(
		role === 'assistant' &&
			!!status &&
			['error', 'timeout', 'cancelled', 'blocked', 'empty', 'validation', 'exception'].includes(
				status
			)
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
				{#if loadingText && !content}
					<span class="typing-text">{loadingText}</span>
					<span class="dots-1">.</span>
					<span class="dots-2">.</span>
					<span class="dots-3">.</span>
				{:else}
					<div class="content markdown">{@html renderContent(content)}</div>
				{/if}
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
		animation: fadeUp 0.4s cubic-bezier(0.34, 1.56, 0.64, 1);
	}

	.message-row.user {
		flex-direction: row-reverse;
	}

	@keyframes fadeUp {
		from {
			opacity: 0;
			transform: translateY(12px);
		}
		to {
			opacity: 1;
			transform: translateY(0);
		}
	}

	.message-column {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		max-width: 72%;
	}

	.message-column.user {
		align-items: flex-end;
	}

	.avatar {
		width: 36px;
		height: 36px;
		border-radius: 50%;
		display: flex;
		align-items: center;
		justify-content: center;
		font-size: 0.8rem;
		flex-shrink: 0;
		margin-top: 2px;
		font-weight: 700;
	}

	.assistant-avatar {
		background: #15151f;
		border: 2px solid #e8d5a3;
		color: #e8d5a3;
		font-size: 1.1rem;
	}

	.user-avatar {
		background: #d4c18a 100%;
		color: #0a0a0f;
		font-family:
			-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif;
	}

	.bubble {
		padding: 0.95rem 1.2rem;
		border-radius: 16px;
		line-height: 1.6;
		font-size: 0.95rem;
		font-family:
			-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', sans-serif;
		word-wrap: break-word;
	}

	.reasoning {
		background: #0c0c14 100%;
		border: 1px dashed #3a3a4a;
		border-radius: 10px;
		padding: 0.75rem 1rem;
		color: #b0b0c8;
		font-size: 0.82rem;
	}

	.reasoning summary {
		cursor: pointer;
		color: #e8d5a3;
		font-weight: 700;
		list-style: none;
		user-select: none;
		letter-spacing: 0.01em;
	}

	.reasoning summary::-webkit-details-marker {
		display: none;
	}

	.reasoning summary::before {
		content: '▶ ';
		display: inline-block;
		transform: rotate(0deg);
		transition: transform 0.2s;
		margin-right: 0.4rem;
	}

	.reasoning[open] summary::before {
		transform: rotate(90deg);
	}

	.reasoning-content {
		margin-top: 0.6rem;
	}

	.bubble.assistant {
		background: #0f0f18 100%;
		border: 1px solid #2a2a3a;
		color: #d0d0e0;
		border-top-left-radius: 4px;
	}

	.bubble.assistant.alert {
		background: #150a0c 100%;
		border: 1px solid #5a2a30;
		color: #f0c6cc;
	}

	.bubble.user {
		background: #d4c18a 100%;
		color: #0a0a0f;
		border-top-right-radius: 4px;
		font-weight: 500;
	}

	.content.markdown :global(h2) {
		font-size: 1.05rem;
		color: #e8d5a3;
		margin: 1rem 0 0.5rem;
		font-weight: 700;
		letter-spacing: -0.01em;
	}

	.content.markdown :global(h3) {
		font-size: 0.95rem;
		color: #d4c18a;
		margin: 0.8rem 0 0.4rem;
		font-weight: 600;
	}

	.content.markdown :global(ul),
	.content.markdown :global(ol) {
		padding-left: 1.4rem;
		margin: 0.6rem 0;
	}

	.content.markdown :global(li) {
		margin: 0.3rem 0;
		color: #b0b0c8;
	}

	.content.markdown :global(strong) {
		color: #e8d5a3;
		font-weight: 700;
	}

	.content.markdown :global(em) {
		color: #d4c18a;
	}

	.content.markdown :global(p) {
		margin: 0.5rem 0;
	}

	.content.markdown :global(a) {
		color: #d6c18a;
		text-decoration: underline;
		text-decoration-color: rgba(214, 193, 138, 0.3);
		transition: color 0.2s;
	}

	.content.markdown :global(a:hover) {
		color: #e8d5a3;
		text-decoration-color: #e8d5a3;
	}

	.content.markdown :global(code) {
		background: rgba(0, 0, 0, 0.3);
		padding: 0.15rem 0.4rem;
		border-radius: 5px;
		font-family:
			ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', 'Courier New',
			monospace;
		font-size: 0.85em;
		color: #c8b88a;
	}

	.content.markdown :global(pre) {
		background: #0c0c14 100%;
		padding: 1rem;
		border-radius: 10px;
		overflow-x: auto;
		border: 1px solid #2a2a3a;
		margin: 0.8rem 0;
		box-shadow: inset 0 2px 8px rgba(0, 0, 0, 0.3);
	}

	.content.markdown :global(pre code) {
		background: transparent;
		padding: 0;
		color: #d4c18a;
	}

	.content.markdown :global(blockquote) {
		border-left: 3px solid #e8d5a3;
		padding-left: 1rem;
		margin: 0.8rem 0;
		color: #b0b0c8;
		font-style: italic;
	}

	.content.markdown :global(hr) {
		border: none;
		border-top: 1px solid #2a2a3a;
		margin: 1rem 0;
	}

	.content.markdown :global(table) {
		border-collapse: collapse;
		margin: 0.8rem 0;
		width: 100%;
	}

	.content.markdown :global(table th),
	.content.markdown :global(table td) {
		border: 1px solid #2a2a3a;
		padding: 0.6rem;
		text-align: left;
	}

	.content.markdown :global(table th) {
		background: rgba(232, 213, 163, 0.05);
		color: #e8d5a3;
		font-weight: 700;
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
</style>
