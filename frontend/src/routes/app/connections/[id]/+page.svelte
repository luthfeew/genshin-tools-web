<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import Alert from '#lib/components/Alert.svelte';
	import CharacterCard from '#lib/components/CharacterCard.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import ResinRing from '#lib/components/ResinRing.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import StatCard from '#lib/components/StatCard.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { automationApi, chronicleApi, connectionsApi, errorMessage } from '#lib/api.ts';
	import { formatDateTime, formatNumber, statusLabel, timeAgo } from '#lib/format.ts';
	import { GAME_KEYS, gameMeta } from '#lib/games.ts';
	import type {
		AutomationOverview,
		CharactersSection,
		Connection,
		DiaryView,
		EndgameView,
		NotesView,
		SummaryView
	} from '#lib/types.ts';

	type Section = 'summary' | 'characters' | 'notes' | 'endgame' | 'diary';

	const SECTIONS: { key: Section; label: string }[] = [
		{ key: 'summary', label: 'Ringkasan' },
		{ key: 'characters', label: 'Karakter' },
		{ key: 'notes', label: 'Catatan' },
		{ key: 'endgame', label: 'Endgame' },
		{ key: 'diary', label: 'Diary' }
	];

	let connId = $derived(Number(page.params.id));
	let conn = $state<Connection | null>(null);
	let automation = $state<AutomationOverview | null>(null);
	let loading = $state(true);
	let pageError = $state('');
	let notice = $state('');

	let game = $state('genshin');
	let section = $state<Section>('summary');
	let previous = $state(false);
	let month = $state('');

	let sectionLoading = $state(false);
	let sectionError = $state('');
	let result = $state<any>(null);

	let busy = $state('');
	let authkeyGame = $state('genshin');
	let authkeyInput = $state('');
	let authkeyUid = $state('');
	let authkeyBusy = $state(false);

	async function loadAll(id: number) {
		loading = true;
		pageError = '';
		try {
			const loaded = await connectionsApi.get(id);
			conn = loaded;
			const games = gamesOf(loaded);
			if (!games.includes(game)) game = games[0] ?? 'genshin';
			if (!sectionSupported(section, game)) section = 'summary';
			authkeyGame = gameMeta(game).hasWishes ? game : 'genshin';
			await Promise.all([loadAutomation(), loadSection()]);
		} catch (e) {
			pageError = errorMessage(e);
			conn = null;
		} finally {
			loading = false;
		}
	}

	$effect(() => {
		const id = connId;
		if (!id || Number.isNaN(id)) return;
		untrack(() => {
			loadAll(id);
		});
	});

	function gamesOf(c: Connection): string[] {
		return GAME_KEYS.filter((g) => c.accounts.some((a) => a.game === g));
	}

	function sectionSupported(s: Section, g: string): boolean {
		const meta = gameMeta(g);
		if (s === 'notes') return meta.hasNotes;
		if (s === 'endgame') return meta.hasEndgame;
		if (s === 'diary') return meta.hasDiary;
		return true;
	}

	function visibleSections(): { key: Section; label: string }[] {
		return SECTIONS.filter((s) => sectionSupported(s.key, game)).map((s) =>
			s.key === 'endgame' ? { key: s.key, label: gameMeta(game).endgameLabel || s.label } : s
		);
	}

	async function loadSection() {
		if (!conn) return;
		sectionLoading = true;
		sectionError = '';
		result = null;
		const id = conn.id;
		try {
			if (section === 'summary') {
				result = (await chronicleApi.summary(id, game)).data satisfies SummaryView;
			} else if (section === 'characters') {
				result = (await chronicleApi.characters(id, game)).data satisfies CharactersSection;
			} else if (section === 'notes') {
				result = (await chronicleApi.notes(id, game)).data satisfies NotesView;
			} else if (section === 'endgame') {
				result = (await chronicleApi.endgame(id, game, previous)).data satisfies EndgameView;
			} else if (section === 'diary') {
				result = (await chronicleApi.diary(id, game, month || undefined)).data satisfies DiaryView;
			}
		} catch (e) {
			sectionError = errorMessage(e);
		} finally {
			sectionLoading = false;
		}
	}

	async function selectGame(next: string) {
		if (game === next) return;
		game = next;
		if (!sectionSupported(section, game)) section = 'summary';
		month = '';
		previous = false;
		if (gameMeta(game).hasWishes && !authkeyInput) authkeyGame = game;
		await loadSection();
	}

	async function selectSection(next: Section) {
		section = next;
		if (next !== 'diary') month = '';
		if (next !== 'endgame') previous = false;
		await loadSection();
	}

	async function loadAutomation() {
		if (!conn) return;
		try {
			automation = await automationApi.get(conn.id);
		} catch {
			automation = null;
		}
	}

	async function refreshConnection() {
		if (!conn || busy) return;
		busy = 'refresh';
		pageError = '';
		notice = '';
		try {
			conn = await connectionsApi.refresh(conn.id);
			notice = 'Koneksi diperbarui dan akun game disinkronkan.';
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			busy = '';
		}
	}

	async function makePersistent() {
		if (!conn || busy) return;
		busy = 'mode';
		pageError = '';
		try {
			conn = await connectionsApi.update(conn.id, { storage_mode: 'persistent' });
			await loadAutomation();
			notice = 'Koneksi sekarang tersimpan terenkripsi (mode persisten).';
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			busy = '';
		}
	}

	async function saveAuthkey(event: SubmitEvent) {
		event.preventDefault();
		if (!conn) return;
		authkeyBusy = true;
		pageError = '';
		notice = '';
		try {
			conn = await connectionsApi.setAuthkey(conn.id, {
				authkey: authkeyInput,
				game: authkeyGame,
				uid: authkeyUid.trim() || undefined
			});
			authkeyInput = '';
			authkeyUid = '';
			notice = `Authkey ${gameMeta(authkeyGame).short} berhasil disimpan.`;
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			authkeyBusy = false;
		}
	}

	async function removeAuthkey(gameKey: string) {
		if (!conn) return;
		pageError = '';
		notice = '';
		try {
			conn = await connectionsApi.removeAuthkey(conn.id, gameKey);
			notice = `Authkey ${gameMeta(gameKey).short} dihapus.`;
		} catch (e) {
			pageError = errorMessage(e);
		}
	}

	async function toggleAutomation(gameKey: string, enabled: boolean) {
		if (!conn || busy) return;
		busy = `auto-${gameKey}`;
		pageError = '';
		try {
			await automationApi.toggle(conn.id, gameKey, enabled);
			await loadAutomation();
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			busy = '';
		}
	}

	async function claimNow(gameKey: string) {
		if (!conn || busy) return;
		busy = `claim-${gameKey}`;
		pageError = '';
		notice = '';
		try {
			const res = await automationApi.run(conn.id, gameKey);
			notice = res.message;
			await loadAutomation();
		} catch (e) {
			pageError = errorMessage(e);
			await loadAutomation();
		} finally {
			busy = '';
		}
	}

	function selectedUid(gameKey: string): string {
		if (!conn) return '';
		const accounts = conn.accounts.filter((a) => a.game === gameKey);
		return (accounts.find((a) => a.selected) ?? accounts[0])?.uid ?? '';
	}

	let monthOptions = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];
</script>

<svelte:head><title>Battle Chronicle — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<a href="/app/connections" class="text-sm text-gold-300 hover:text-gold-400">← Semua koneksi</a>

	{#if loading}
		<div class="card-pad"><Spinner label="Memuat koneksi..." /></div>
	{:else if !conn}
		<Alert kind="error" message={pageError || 'Koneksi tidak ditemukan.'} />
	{:else}
		<div class="flex flex-wrap items-start justify-between gap-3">
			<div class="min-w-0">
				<div class="flex flex-wrap items-center gap-2">
					<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">{conn.label}</h1>
					<StatusBadge status={conn.cookie_status} />
				</div>
				<p class="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-mist-400">
					<span>{conn.storage_mode === 'persistent' ? 'Tersimpan terenkripsi' : 'Mode sesi'}</span>
					{#if conn.hoyolab_uid}<span>HoYoLAB UID: {conn.hoyolab_uid}</span>{/if}
					<span>{conn.has_cookies ? 'Cookie tersedia' : 'Tanpa cookie'}</span>
				</p>
			</div>
			<div class="flex flex-wrap gap-2">
				{#if conn.has_cookies}
					<button class="btn-secondary px-3 py-2 text-xs" disabled={!!busy} onclick={refreshConnection}>
						<Icon name="refresh" class="size-3.5" />
						{busy === 'refresh' ? 'Memeriksa...' : 'Perbarui akun'}
					</button>
				{/if}
				{#if conn.storage_mode === 'session'}
					<button class="btn-secondary px-3 py-2 text-xs" disabled={!!busy} onclick={makePersistent}>
						Jadikan persisten
					</button>
				{/if}
			</div>
		</div>

		{#if pageError}<Alert kind="error" message={pageError} />{/if}
		{#if notice}<Alert kind="success" message={notice} />{/if}
		{#if conn.last_error}<Alert kind="warning" message={conn.last_error} />{/if}

		<!-- Game selector -->
		<div class="flex flex-wrap gap-2">
			{#each gamesOf(conn) as key}
				{@const meta = gameMeta(key)}
				<button
					class="flex items-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold transition {game === key
						? 'border-gold-400/60 bg-gold-400/10 text-white'
						: 'border-white/10 bg-white/[0.03] text-mist-300 hover:border-white/20 hover:text-white'}"
					onclick={() => selectGame(key)}
				>
					<span class="size-2 rounded-full" style="background: {meta.accent}"></span>
					{meta.name}
				</button>
			{/each}
		</div>

		<!-- Section tabs -->
		<div class="scrollbar-thin flex gap-1.5 overflow-x-auto border-b border-white/8 pb-px">
			{#each visibleSections() as tab (tab.key)}
				<button
					class="shrink-0 cursor-pointer border-b-2 px-3.5 py-2.5 text-sm font-semibold whitespace-nowrap transition {section ===
					tab.key
						? 'border-gold-400 text-gold-300'
						: 'border-transparent text-mist-400 hover:text-white'}"
					onclick={() => selectSection(tab.key)}
				>
					{tab.label}
				</button>
			{/each}
		</div>

		<!-- Section content -->
		<section class="card-pad min-h-48">
			{#if section === 'endgame' && (game === 'genshin' || game === 'hsr')}
				<div class="mb-4 flex items-center gap-2">
					<label class="flex cursor-pointer items-center gap-2 text-sm text-mist-300">
						<input
							type="checkbox"
							class="size-4 accent-[var(--color-gold-400)]"
							bind:checked={previous}
							onchange={loadSection}
						/>
						Lihat musim sebelumnya
					</label>
				</div>
			{:else if section === 'diary' && (game === 'genshin' || game === 'hsr')}
				<div class="mb-4 flex flex-wrap items-end gap-2">
					<div>
						<label class="label" for="diary-month">Bulan (1–12, kosong = bulan ini)</label>
						<input
							id="diary-month"
							class="input w-40"
							inputmode="numeric"
							placeholder="Bulan ini"
							bind:value={month}
						/>
					</div>
					<button class="btn-secondary" onclick={loadSection}>Muat</button>
				</div>
			{/if}

			{#if sectionLoading}
				<Spinner label="Mengambil data dari HoYoLAB..." />
			{:else if sectionError}
				<Alert kind="warning" message={sectionError} />
			{:else if result && section === 'summary'}
				{@const data = result as SummaryView}
				<div class="space-y-6">
					<div class="flex flex-wrap items-center gap-4">
						<div
							class="flex size-16 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-white/10 bg-white/5 text-xl font-bold text-gold-300"
						>
							{#if data.avatar}
								<img src={data.avatar} alt={data.nickname ?? 'Avatar'} class="size-full object-cover" />
							{:else}
								{(data.nickname ?? gameMeta(game).short).slice(0, 2).toUpperCase()}
							{/if}
						</div>
						<div class="min-w-0">
							<p class="text-xl font-bold text-white">{data.nickname ?? 'Traveler'}</p>
							<p class="mt-0.5 text-sm text-mist-400">
								{#if data.level}Level {data.level}{/if}
								{#if data.server} · {data.server}{/if}
								{#if data.character_count} · {formatNumber(data.character_count)} karakter/agent{/if}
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
								<button class="text-xs font-semibold text-gold-300 hover:text-gold-400" onclick={() => selectSection('characters')}>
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
			{:else if result && section === 'characters'}
				{@const payload = result as CharactersSection}
				{@const characters = payload.items}
				{#if characters.length === 0}
					<p class="text-sm text-mist-400">Tidak ada karakter atau agent yang bisa ditampilkan.</p>
				{:else}
					<p class="mb-3 text-sm text-mist-400">{characters.length} karakter / agent ditemukan.</p>
					<div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
						{#each characters as character (character.id)}
							<CharacterCard {character} />
						{/each}
					</div>
				{/if}
			{:else if result && section === 'notes'}
				{@const note = result as NotesView}
				<div class="space-y-6">
					<div class="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
						<ResinRing
							current={note.current}
							max={note.max}
							label={note.energy_label}
							recoverSeconds={note.recover_seconds}
							color={gameMeta(game).accent}
						/>
						<button class="btn-secondary self-start sm:self-auto" onclick={loadSection}>
							<Icon name="refresh" class="size-4" /> Segarkan
						</button>
					</div>
					<div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
						{#each note.extras as extra}
							<div class="rounded-xl bg-white/[0.04] px-4 py-3">
								<p class="text-[11px] text-mist-400">{extra.label}</p>
								<p class="mt-0.5 text-base font-semibold text-white">{extra.value}</p>
							</div>
						{/each}
					</div>
					<p class="text-xs text-mist-400">
						Catatan di-cache hingga 5 menit untuk menghemat permintaan ke HoYoLAB.
					</p>
				</div>
			{:else if result && section === 'endgame'}
				{@const data = result as EndgameView}
				{#if !data.has_data}
					<div class="py-6 text-center">
						<p class="text-base font-semibold text-white">Belum ada data {data.label}</p>
						<p class="mt-1 text-sm text-mist-400">
							Pastikan Battle Chronicle publik dan kamu sudah menyelesaikan tantangan musim ini.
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
											<p class="mt-0.5 text-xs text-gold-300">{'★'.repeat(floor.stars)}<span class="text-mist-400/40">{'★'.repeat(Math.max(0, floor.max_stars - floor.stars))}</span></p>
										</div>
									{/each}
								</div>
							</div>
						{/if}
					</div>
				{/if}
			{:else if result && section === 'diary'}
				{@const diary = result as DiaryView}
				<div class="space-y-6">
					<div class="flex flex-wrap items-end gap-3">
						<div class="rounded-2xl border border-gold-400/25 bg-gold-400/8 px-5 py-4">
							<p class="text-xs font-semibold tracking-wider text-gold-300 uppercase">{diary.primary.label}</p>
							<p class="mt-1 text-3xl font-bold text-white">{formatNumber(diary.primary.amount)}</p>
						</div>
						{#if diary.secondary}
							<div class="rounded-2xl border border-white/8 bg-white/[0.03] px-5 py-4">
								<p class="text-xs font-semibold tracking-wider text-mist-400 uppercase">{diary.secondary.label}</p>
								<p class="mt-1 text-3xl font-bold text-white">{formatNumber(diary.secondary.amount)}</p>
							</div>
						{/if}
						<p class="text-xs text-mist-400">
							{#if diary.nickname}{diary.nickname} · {/if}Periode {diary.month ?? '-'}
						</p>
					</div>

					{#if diary.categories.length > 0}
						<div class="space-y-3">
							<h4 class="text-xs font-semibold tracking-wider text-mist-400 uppercase">Sumber Pemasukan</h4>
							{#each diary.categories as category}
								<div>
									<div class="flex items-center justify-between text-sm">
										<span class="text-mist-200">{category.name}</span>
										<span class="text-mist-300">
											<span class="font-semibold text-white">{formatNumber(category.amount)}</span>
											<span class="ml-1 text-xs text-mist-400">({category.percentage}%)</span>
										</span>
									</div>
									<div class="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-white/8">
										<div
											class="h-full rounded-full bg-gold-400/80"
											style="width: {Math.min(100, category.percentage)}%"
										></div>
									</div>
								</div>
							{/each}
						</div>
					{:else}
						<p class="text-sm text-mist-400">Belum ada rincian kategori untuk periode ini.</p>
					{/if}
				</div>
			{:else}
				<p class="text-sm text-mist-400">Pilih tab untuk melihat data.</p>
			{/if}
		</section>

		<!-- Authkeys -->
		<section class="card-pad">
			<h2 class="text-base font-bold text-white">Authkey {gameMeta('genshin').wishLabel} per game</h2>
			<p class="mt-1 text-sm text-mist-400">
				Authkey dipakai untuk mengimpor riwayat gacha. Berlaku ±24 jam dan bisa dibuat otomatis dari
				cookie yang memiliki <code>cookie_token_v2</code> saat impor pertama.
			</p>

			{#if conn.authkeys.length > 0}
				<div class="mt-4 space-y-2">
					{#each conn.authkeys as key (key.game)}
						<div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-2.5">
							<div class="flex items-center gap-2.5">
								<GamePill game={key.game} size="sm" />
								<span class="text-sm text-mist-200">UID {key.uid}</span>
								<span class="text-xs text-mist-400">berlaku s/d {formatDateTime(key.expires_at)}</span>
							</div>
							<button class="btn-ghost px-2.5 py-1.5 text-xs" onclick={() => removeAuthkey(key.game)}>
								<Icon name="trash" class="size-3.5" /> Hapus
							</button>
						</div>
					{/each}
				</div>
			{:else}
				<p class="mt-3 text-sm text-mist-400">Belum ada authkey tersimpan.</p>
			{/if}

			<form class="mt-5 grid gap-3 sm:grid-cols-[160px_180px_1fr_auto] sm:items-end" onsubmit={saveAuthkey}>
				<div>
					<label class="label" for="ak-game">Game</label>
					<select
						id="ak-game"
						class="input"
						bind:value={authkeyGame}
						onchange={() => {
							authkeyUid = selectedUid(authkeyGame);
						}}
					>
						{#each GAME_KEYS.filter((g) => gameMeta(g).hasWishes) as key}
							<option value={key}>{gameMeta(key).short}</option>
						{/each}
					</select>
				</div>
				<div>
					<label class="label" for="ak-uid">UID (opsional)</label>
					<input id="ak-uid" class="input" placeholder={selectedUid(authkeyGame) || 'UID game'} bind:value={authkeyUid} />
				</div>
				<div>
					<label class="label" for="ak-key">Authkey</label>
					<input id="ak-key" class="input font-mono text-xs" required placeholder="Tempel authkey atau URL" bind:value={authkeyInput} />
				</div>
				<button class="btn-primary" type="submit" disabled={authkeyBusy}>
					{authkeyBusy ? 'Memeriksa...' : 'Simpan'}
				</button>
			</form>
		</section>

		<!-- Automation -->
		{#if automation}
			<section class="card-pad">
				<div class="flex flex-wrap items-start justify-between gap-3">
					<div>
						<h2 class="text-base font-bold text-white">Klaim Harian Otomatis</h2>
						<p class="mt-1 text-sm text-mist-400">
							Klaim hadiah check-in harian HoYoLAB tiap hari untuk game yang diaktifkan. Berjalan
							selama server aktif; kamu bisa mematikannya kapan pun.
						</p>
					</div>
					{#if !automation.can_automate}
						<Alert
							kind="warning"
							message={automation.storage_mode === 'session'
								? 'Butuh mode penyimpanan persisten.'
								: 'Koneksi ini tidak memiliki cookie HoYoLAB.'}
						/>
					{/if}
				</div>

				<div class="mt-4 grid gap-2.5 sm:grid-cols-2">
					{#each automation.games as setting (setting.game)}
						{@const meta = gameMeta(setting.game)}
						<div class="rounded-xl border border-white/8 bg-white/[0.03] p-3.5">
							<div class="flex items-center justify-between gap-2">
								<GamePill game={setting.game} />
								<span class="text-xs text-mist-400">
									{#if setting.last_run_at}
										{statusLabel(setting.last_status)} · {timeAgo(setting.last_run_at)}
									{:else}
										Belum pernah
									{/if}
								</span>
							</div>
							{#if setting.last_message}
								<p class="mt-2 truncate text-xs text-mist-400" title={setting.last_message}>{setting.last_message}</p>
							{/if}
							<div class="mt-3 flex flex-wrap items-center gap-2">
								<button
									class="btn-secondary px-3 py-1.5 text-xs"
									disabled={!!busy || !conn.has_cookies}
									onclick={() => claimNow(setting.game)}
								>
									{busy === `claim-${setting.game}` ? 'Mengklaim...' : 'Klaim sekarang'}
								</button>
								<button
									class="btn px-3 py-1.5 text-xs {setting.enabled
										? 'border border-teal-400/30 bg-teal-400/10 text-teal-400'
										: 'border border-white/10 bg-white/5 text-mist-200 hover:bg-white/10'}"
									disabled={!!busy || (!setting.enabled && !automation.can_automate)}
									onclick={() => toggleAutomation(setting.game, !setting.enabled)}
								>
									{setting.enabled ? 'Otomatis: AKTIF' : 'Aktifkan otomatis'}
								</button>
							</div>
						</div>
					{/each}
				</div>

				{#if automation.logs.length > 0}
					<div class="mt-5">
						<h3 class="mb-2 text-xs font-semibold tracking-wider text-mist-400 uppercase">Riwayat klaim terakhir</h3>
						<div class="scrollbar-thin max-h-72 overflow-auto rounded-xl border border-white/8">
							<table class="table-base">
								<thead>
									<tr><th>Waktu</th><th>Game</th><th>Status</th><th>Keterangan</th></tr>
								</thead>
								<tbody>
									{#each automation.logs.slice(0, 15) as log (log.id)}
										<tr>
											<td class="whitespace-nowrap text-xs text-mist-400">{formatDateTime(log.claimed_at)}</td>
											<td><GamePill game={log.game} size="sm" /></td>
											<td><StatusBadge status={log.status} /></td>
											<td class="text-xs text-mist-300">{log.message}</td>
										</tr>
									{/each}
								</tbody>
							</table>
						</div>
					</div>
				{/if}
			</section>
		{/if}
	{/if}
</div>
