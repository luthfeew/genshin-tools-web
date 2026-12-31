<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import WishStatsView from '#lib/components/WishStatsView.svelte';
	import { connectionsApi, errorMessage, wishesApi } from '#lib/api.ts';
	import { formatDateTime, formatNumber, statusLabel } from '#lib/format.ts';
	import { GAME_KEYS, WISH_BANNER_NAMES, gameMeta } from '#lib/games.ts';
	import type { Connection, ShareLink, WishImport, WishListResponse, WishStats } from '#lib/types.ts';

	const PAGE_SIZE = 25;

	let connections = $state<Connection[]>([]);
	let loading = $state(true);
	let pageError = $state('');
	let notice = $state('');

	let connId = $state<number | null>(null);
	let game = $state('genshin');

	let stats = $state<WishStats | null>(null);
	let statsLoading = $state(false);
	let statsError = $state('');

	let pulls = $state<WishListResponse | null>(null);
	let pullsLoading = $state(false);
	let rarityFilter = $state('');
	let offset = $state(0);

	let shares = $state<ShareLink[]>([]);
	let includeUid = $state(false);
	let shareBusy = $state(false);

	let importJob = $state<WishImport | null>(null);
	let importing = $state(false);
	let importError = $state('');
	let importTick = $state(0);
	let pollTimer: ReturnType<typeof setInterval> | null = null;

	let currentConn = $derived(connections.find((c) => c.id === connId) ?? null);
	let meta = $derived(gameMeta(game));
	let games = $derived(
		currentConn ? GAME_KEYS.filter((g) => gameMeta(g).hasWishes && currentConn!.accounts.some((a) => a.game === g)) : []
	);
	let hasAuthkey = $derived(
		!!currentConn?.authkeys.some((k) => k.game === game && !k.expired) ||
			!!currentConn?.has_cookies
	);

	async function loadConnections() {
		loading = true;
		pageError = '';
		try {
			connections = await connectionsApi.list();
			const withWishes = connections.find((c) =>
				c.accounts.some((a) => gameMeta(a.game).hasWishes)
			);
			if (withWishes) {
				connId = withWishes.id;
				const firstGame = GAME_KEYS.find(
					(g) => gameMeta(g).hasWishes && withWishes.accounts.some((a) => a.game === g)
				);
				game = firstGame ?? 'genshin';
				await loadAllData();
			}
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			loading = false;
		}
	}

	onMount(loadConnections);
	onDestroy(stopPolling);

	async function loadAllData() {
		await Promise.all([loadStats(), loadPulls(), loadShares(), loadLatestImport()]);
	}

	async function loadStats() {
		if (!connId) return;
		statsLoading = true;
		statsError = '';
		try {
			stats = await wishesApi.stats(connId, game);
		} catch (e) {
			statsError = errorMessage(e);
			stats = null;
		} finally {
			statsLoading = false;
		}
	}

	async function loadPulls() {
		if (!connId) return;
		pullsLoading = true;
		try {
			pulls = await wishesApi.list(connId, {
				game,
				limit: PAGE_SIZE,
				offset,
				rarity: rarityFilter ? Number(rarityFilter) : undefined
			});
		} catch (e) {
			statsError = errorMessage(e);
		} finally {
			pullsLoading = false;
		}
	}

	async function loadShares() {
		if (!connId) return;
		try {
			shares = await wishesApi.listShares(connId, game);
		} catch {
			shares = [];
		}
	}

	async function loadLatestImport() {
		if (!connId) return;
		try {
			const imports = await wishesApi.listImports(connId, game);
			if (imports.length > 0 && (imports[0].status === 'pending' || imports[0].status === 'running')) {
				importJob = imports[0];
				importing = true;
				startPolling();
			}
		} catch {
			// ignore
		}
	}

	async function selectConnection(id: number) {
		connId = id;
		const c = connections.find((x) => x.id === id);
		const firstGame = c
			? (GAME_KEYS.find((g) => gameMeta(g).hasWishes && c.accounts.some((a) => a.game === g)) ?? 'genshin')
			: 'genshin';
		game = firstGame;
		resetView();
		await loadAllData();
	}

	async function selectGame(next: string) {
		if (game === next) return;
		game = next;
		resetView();
		await loadAllData();
	}

	function resetView() {
		offset = 0;
		rarityFilter = '';
		importJob = null;
		importing = false;
		importError = '';
		stats = null;
		pulls = null;
		shares = [];
		stopPolling();
	}

	function stopPolling() {
		if (pollTimer) {
			clearInterval(pollTimer);
			pollTimer = null;
		}
	}

	function startPolling() {
		stopPolling();
		pollTimer = setInterval(async () => {
			if (!connId || !importJob) return stopPolling();
			try {
				const job = await wishesApi.getImport(connId, importJob.id);
				importJob = job;
				importTick++;
				if (job.status === 'done' || job.status === 'failed') {
					importing = false;
					stopPolling();
					if (job.status === 'done') {
						notice =
							job.total_fetched > 0
								? `Impor selesai: ${formatNumber(job.total_fetched)} pull baru ditambahkan.`
								: 'Impor selesai: tidak ada pull baru.';
					}
					offset = 0;
					await Promise.all([loadStats(), loadPulls()]);
				}
			} catch (e) {
				importError = errorMessage(e);
			}
		}, 1500);
	}

	async function startImport() {
		if (!connId || importing) return;
		importError = '';
		notice = '';
		importing = true;
		try {
			importJob = await wishesApi.startImport(connId, game);
			startPolling();
		} catch (e) {
			importError = errorMessage(e);
			importing = false;
		}
	}

	async function runImportInline() {
		if (!connId || !importJob) return;
		importError = '';
		try {
			importJob = await wishesApi.runImport(connId, importJob.id);
			if (importJob.status === 'done') {
				importing = false;
				stopPolling();
				notice = `Impor selesai: ${formatNumber(importJob.total_fetched)} pull baru.`;
				offset = 0;
				await Promise.all([loadStats(), loadPulls()]);
			} else if (importJob.status === 'failed') {
				importing = false;
				importError = importJob.error ?? 'Impor gagal.';
				stopPolling();
			}
		} catch (e) {
			importError = errorMessage(e);
		}
	}

	async function clearWishes() {
		if (!connId) return;
		if (!window.confirm(`Hapus semua data ${meta.wishLabel} ${meta.short} yang tersimpan?`)) return;
		notice = '';
		try {
			const res = await wishesApi.clear(connId, game);
			notice = `${formatNumber(res.deleted)} baris data dihapus.`;
			offset = 0;
			await loadAllData();
		} catch (e) {
			statsError = errorMessage(e);
		}
	}

	async function changeRarity(value: string) {
		rarityFilter = value;
		offset = 0;
		await loadPulls();
	}

	async function page(direction: 1 | -1) {
		const next = offset + direction * PAGE_SIZE;
		if (next < 0) return;
		offset = next;
		await loadPulls();
	}

	async function createShare() {
		if (!connId || shareBusy) return;
		shareBusy = true;
		notice = '';
		try {
			const link = await wishesApi.createShare(connId, { game, include_uid: includeUid });
			shares = [link, ...shares];
			await copyText(shareUrl(link), link.token);
		} catch (e) {
			statsError = errorMessage(e);
		} finally {
			shareBusy = false;
		}
	}

	async function deleteShare(id: number) {
		if (!connId) return;
		try {
			await wishesApi.deleteShare(connId, id);
			shares = shares.filter((s) => s.id !== id);
		} catch (e) {
			statsError = errorMessage(e);
		}
	}

	function shareUrl(link: ShareLink): string {
		return `${window.location.origin}/s/${link.token}`;
	}

	let copied = $state('');

	async function copyText(value: string, key: string) {
		try {
			await navigator.clipboard.writeText(value);
			copied = key;
			setTimeout(() => {
				if (copied === key) copied = '';
			}, 2000);
		} catch {
			// clipboard may be unavailable (http/non-secure); the URL is still shown
		}
	}

	let totalPages = $derived(pulls ? Math.max(1, Math.ceil(pulls.total / PAGE_SIZE)) : 1);
	let currentPage = $derived(Math.floor(offset / PAGE_SIZE) + 1);
</script>

<svelte:head><title>Analisis Wish — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<div>
		<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">Analisis Wish</h1>
		<p class="mt-1 text-sm text-mist-400">
			Impor riwayat gacha dari HoYoLAB, lalu lihat pity counter, win rate 50/50, dan riwayat bintang 5.
		</p>
	</div>

	{#if pageError}<Alert kind="error" message={pageError} />{/if}

	{#if loading}
		<div class="card-pad"><Spinner label="Memuat koneksi..." /></div>
	{:else if connections.length === 0}
		<div class="card-pad py-10 text-center">
			<p class="text-base font-semibold text-white">Belum ada koneksi HoYoLAB</p>
			<p class="mx-auto mt-1 max-w-md text-sm text-mist-400">
				Tambahkan koneksi terlebih dahulu — cukup dengan authkey kalau kamu hanya ingin menganalisis
				riwayat gacha.
			</p>
			<a class="btn-primary mt-4" href="/app/connections"><Icon name="plus" /> Tambah koneksi</a>
		</div>
	{:else}
		<!-- Connection + game selector -->
		<div class="card-pad">
			<div class="grid gap-4 sm:grid-cols-2">
				<div>
					<label class="label" for="wish-conn">Koneksi</label>
					<select
						id="wish-conn"
						class="input"
						value={connId}
						onchange={(e) => selectConnection(Number((e.target as HTMLSelectElement).value))}
					>
						{#each connections as c}
							<option value={c.id}>{c.label}</option>
						{/each}
					</select>
				</div>
				<div>
					<label class="label" for="wish-game">Game</label>
					<select
						id="wish-game"
						class="input"
						value={game}
						onchange={(e) => selectGame((e.target as HTMLSelectElement).value)}
					>
						{#each games as g}
							<option value={g}>{gameMeta(g).name}</option>
						{/each}
					</select>
				</div>
			</div>
		</div>

		{#if notice}<Alert kind="success" message={notice} />{/if}

		<!-- Import status -->
		<section class="card-pad">
			<div class="flex flex-wrap items-start justify-between gap-4">
				<div>
					<h2 class="text-base font-bold text-white">Impor Riwayat {meta.wishLabel}</h2>
					<p class="mt-1 max-w-xl text-sm text-mist-400">
						Menarik riwayat {meta.wishLabel} dari HoYoLAB memakai authkey. Data baru disimpan di
						server sehingga analisis berikutnya tidak perlu mengambil ulang.
					</p>
					{#if !hasAuthkey}
						<p class="mt-2 text-xs text-gold-300">
							Belum ada authkey {meta.short} yang aktif dan koneksi ini tidak punya cookie.
							<a class="underline" href="/app/connections/{connId}">Tambahkan authkey di halaman koneksi</a>.
						</p>
					{/if}
				</div>
				<div class="flex flex-wrap gap-2">
					<button class="btn-primary" disabled={importing} onclick={startImport}>
						<Icon name="refresh" class="size-4" />
						{importing ? 'Mengimpor...' : stats && stats.total > 0 ? 'Impor ulang / sinkronkan' : 'Mulai impor'}
					</button>
					{#if stats && stats.total > 0}
						<button class="btn-danger" onclick={clearWishes}>
							<Icon name="trash" class="size-4" /> Hapus data
						</button>
					{/if}
				</div>
			</div>

			{#if importError}
				<div class="mt-4"><Alert kind="error" message={importError} /></div>
			{/if}
			{#if importJob}
				<div class="mt-4 rounded-xl border border-white/8 bg-white/[0.03] px-4 py-3">
					<div class="flex flex-wrap items-center justify-between gap-2">
						<span class="text-sm font-semibold text-mist-200">
							Status: <span class="text-white">{statusLabel(importJob.status)}</span>
							{#if importJob.status === 'running' || importJob.status === 'pending'}
								<span class="ml-2 text-xs text-mist-400">{importJob.total_fetched} pull diproses...</span>
							{/if}
						</span>
						<div class="flex items-center gap-2">
							<StatusBadge status={importJob.status} />
							{#if importJob.status === 'pending' || importJob.status === 'running'}
								{#if importTick >= 3}
									<button class="btn-secondary px-3 py-1.5 text-xs" onclick={runImportInline}>
										Jalankan di request ini
									</button>
								{/if}
							{/if}
						</div>
					</div>
					{#if importJob.status === 'done'}
						<p class="mt-1 text-xs text-mist-400">
							{formatNumber(importJob.total_fetched)} pull baru ditambahkan · selesai {formatDateTime(importJob.finished_at)}
						</p>
					{/if}
					{#if importJob.error}
						<p class="mt-1 text-xs text-ember-400">{importJob.error}</p>
					{/if}
				</div>
			{/if}
		</section>

		<!-- Stats -->
		{#if statsLoading}
			<div class="card-pad"><Spinner label="Menghitung statistik..." /></div>
		{:else if statsError}
			<Alert kind="error" message={statsError} />
		{:else if stats}
			<WishStatsView {stats} />
		{/if}

		<!-- Pulls table -->
		{#if pulls && pulls.total > 0}
			<section class="card overflow-hidden">
				<div class="flex flex-wrap items-center justify-between gap-3 border-b border-white/8 px-5 py-4">
					<h3 class="text-base font-bold text-white">Riwayat Pull</h3>
					<div class="flex items-center gap-2">
						<label class="text-xs text-mist-400" for="rarity-filter">Filter bintang</label>
						<select
							id="rarity-filter"
							class="input w-32 py-1.5 text-xs"
							value={rarityFilter}
							onchange={(e) => changeRarity((e.target as HTMLSelectElement).value)}
						>
							<option value="">Semua</option>
							<option value="5">Bintang 5</option>
							<option value="4">Bintang 4</option>
							<option value="3">Bintang 3</option>
						</select>
					</div>
				</div>
				<div class="scrollbar-thin overflow-x-auto">
					<table class="table-base">
						<thead>
							<tr>
								<th>Nama</th>
								<th>Jenis</th>
								<th>Banner</th>
								<th>Rarity</th>
								<th>Waktu</th>
							</tr>
						</thead>
						<tbody>
							{#each pulls.items as pull (pull.wish_id)}
								<tr>
									<td class="font-semibold {pull.rarity === 5 ? 'text-gold-300' : pull.rarity === 4 ? 'text-violet-400' : 'text-mist-200'}">
										{pull.name}
									</td>
									<td class="text-xs text-mist-400">{pull.item_type || '-'}</td>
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
				<div class="flex items-center justify-between gap-2 px-5 py-3.5 text-xs text-mist-400">
					<span>Halaman {currentPage} dari {totalPages} · {formatNumber(pulls.total)} pull</span>
					<div class="flex gap-2">
						<button class="btn-secondary px-3 py-1.5 text-xs" disabled={offset === 0 || pullsLoading} onclick={() => page(-1)}>
							Sebelumnya
						</button>
						<button
							class="btn-secondary px-3 py-1.5 text-xs"
							disabled={offset + PAGE_SIZE >= pulls.total || pullsLoading}
							onclick={() => page(1)}
						>
							Berikutnya
						</button>
					</div>
				</div>
			</section>
		{/if}

		<!-- Share -->
		{#if stats && stats.total > 0}
			<section class="card-pad">
				<h3 class="text-base font-bold text-white">Bagikan Statistik</h3>
				<p class="mt-1 text-sm text-mist-400">
					Buat tautan publik read-only ke ringkasan {meta.wishLabel}. UID disembunyikan kecuali kamu
					centang opsinya.
				</p>
				<div class="mt-4 flex flex-wrap items-center gap-3">
					<label class="flex cursor-pointer items-center gap-2 text-sm text-mist-300">
						<input type="checkbox" class="size-4 accent-[var(--color-gold-400)]" bind:checked={includeUid} />
						Sertakan UID di tautan publik
					</label>
					<button class="btn-primary" disabled={shareBusy} onclick={createShare}>
						<Icon name="share" class="size-4" /> Buat tautan berbagi
					</button>
				</div>
				{#if shares.length > 0}
					<ul class="mt-4 space-y-2">
						{#each shares as link (link.id)}
							<li class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-2.5">
								<div class="min-w-0">
									<code class="block truncate text-xs text-mist-200">{shareUrl(link)}</code>
									<span class="text-[11px] text-mist-400">
										{formatDateTime(link.created_at)} · {link.include_uid ? 'UID disertakan' : 'UID disembunyikan'}
									</span>
								</div>
								<div class="flex gap-1.5">
									<button class="btn-secondary px-2.5 py-1.5 text-xs" onclick={() => copyText(shareUrl(link), link.token)}>
										{copied === link.token ? 'Tersalin!' : 'Salin'}
									</button>
									<a class="btn-secondary px-2.5 py-1.5 text-xs" href="/s/{link.token}" target="_blank" rel="noopener">
										Buka
									</a>
									<button class="btn-ghost px-2.5 py-1.5 text-xs" onclick={() => deleteShare(link.id)}>
										<Icon name="trash" class="size-3.5" />
									</button>
								</div>
							</li>
						{/each}
					</ul>
				{/if}
			</section>
		{/if}
	{/if}
</div>
