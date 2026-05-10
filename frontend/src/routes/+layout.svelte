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
    *{
        border: none;
        margin: 0;
        padding: 0;
    }

</style>
