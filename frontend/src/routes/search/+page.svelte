<script lang="ts">
	import { onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import CharacterCard from '#lib/components/CharacterCard.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import StatCard from '#lib/components/StatCard.svelte';
	import { errorMessage, publicSearchApi } from '#lib/api.ts';
	import { formatDateTime } from '#lib/format.ts';
	import { GAME_KEYS, gameMeta } from '#lib/games.ts';
	import type {
		CharactersSection,
		EndgameView,
		GameInfo,
		PublicSearchStatus,
		SummaryView
	} from '#lib/types.ts';

	type Section = 'summary' | 'characters' | 'endgame';

	const FALLBACK_GAME_NAMES: Record<string, string> = {
		genshin: 'Genshin Impact',
		hsr: 'Honkai: Star Rail',
		hi3: 'Honkai Impact 3rd',
		zzz: 'Zenless Zone Zero'
	};

	let status = $state<PublicSearchStatus | null>(null);
	let statusLoading = $state(true);
	let statusError = $state('');

	let uid = $state('');
	let game = $state('genshin');
	let section = $state<Section>('summary');
	let previous = $state(false);
	let lang = $state('id-id');

	let searching = $state(false);
	let searchError = $state('');
	let resultGame = $state('');
	let resultUid = $state('');
	let searchedSection = $state('');
	let result = $state<unknown>(null);
	let searchedAt = $state('');

	let games = $derived<GameInfo[]>(
		status?.games?.length
			? status.games
			: GAME_KEYS.map((key) => ({
					key,
					name: FALLBACK_GAME_NAMES[key],
					short_name: gameMeta(key).short,
					accent: gameMeta(key).accent,
					supports_wishes: gameMeta(key).hasWishes,
					wish_label: gameMeta(key).wishLabel,
					supports_diary: gameMeta(key).hasDiary,
					supports_notes: gameMeta(key).hasNotes,
					supports_endgame: gameMeta(key).hasEndgame,
					endgame_label: gameMeta(key).endgameLabel || null
				}))
	);

	let currentMeta = $derived(gameMeta(resultGame || game));
	let tabs = $derived.by(() => {
		const list: { key: Section; label: string; disabled?: boolean }[] = [
			{ key: 'summary', label: 'Ringkasan' },
			{ key: 'characters', label: 'Karakter' }
		];
		if (game === 'genshin' || game === 'hsr') list.push({ key: 'endgame', label: gameMeta(game).endgameLabel });
		return list;
	});

	function allowedSectionsFor(gameKey: string): Section[] {
		return gameKey === 'genshin' || gameKey === 'hsr'
			? ['summary', 'characters', 'endgame']
			: ['summary', 'characters'];
	}

	let canSearch = $derived(
		!statusLoading && !!status?.enabled && uid.trim().length >= 5 && /^\d+$/.test(uid.trim()) && !searching
	);

	onMount(async () => {
		try {
			status = await publicSearchApi.status();
		} catch (e) {
			statusError = errorMessage(e);
		} finally {
			statusLoading = false;
		}
	});

	async function runSearch(nextGame = game, nextSection = section, nextPrevious = previous) {
		if (!status?.enabled) return;
		const cleanUid = uid.trim();
		if (!/^\d{5,20}$/.test(cleanUid)) {
			searchError = 'UID harus berupa angka (5–20 digit).';
			return;
		}
		searching = true;
		searchError = '';
		result = null;
		resultGame = nextGame;
		resultUid = cleanUid;
		searchedSection = nextSection;
		try {
			const res = await publicSearchApi.lookup(
				nextGame,
				cleanUid,
				nextSection,
				lang,
				nextPrevious
			);
			result = res.data;
			searchedAt = new Date().toISOString();
		} catch (e) {
			searchError = errorMessage(e);
		} finally {
			searching = false;
		}
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		await runSearch(game, section, previous);
	}

	async function chooseGame(next: string) {
		if (game === next) return;
		game = next;
		if (!allowedSectionsFor(next).includes(section)) section = 'summary';
		// If we already have a result, immediately look up the same UID for the new game.
		if (result || searchError) {
			await runSearch(next, section, false);
		}
	}

	async function chooseSection(next: Section) {
		if (section === next && result) return;
		section = next;
		if (resultUid) await runSearch(game, next, next === 'endgame' ? previous : false);
	}
</script>

<svelte:head><title>Cari Pemain by UID — Genshin Tools</title></svelte:head>

<div class="min-h-screen">
	<header class="border-b border-white/8 bg-night-900/60">
		<div class="mx-auto flex max-w-5xl items-center justify-between px-5 py-4">
			<a href="/" class="flex items-center gap-2.5">
				<span class="flex size-9 items-center justify-center rounded-xl bg-gold-400 text-base font-black text-night-950">G</span>
				<span class="font-display text-lg font-bold text-white">Genshin Tools</span>
			</a>
			<nav class="flex items-center gap-2">
				<a class="btn-ghost px-3 py-2 text-sm" href="/">Beranda</a>
				<a class="btn-secondary px-3 py-2 text-sm" href="/login">Masuk</a>
			</nav>
		</div>
	</header>

	<main class="mx-auto max-w-5xl px-5 py-8">
		<div class="mb-6">
			<p class="badge border border-gold-400/25 bg-gold-400/10 text-gold-300">
				<span class="size-1.5 rounded-full bg-gold-400"></span>
				Pencarian publik · tanpa login
			</p>
			<h1 class="font-display mt-3 text-3xl font-bold text-white sm:text-4xl">Cari Pemain by UID</h1>
			<p class="mt-2 max-w-2xl text-sm text-mist-400">
				Lihat ringkasan Battle Chronicle, karakter, Spiral Abyss / Memory of Chaos, dan catatan
				real-time dari akun yang profilnya publik. Data diambil dari HoYoLAB milik pemilik situs.
			</p>
		</div>

		{#if statusLoading}
			<div class="card-pad"><Spinner label="Memeriksa status pencarian..." /></div>
		{:else if statusError}
			<Alert kind="error" message={statusError} />
		{:else if !status?.enabled}
			<div class="card-pad">
				<h2 class="text-base font-bold text-white">Pencarian publik belum aktif</h2>
				<p class="mt-1 text-sm text-mist-400">
					Pemilik situs belum mengatur cookie layanan untuk pencarian UID publik. Sementara itu kamu
					bisa login dan menghubungkan akunmu sendiri lewat
					<a class="text-gold-300 underline" href="/login">dashboard</a>.
				</p>
			</div>
		{:else}
			<form class="card-pad space-y-4" onsubmit={submit}>
				<div class="grid gap-4 sm:grid-cols-[180px_1fr_150px_auto] sm:items-end">
					<div>
						<label class="label" for="search-game">Game</label>
						<select
							id="search-game"
							class="input"
							value={game}
							onchange={(e) => chooseGame((e.target as HTMLSelectElement).value)}
						>
							{#each games as g}
								<option value={g.key}>{g.name}</option>
							{/each}
						</select>
					</div>
					<div>
						<label class="label" for="search-uid">UID game</label>
						<input
							id="search-uid"
							class="input"
							inputmode="numeric"
							autocomplete="off"
							placeholder="Contoh: 800000001"
							bind:value={uid}
						/>
					</div>
					<div>
						<label class="label" for="search-lang">Bahasa</label>
						<select id="search-lang" class="input" bind:value={lang}>
							<option value="id-id">Bahasa Indonesia</option>
							<option value="en-us">English</option>
							<option value="ja-jp">日本語</option>
						</select>
					</div>
					<button class="btn-primary" type="submit" disabled={!canSearch}>
						{#if searching}<Spinner label="" />{/if}
						Cari
					</button>
				</div>
				<p class="text-xs text-mist-400">
					Hanya akun dengan pengaturan Battle Chronicle publik ("Show Battle Chronicle") yang bisa
					ditampilkan.
				</p>
			</form>

			{#if searchError}
				<div class="mt-4"><Alert kind="error" message={searchError} /></div>
			{/if}

			{#if resultUid}
				<div class="mt-6 flex flex-wrap gap-1.5 border-b border-white/8 pb-px">
					{#each tabs as tab (tab.key)}
						<button
							class="shrink-0 cursor-pointer border-b-2 px-3.5 py-2.5 text-sm font-semibold whitespace-nowrap transition {section === tab.key
								? 'border-gold-400 text-gold-300'
								: 'border-transparent text-mist-400 hover:text-white'}"
							onclick={() => chooseSection(tab.key)}
						>
							{tab.label}
						</button>
					{/each}
				</div>

				<section class="card-pad mt-5 min-h-48">
					{#if searching}
						<Spinner label="Mengambil data dari HoYoLAB..." />
					{:else if section === 'endgame' && (game === 'genshin' || game === 'hsr')}
						<div class="mb-4">
							<label class="flex cursor-pointer items-center gap-2 text-sm text-mist-300">
								<input
									type="checkbox"
									class="size-4 accent-[var(--color-gold-400)]"
									bind:checked={previous}
									onchange={() => runSearch(game, 'endgame', previous)}
								/>
								Lihat musim sebelumnya
							</label>
						</div>
					{/if}

					{#if result && searchedSection === 'summary'}
						{@const data = result as SummaryView}
						<div class="space-y-6">
							<div class="flex flex-wrap items-center gap-4">
								<div class="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-white/10 bg-white/5 text-xl font-bold text-gold-300">
									{#if data.avatar}
										<img src={data.avatar} alt={data.nickname ?? 'Avatar'} class="size-full object-cover" />
									{:else}
										{(data.nickname ?? currentMeta.short).slice(0, 2).toUpperCase()}
									{/if}
								</div>
								<div class="min-w-0">
									<div class="flex flex-wrap items-center gap-2">
										<p class="text-xl font-bold text-white">{data.nickname ?? 'Traveler'}</p>
										<GamePill game={resultGame} size="sm" />
									</div>
									<p class="mt-0.5 text-sm text-mist-400">
										UID {resultUid}
										{#if data.level} · Level {data.level}{/if}
										{#if data.server} · {data.server}{/if}
					</p>
								</div>
							</div>
							{#if data.stats.length > 0}
								<div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
									{#each data.stats as stat}
										<StatCard label={stat.label} value={stat.value} />
									{/each}
								</div>
							{/if}
							{#if data.characters.length > 0}
								<div>
									<div class="mb-3 flex items-center justify-between">
										<h3 class="text-sm font-bold tracking-wide text-mist-200 uppercase">Karakter / Agent</h3>
										<button class="text-xs font-semibold text-gold-300 hover:text-gold-400" onclick={() => chooseSection('characters')}>
											Lihat semua ({data.characters.length}) →
										</button>
									</div>
									<div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
										{#each data.characters.slice(0, 9) as character (character.id)}
											<CharacterCard {character} />
										{/each}
									</div>
								</div>
							{/if}
						</div>
					{:else if result && searchedSection === 'characters'}
						{@const characters = result as CharactersSection}
						{#if characters.items.length === 0}
							<p class="text-sm text-mist-400">Tidak ada karakter atau agent yang bisa ditampilkan.</p>
						{:else}
							<p class="mb-3 text-sm text-mist-400">{characters.count} karakter / agent ditemukan.</p>
							<div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
								{#each characters.items as character (character.id)}
									<CharacterCard {character} />
								{/each}
							</div>
						{/if}
					{:else if result && searchedSection === 'endgame'}
						{@const data = result as EndgameView}
						{#if !data.has_data}
							<div class="py-6 text-center">
								<p class="text-base font-semibold text-white">Belum ada data {data.label}</p>
								<p class="mt-1 text-sm text-mist-400">
									Pemain belum menyelesaikan tantangan musim ini atau Battle Chronicle tidak publik.
								</p>
							</div>
						{:else}
							<div class="space-y-5">
								<div>
									<h3 class="text-lg font-bold text-white">{data.title ?? data.label}</h3>
									<p class="mt-0.5 text-xs text-mist-400">
										{#if data.season}Musim {data.season}{/if}
										{#if data.start_time} · {formatDateTime(data.start_time)}{/if}
										{#if data.end_time} → {formatDateTime(data.end_time)}{/if}
									</p>
								</div>
								<div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
									{#if data.total_stars !== null}
										<StatCard label="Total Bintang" value={data.total_stars} />
									{/if}
									{#if data.max_floor}
										<StatCard label="Lantai Tertinggi" value={data.max_floor} />
									{/if}
									{#if data.total_battles !== null}
										<StatCard label="Total Pertarungan" value={data.total_battles} />
									{/if}
									{#if data.total_wins !== null}
										<StatCard label="Kemenangan" value={data.total_wins} />
									{/if}
									{#each data.highlights as item}
										<StatCard label={item.label} value={item.value} />
									{/each}
								</div>
								{#if data.floors.length > 0}
									<div>
										<h4 class="mb-2 text-xs font-semibold tracking-wider text-mist-400 uppercase">Rincian Lantai</h4>
										<div class="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
											{#each data.floors as floor}
												<div class="rounded-xl border border-white/8 bg-white/[0.03] px-3 py-2.5 text-center">
													<p class="text-sm font-bold text-white">Lantai {floor.floor}</p>
													<p class="mt-0.5 text-xs text-gold-300">
														{'★'.repeat(floor.stars)}<span class="text-mist-400/40">{'★'.repeat(Math.max(0, floor.max_stars - floor.stars))}</span>
													</p>
												</div>
											{/each}
										</div>
									</div>
								{/if}
							</div>
						{/if}
					{/if}
				</section>

				{#if searchedAt && result}
					<p class="mt-3 text-xs text-mist-400">
						Data di-cache 5–30 menit untuk menghemat permintaan HoYoLAB. Diperbarui {formatDateTime(searchedAt)}.
					</p>
				{/if}
			{/if}
		{/if}

		<footer class="mt-10 border-t border-white/8 pt-6 text-xs text-mist-400">
			<p>
				Fan-made project, tidak berafiliasi dengan HoYoverse. Data berasal dari Battle Chronicle
				publik HoYoLAB. Pencarian memakai kredensial layanan milik pemilik situs dan hanya untuk
				data publik.
			</p>
		</footer>
	</main>
</div>
