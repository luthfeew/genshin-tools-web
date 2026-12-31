<script lang="ts">
	import { onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { connectionsApi, errorMessage, toolsApi } from '#lib/api.ts';
	import { elementColor } from '#lib/games.ts';
	import type { BannerDetail, Connection, GachaItem, RecordCard } from '#lib/types.ts';

	type Tab = 'banners' | 'items' | 'redeem' | 'card';

	let connections = $state<Connection[]>([]);
	let tab = $state<Tab>('banners');

	let game = $state('genshin');
	let lang = $state('en-us');
	let connId = $state('');
	let banners = $state<BannerDetail[]>([]);
	let items = $state<GachaItem[]>([]);
	let loading = $state(false);
	let error = $state('');
	let notice = $state('');
	let loadedKey = $state('');

	let itemSearch = $state('');
	let itemRarity = $state('5');

	let redeemConn = $state('');
	let redeemGame = $state('genshin');
	let code = $state('');
	let redeemBusy = $state(false);

	let cardId = $state('');
	let card = $state<RecordCard | null>(null);
	let cardBusy = $state(false);

	const games = [
		{ key: 'genshin', label: 'Genshin Impact' },
		{ key: 'hsr', label: 'Honkai: Star Rail' },
		{ key: 'hi3', label: 'Honkai Impact 3rd' },
		{ key: 'zzz', label: 'Zenless Zone Zero' }
	];

	const langs = [
		{ key: 'en-us', label: 'English' },
		{ key: 'id-id', label: 'Bahasa Indonesia' },
		{ key: 'ja-jp', label: '日本語' },
		{ key: 'zh-cn', label: '简体中文' }
	];

	onMount(async () => {
		try {
			connections = await connectionsApi.list();
			if (connections.length > 0) {
				redeemConn = String(connections[0].id);
				redeemGame = gamesOfConnection(connections[0])[0] ?? 'genshin';
			}
		} catch (e) {
			error = errorMessage(e);
		}
		await loadTab();
	});

	function gamesOfConnection(conn: Connection): string[] {
		return ['genshin', 'hsr', 'hi3', 'zzz'].filter((g) => conn.accounts.some((a) => a.game === g));
	}

	async function loadTab(force = false) {
		error = '';
		notice = '';
		if (tab === 'banners' || tab === 'items') {
			const key = `${tab}:${game}:${lang}:${connId}`;
			if (!force && key === loadedKey) return;
			loading = true;
			try {
				const cid = connId ? Number(connId) : undefined;
				if (tab === 'banners') {
					banners = await toolsApi.banners(game, lang, cid);
				} else {
					items = await toolsApi.gachaItems(game, lang, cid);
				}
				loadedKey = key;
			} catch (e) {
				error = errorMessage(e);
			} finally {
				loading = false;
			}
		}
	}

	async function selectTab(next: Tab) {
		tab = next;
		await loadTab();
	}

	let filteredItems = $derived(
		items.filter((item) => {
			if (itemRarity && String(item.rarity) !== itemRarity) return false;
			if (itemSearch && !item.name.toLowerCase().includes(itemSearch.toLowerCase())) return false;
			return true;
		})
	);

	async function submitRedeem(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		notice = '';
		if (!redeemConn) {
			error = 'Pilih koneksi terlebih dahulu.';
			return;
		}
		redeemBusy = true;
		try {
			const res = await toolsApi.redeem(Number(redeemConn), code, redeemGame);
			notice = res.message;
			code = '';
		} catch (e) {
			error = errorMessage(e);
		} finally {
			redeemBusy = false;
		}
	}

	async function submitCard(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		card = null;
		cardBusy = true;
		try {
			card = await toolsApi.recordCard(Number(cardId), lang);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			cardBusy = false;
		}
	}

	function onRedeemConnChange(id: string) {
		redeemConn = id;
		const conn = connections.find((c) => String(c.id) === id);
		if (conn) {
			const gs = gamesOfConnection(conn);
			if (!gs.includes(redeemGame)) redeemGame = gs[0] ?? 'genshin';
		}
	}

	let redeemGames = $derived.by(() => {
		const conn = connections.find((c) => String(c.id) === redeemConn);
		return conn ? gamesOfConnection(conn) : [];
	});
</script>

<svelte:head><title>Tools — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<div>
		<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">Tools</h1>
		<p class="mt-1 text-sm text-mist-400">
			Banner aktif, daftar item gacha, redeem code, dan cek kartu profil HoYoLAB.
		</p>
	</div>

	<div class="scrollbar-thin flex gap-1.5 overflow-x-auto">
		{#each [{ key: 'banners', label: 'Banner Aktif' }, { key: 'items', label: 'Item Gacha' }, { key: 'redeem', label: 'Redeem Code' }, { key: 'card', label: 'Cek Kartu' }] as t (t.key)}
			<button
				class="shrink-0 cursor-pointer rounded-xl border px-4 py-2 text-sm font-semibold transition {tab === t.key
					? 'border-gold-400/60 bg-gold-400/10 text-white'
					: 'border-white/10 bg-white/[0.03] text-mist-300 hover:border-white/20 hover:text-white'}"
				onclick={() => selectTab(t.key as Tab)}
			>
				{t.label}
			</button>
		{/each}
	</div>

	{#if error}<Alert kind="error" message={error} />{/if}
	{#if notice}<Alert kind="success" message={notice} />{/if}

	{#if tab === 'banners' || tab === 'items'}
		<section class="card-pad">
			<div class="grid gap-4 sm:grid-cols-3">
				<div>
					<label class="label" for="tool-game">Game</label>
					<select id="tool-game" class="input" bind:value={game} onchange={() => loadTab()}>
						{#each games as g}<option value={g.key}>{g.label}</option>{/each}
					</select>
				</div>
				<div>
					<label class="label" for="tool-lang">Bahasa</label>
					<select id="tool-lang" class="input" bind:value={lang} onchange={() => loadTab()}>
						{#each langs as l}<option value={l.key}>{l.label}</option>{/each}
					</select>
				</div>
				<div>
					<label class="label" for="tool-conn">Pakai koneksi (opsional)</label>
					<select id="tool-conn" class="input" bind:value={connId} onchange={() => loadTab()}>
						<option value="">Tanpa koneksi</option>
						{#each connections as c}<option value={String(c.id)}>{c.label}</option>{/each}
					</select>
				</div>
			</div>
			<p class="mt-3 text-xs text-mist-400">
				Sebagian endpoint gacha mungkin membutuhkan koneksi dengan cookie/authkey yang valid.
			</p>
		</section>

		{#if loading}
			<div class="card-pad"><Spinner label="Memuat data dari HoYoLAB..." /></div>
		{:else if tab === 'banners'}
			{#if banners.length === 0}
				<div class="card-pad text-sm text-mist-400">Tidak ada data banner untuk ditampilkan.</div>
			{:else}
				<div class="grid gap-4 lg:grid-cols-2">
					{#each banners as banner (banner.id)}
						<article class="card-pad">
							<div class="flex items-start justify-between gap-2">
								<h3 class="text-base font-bold text-white">{banner.name}</h3>
								<GamePill game={game} size="sm" />
							</div>
							<p class="mt-1 text-xs text-mist-400">{banner.date_range}</p>
							{#if banner.featured_five_stars.length > 0}
								<div class="mt-4">
									<p class="text-[11px] font-semibold tracking-wider text-gold-300 uppercase">Bintang 5</p>
									<div class="mt-2 flex flex-wrap gap-2">
										{#each banner.featured_five_stars as item}
											<span
												class="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 py-1 pr-3 pl-1.5 text-xs font-semibold text-white"
											>
												{#if item.icon}
													<img src={item.icon} alt={item.name} class="size-6 rounded-full object-cover" />
												{:else}
													<span
														class="flex size-6 items-center justify-center rounded-full text-[10px] font-bold text-night-950"
														style="background: {elementColor(item.element)}"
													>
														{item.name.slice(0, 1)}
													</span>
												{/if}
												{item.name}
											</span>
										{/each}
									</div>
								</div>
							{/if}
							{#if banner.featured_four_stars.length > 0}
								<div class="mt-3">
									<p class="text-[11px] font-semibold tracking-wider text-violet-400 uppercase">Bintang 4</p>
									<p class="mt-1 text-sm text-mist-300">
										{banner.featured_four_stars.map((i) => i.name).join(', ')}
									</p>
								</div>
							{/if}
						</article>
					{/each}
				</div>
			{/if}
		{:else}
			<section class="card-pad space-y-4">
				<div class="flex flex-wrap items-end gap-3">
					<div class="min-w-48 flex-1">
						<label class="label" for="item-search">Cari item</label>
						<input id="item-search" class="input" placeholder="Nama item..." bind:value={itemSearch} />
					</div>
					<div>
						<label class="label" for="item-rarity">Rarity</label>
						<select id="item-rarity" class="input w-36" bind:value={itemRarity}>
							<option value="">Semua</option>
							<option value="5">Bintang 5</option>
							<option value="4">Bintang 4</option>
							<option value="3">Bintang 3</option>
						</select>
					</div>
					<span class="pb-2.5 text-xs text-mist-400">{filteredItems.length} item</span>
				</div>
				{#if filteredItems.length === 0}
					<p class="text-sm text-mist-400">Tidak ada item yang cocok.</p>
				{:else}
					<div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
						{#each filteredItems.slice(0, 240) as item (item.id)}
							<div class="flex items-center justify-between gap-3 rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-2.5">
								<div class="min-w-0">
									<p class="truncate text-sm font-semibold text-white">{item.name}</p>
									<p class="text-[11px] text-mist-400">{item.type}</p>
								</div>
								<span class="shrink-0 text-xs text-gold-400">{'★'.repeat(item.rarity)}</span>
							</div>
						{/each}
					</div>
					{#if filteredItems.length > 240}
						<p class="text-xs text-mist-400">Menampilkan 240 item pertama dari {filteredItems.length}. Persempit pencarian untuk melihat yang lain.</p>
					{/if}
				{/if}
			</section>
		{/if}
	{:else if tab === 'redeem'}
		<section class="card-pad">
			<h2 class="text-base font-bold text-white">Redeem Kode</h2>
			<p class="mt-1 text-sm text-mist-400">
				Kirim kode redeem ke akun game yang dipilih. Kode hanya bisa diklaim sekali per akun dan
				bergantung pada region serta level akun.
			</p>
			{#if connections.length === 0}
				<p class="mt-4 text-sm text-mist-400">
					Belum ada koneksi. <a class="text-gold-300 underline" href="/app/connections">Tambahkan koneksi</a> terlebih dahulu.
				</p>
			{:else}
				<form class="mt-5 grid gap-4 sm:grid-cols-[1fr_1fr_1.4fr_auto] sm:items-end" onsubmit={submitRedeem}>
					<div>
						<label class="label" for="redeem-conn">Koneksi</label>
						<select
							id="redeem-conn"
							class="input"
							value={redeemConn}
							onchange={(e) => onRedeemConnChange((e.target as HTMLSelectElement).value)}
						>
							{#each connections as c}<option value={String(c.id)}>{c.label}</option>{/each}
						</select>
					</div>
					<div>
						<label class="label" for="redeem-game">Game</label>
						<select id="redeem-game" class="input" bind:value={redeemGame}>
							{#each redeemGames as g}<option value={g}>{games.find((x) => x.key === g)?.label ?? g}</option>{/each}
						</select>
					</div>
					<div>
						<label class="label" for="redeem-code">Kode</label>
						<input
							id="redeem-code"
							class="input font-mono uppercase"
							required
							maxlength="32"
							placeholder="GENSHINGIFT"
							bind:value={code}
						/>
					</div>
					<button class="btn-primary" type="submit" disabled={redeemBusy || !code.trim()}>
						{redeemBusy ? 'Mengirim...' : 'Redeem'}
					</button>
				</form>
				<div class="mt-4">
					<Alert kind="info" message="Redeem membutuhkan cookie yang memuat account_id dan cookie_token (dari halaman penukaran kode HoYoverse). Jika tidak tersedia, HoYoLAB akan menolak permintaan." />
				</div>
			{/if}
		</section>
	{:else}
		<section class="card-pad">
			<h2 class="text-base font-bold text-white">Cek Kartu Profil HoYoLAB</h2>
			<p class="mt-1 text-sm text-mist-400">
				Masukkan <strong>HoYoLAB UID</strong> (bukan UID game) untuk melihat kartu profil publik.
			</p>
			<form class="mt-5 flex flex-wrap items-end gap-3" onsubmit={submitCard}>
				<div class="min-w-56 flex-1">
					<label class="label" for="card-id">HoYoLAB UID</label>
					<input
						id="card-id"
						class="input"
						required
						inputmode="numeric"
						placeholder="Contoh: 8366222"
						bind:value={cardId}
					/>
				</div>
				<button class="btn-primary" type="submit" disabled={cardBusy}>
					{cardBusy ? 'Mencari...' : 'Cek kartu'}
				</button>
			</form>

			{#if card}
				<div class="mt-5 rounded-2xl border border-white/8 bg-white/[0.03] p-5">
					<div class="flex flex-wrap items-center justify-between gap-3">
						<div>
							<p class="text-xl font-bold text-white">{card.nickname ?? 'Tanpa nama'}</p>
							<p class="mt-0.5 text-sm text-mist-400">
								{card.game_name ?? '-'} · Level {card.level ?? '-'} · UID {card.uid ?? '-'}
							</p>
						</div>
						<span class="badge border {card.public ? 'border-teal-400/30 bg-teal-400/10 text-teal-400' : 'border-white/10 bg-white/5 text-mist-300'}">
							{card.public ? 'Publik' : 'Tidak publik / terbatas'}
						</span>
					</div>
					{#if card.data.length > 0}
						<div class="mt-4 grid gap-2 sm:grid-cols-3">
							{#each card.data as row}
								<div class="rounded-xl bg-white/[0.04] px-3.5 py-2.5">
									<p class="text-[11px] text-mist-400">{row.name}</p>
									<p class="mt-0.5 text-sm font-semibold text-white">{row.value}</p>
								</div>
							{/each}
						</div>
					{/if}
					{#if card.url}
						<a class="btn-secondary mt-4 px-3 py-2 text-xs" href={card.url} target="_blank" rel="noopener">
							<Icon name="external" class="size-3.5" /> Buka di HoYoLAB
						</a>
					{/if}
				</div>
			{/if}
		</section>
	{/if}
</div>
