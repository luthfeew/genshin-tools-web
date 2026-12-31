<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Icon from '#lib/components/Icon.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { auth } from '#lib/auth.svelte.ts';

	let { children } = $props();
	let ready = $state(false);

	const nav = $derived([
		{ href: '/app', label: 'Dashboard', icon: 'home' },
		{ href: '/app/connections', label: 'Koneksi', icon: 'link' },
		{ href: '/app/wishes', label: 'Analisis Wish', icon: 'sparkles' },
		{ href: '/app/tools', label: 'Tools', icon: 'wrench' },
		...(auth.user?.is_admin
			? [{ href: '/app/admin', label: 'Pencarian Publik', icon: 'shield' }]
			: [])
	]);

	onMount(async () => {
		const user = await auth.ensure();
		if (!user) {
			await goto('/login');
			return;
		}
		ready = true;
	});

	function isActive(href: string): boolean {
		const path = page.url.pathname;
		return href === '/app' ? path === '/app' : path.startsWith(href);
	}

	async function logout() {
		await auth.logout();
		await goto('/login');
	}
</script>

{#if !ready}
	<div class="flex min-h-screen items-center justify-center">
		<Spinner label="Memeriksa sesi..." />
	</div>
{:else}
	<div class="min-h-screen lg:flex">
		<aside class="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-white/8 bg-night-900/60 p-5 lg:flex">
			<a href="/app" class="flex items-center gap-2.5 px-1">
				<span
					class="flex size-9 items-center justify-center rounded-xl bg-gold-400 text-base font-black text-night-950"
				>
					G
				</span>
				<span class="font-display text-lg font-bold text-white">Genshin Tools</span>
			</a>

			<nav class="mt-8 flex-1 space-y-1">
				{#each nav as item}
					<a
						href={item.href}
						class="nav-link {isActive(item.href) ? 'nav-link-active' : ''}"
					>
						<Icon name={item.icon} />
						{item.label}
					</a>
				{/each}
				<div class="my-4 border-t border-white/8"></div>
				<a href="/legal" class="nav-link">
					<Icon name="shield" />
					Disclaimer & Privasi
				</a>
			</nav>

			<div class="rounded-xl border border-white/8 bg-white/[0.03] p-3">
				<p class="truncate text-sm font-semibold text-white">{auth.user?.display_name}</p>
				<p class="truncate text-xs text-mist-400">{auth.user?.email}</p>
				<button class="btn-secondary mt-3 w-full py-2 text-xs" onclick={logout}>
					<Icon name="logout" /> Keluar
				</button>
			</div>
		</aside>

		<div class="min-w-0 flex-1">
			<header class="border-b border-white/8 bg-night-900/70 px-4 py-3 backdrop-blur lg:hidden">
				<div class="flex items-center justify-between">
					<a href="/app" class="flex items-center gap-2">
						<span
							class="flex size-8 items-center justify-center rounded-lg bg-gold-400 text-sm font-black text-night-950"
						>
							G
						</span>
						<span class="font-display font-bold text-white">Genshin Tools</span>
					</a>
					<button class="btn-ghost px-2 py-1.5 text-xs" onclick={logout}>
						<Icon name="logout" /> Keluar
					</button>
				</div>
				<nav class="scrollbar-thin mt-3 flex gap-1.5 overflow-x-auto">
					{#each nav as item}
						<a
							href={item.href}
							class="nav-link shrink-0 px-3 py-2 text-xs whitespace-nowrap {isActive(item.href)
								? 'nav-link-active'
								: ''}"
						>
							{item.label}
						</a>
					{/each}
				</nav>
			</header>

			<main class="px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
				<div class="mx-auto max-w-6xl">
					{@render children()}
				</div>
			</main>
		</div>
	</div>
{/if}
