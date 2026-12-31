<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import Alert from '#lib/components/Alert.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import WishStatsView from '#lib/components/WishStatsView.svelte';
	import { errorMessage, publicApi } from '#lib/api.ts';
	import { formatDateTime } from '#lib/format.ts';
	import { WISH_BANNER_NAMES, gameMeta } from '#lib/games.ts';
	import type { ShareView } from '#lib/types.ts';

	let token = $derived(page.params.token ?? '');
	let view = $state<ShareView | null>(null);
	let loading = $state(true);
	let error = $state('');

	$effect(() => {
		const current = token;
		if (!current) return;
		untrack(async () => {
			loading = true;
			error = '';
			view = null;
			try {
				view = await publicApi.share(current);
			} catch (e) {
				error = errorMessage(e);
			} finally {
				loading = false;
			}
		});
	});

	let meta = $derived(view ? gameMeta(view.game) : null);
</script>

<svelte:head><title>{view ? `Statistik ${gameMeta(view.game).wishLabel} — ${view.owner_name}` : 'Statistik Gacha'} — Genshin Tools</title></svelte:head>

<div class="min-h-screen">
	<header class="mx-auto flex max-w-5xl items-center justify-between px-5 py-5">
		<a href="/" class="flex items-center gap-2.5">
			<span class="flex size-9 items-center justify-center rounded-xl bg-gold-400 text-base font-black text-night-950">G</span>
			<span class="font-display text-lg font-bold text-white">Genshin Tools</span>
		</a>
		<a class="btn-primary px-4 py-2 text-sm" href="/register">Buat analisis sendiri</a>
	</header>

	<main class="mx-auto max-w-5xl px-5 pb-16">
		{#if loading}
			<div class="card-pad"><Spinner label="Memuat statistik..." /></div>
		{:else if error}
			<div class="space-y-4">
				<Alert kind="error" message={error} />
				<a class="btn-secondary" href="/">Kembali ke beranda</a>
			</div>
		{:else if view && meta}
			<div class="mb-6">
				<p class="badge border border-gold-400/25 bg-gold-400/10 text-gold-300">
					<span class="size-1.5 rounded-full bg-gold-400"></span>
					{meta.name} · {meta.wishLabel}
				</p>
				<h1 class="font-display mt-3 text-2xl font-bold text-white sm:text-4xl">
					Statistik {meta.wishLabel} milik {view.owner_name}
				</h1>
				<p class="mt-2 text-sm text-mist-400">
					Dibagikan {formatDateTime(view.created_at)} · {view.stats.include_uid && view.stats.uid
						? `UID ${view.stats.uid}`
						: 'UID disembunyikan'} · diperbarui {formatDateTime(view.stats.updated_at)}
				</p>
			</div>

			<WishStatsView stats={view.stats} />

			{#if view.pulls.length > 0}
				<section class="card mt-5 overflow-hidden">
					<div class="flex items-center justify-between border-b border-white/8 px-5 py-4">
						<h2 class="text-base font-bold text-white">Riwayat Terbaru</h2>
						<span class="text-xs text-mist-400">{view.pulls.length} pull terakhir</span>
					</div>
					<div class="scrollbar-thin overflow-x-auto">
						<table class="table-base">
							<thead>
								<tr><th>Nama</th><th>Banner</th><th>Rarity</th><th>Waktu</th></tr>
							</thead>
							<tbody>
								{#each view.pulls.slice(0, 100) as pull (pull.wish_id)}
									<tr>
										<td class="font-semibold {pull.rarity === 5 ? 'text-gold-300' : pull.rarity === 4 ? 'text-violet-400' : 'text-mist-200'}">
											{pull.name}
										</td>
										<td class="text-xs text-mist-400">
											{WISH_BANNER_NAMES[pull.banner_type] ?? `Banner ${pull.banner_type}`}
										</td>
										<td class="whitespace-nowrap text-gold-400">{'★'.repeat(pull.rarity)}</td>
										<td class="whitespace-nowrap text-xs text-mist-400">{formatDateTime(pull.time)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</section>
			{/if}

			<div class="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-white/8 pt-6 text-xs text-mist-400">
				<p>Fan-made project, tidak berafiliasi dengan HoYoverse. Data berasal dari riwayat gacha HoYoLAB yang diimpor pemilik akun.</p>
				<a class="text-gold-300 hover:text-gold-400" href="/">Genshin Tools</a>
			</div>
		{/if}
	</main>
</div>
