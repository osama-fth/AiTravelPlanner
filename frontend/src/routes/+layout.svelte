<script lang="ts">
	import favicon from '$lib/assets/favicon.svg';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { storeLoggedUser } from '$lib/store/storeUser.svelte';

	let { children } = $props();

	onMount(() => {
		const isLogged = !!storeLoggedUser.user.email;
		const path = window.location.pathname;

		if (isLogged && (path === '/login' || path === '/')) {
			goto('/dashboard');
			return;
		}
		if (!isLogged && path.startsWith('/dashboard')) {
			goto('/login');
		}
	});
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{@render children()}

<style>
	:global(html),
	:global(body) {
		min-height: 100%;
		margin: 0;
		background:
			radial-gradient(circle at top, rgba(232, 213, 163, 0.12), transparent 32%),
			linear-gradient(180deg, #0a0a0f 0%, #090b12 100%);
		color: #e8e8f0;
		font-family: 'IBM Plex Sans', 'Avenir Next', 'Segoe UI', sans-serif;
	}

	:global(*) {
		box-sizing: border-box;
	}
</style>
