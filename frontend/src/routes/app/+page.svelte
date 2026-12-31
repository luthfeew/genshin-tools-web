<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import Alert from '#lib/components/Alert.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import ResinRing from '#lib/components/ResinRing.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { chronicleApi, connectionsApi, errorMessage } from '#lib/api.ts';
	import { timeAgo } from '#lib/format.ts';
	import { GAME_KEYS, gameMeta } from '#lib/games.ts';
	import type { Connection, NotesView } from '#lib/types.ts';

	type NotesState = { loading: boolean; error: string; data: NotesView | null };

	let connections = $state<Connection[]>([]);
	let loading = $state(true);
	let error = $state('');
	let notes = $state<Record<string, NotesState>>({});
	let notesGame = $state('genshin');

	async function load() {
		loading = true;
		error = '';
		try {
			connections = await connectionsApi.list();
			// Default notes game: first game that has an account
			const firstGame = GAME_KEYS.find((g) => connections.some((c) => c.accounts.some((a) => a.game === g)));
			if (firstGame) notesGame = firstGame;
			await loadNotes();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			loading = false;
		}
	}

	async function loadNotes() {
		const conn = connections.find((c) => c.accounts.some((a) => a.game === notesGame));
		const key = notesGame;
		if (!conn) {
			notes[key] = { loading: false, error: '', data: null };
			return;
		}
		notes[key] = { loading: true, error: '', data: notes[key]?.data ?? null };
		try {
			const res = await chronicleApi.notes(conn.id, notesGame);
			notes[key] = { loading: false, error: '', data: res.data };
		} catch (e) {
			notes[key] = { loading: false, error: errorMessage(e), data: null };
		}
	}

	async function changeNotesGame(game: string) {
		notesGame = game;
		if (!notes[game] || (!notes[game].data && !notes[game].loading)) {
			await loadNotes();
		}
	}

	onMount(load);

	let activeNotes = $derived(notes[notesGame]);
	let availableGames = $derived(
		GAME_KEYS.filter((g) => connections.some((c) => c.accounts.some((a) => a.game === g)))
	);
	let selectedConnections = $derived(connections.filter((c) => c.accounts.some((a) => a.game === notesGame)));
</script>

<svelte:head><title>Dashboard — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<div class="flex flex-wrap items-end justify-between gap-3">
		<div>
			<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">Dashboard</h1>
			<p class="mt-1 text-sm text-mist-400">Pantau resource dan akses cepat ke fitur utama.</p>
		</div>
		<a class="btn-primary" href="/app/connections"><Icon name="plus" /> Tambah koneksi</a>
	</div>

	{#if error}<Alert kind="error" message={error} />{/if}

	{#if loading}
		<div class="card-pad"><Spinner label="Memuat dashboard..." /></div>
	{:else if connections.length === 0}
		<div class="card-pad py-12 text-center">
			<div
				class="mx-auto flex size-14 items-center justify-center rounded-2xl border border-gold-400/25 bg-gold-400/10 text-gold-300"
			>
				<Icon name="link" class="size-6" />
			</div>
			<h2 class="mt-4 text-lg font-bold text-white">Belum ada koneksi HoYoLAB</h2>
			<p class="mx-auto mt-1 max-w-md text-sm text-mist-400">
				Hubungkan akun untuk mulai melihat Battle Chronicle, catatan resin, wish history, dan
				fitur lainnya. Kamu bisa mulai hanya dengan authkey untuk analisis wish.
			</p>
			<a class="btn-primary mt-5" href="/app/connections"><Icon name="plus" /> Hubungkan akun</a>
		</div>
	{:else}
		<div class="grid gap-5 lg:grid-cols-5">
			<section class="card-pad lg:col-span-3">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<h2 class="text-base font-bold text-white">Real-time Notes</h2>
					{#if availableGames.length > 0}
						<div class="flex flex-wrap gap-1.5">
							{#each availableGames as game}
								<button
									class="badge cursor-pointer border transition {notesGame === game
										? 'border-gold-400/50 bg-gold-400/15 text-gold-300'
										: 'border-white/10 bg-white/5 text-mist-300 hover:text-white'}"
									onclick={() => changeNotesGame(game)}
								>
									{gameMeta(game).short}
								</button>
							{/each}
						</div>
					{/if}
				</div>

				<div class="mt-5">
					{#if availableGames.length === 0}
						<p class="text-sm text-mist-400">Belum ada akun game yang terhubung.</p>
					{:else if !activeNotes || activeNotes.loading}
						<Spinner label="Mengambil catatan..." />
					{:else if activeNotes.error}
						<Alert kind="warning" message={activeNotes.error} />
					{:else if activeNotes.data}
						{@const note = activeNotes.data}
						{@const conn = selectedConnections[0]}
						<div class="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
							<ResinRing
								current={note.current}
								max={note.max}
								label={note.energy_label}
								recoverSeconds={note.recover_seconds}
								color={gameMeta(notesGame).accent}
							/>
							<div class="grid flex-1 grid-cols-2 gap-2">
								{#each note.extras as extra}
									<div class="rounded-lg bg-white/[0.04] px-3 py-2">
										<p class="text-[11px] text-mist-400">{extra.label}</p>
										<p class="text-sm font-semibold text-white">{extra.value}</p>
									</div>
								{/each}
							</div>
						</div>
						{#if conn}
							<p class="mt-4 text-xs text-mist-400">
								Akun: <span class="text-mist-200">{conn.label}</span> · diperbarui {timeAgo(new Date().toISOString())}
							</p>
						{/if}
					{/if}
				</div>
			</section>

			<section class="card-pad lg:col-span-2">
				<h2 class="text-base font-bold text-white">Koneksi</h2>
				<div class="mt-4 space-y-2.5">
					{#each connections as conn}
						<a
							href="/app/connections/{conn.id}"
							class="flex items-center justify-between gap-2 rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-3 transition hover:border-gold-400/30 hover:bg-white/[0.06]"
						>
							<div class="min-w-0">
								<p class="truncate text-sm font-semibold text-white">{conn.label}</p>
								<div class="mt-1 flex flex-wrap gap-1">
									{#each [...new Set(conn.accounts.map((a) => a.game))] as game}
										<GamePill {game} size="sm" />
									{/each}
								</div>
							</div>
							<StatusBadge status={conn.cookie_status} />
						</a>
					{/each}
				</div>
				<a class="btn-secondary mt-4 w-full" href="/app/connections">Kelola koneksi</a>
			</section>
		</div>

		<section class="grid gap-4 sm:grid-cols-3">
			<a href="/app/wishes" class="card-pad group transition hover:border-gold-400/30">
				<div class="flex items-center gap-3">
					<span class="flex size-10 items-center justify-center rounded-xl bg-gold-400/10 text-gold-300">
						<Icon name="sparkles" class="size-5" />
					</span>
					<div>
						<h3 class="font-bold text-white group-hover:text-gold-300">Analisis Wish</h3>
						<p class="text-xs text-mist-400">Pity counter & statistik gacha</p>
					</div>
				</div>
			</a>
			<a href="/app/connections" class="card-pad group transition hover:border-gold-400/30">
				<div class="flex items-center gap-3">
					<span class="flex size-10 items-center justify-center rounded-xl bg-teal-400/10 text-teal-400">
						<Icon name="shield" class="size-5" />
					</span>
					<div>
						<h3 class="font-bold text-white group-hover:text-gold-300">Battle Chronicle</h3>
						<p class="text-xs text-mist-400">Karakter, Abyss, Diary, klaim harian</p>
					</div>
				</div>
			</a>
			<a href="/app/tools" class="card-pad group transition hover:border-gold-400/30">
				<div class="flex items-center gap-3">
					<span class="flex size-10 items-center justify-center rounded-xl bg-violet-400/10 text-violet-400">
						<Icon name="wrench" class="size-5" />
					</span>
					<div>
						<h3 class="font-bold text-white group-hover:text-gold-300">Tools</h3>
						<p class="text-xs text-mist-400">Banner, gacha item, redeem code</p>
					</div>
				</div>
			</a>
		</section>

		<p class="text-xs text-mist-400">
			Klik salah satu koneksi atau buka halaman <a class="text-gold-300 hover:text-gold-400" href="/app/connections">Koneksi</a>
			untuk melihat Battle Chronicle lengkap tiap game.
		</p>
	{/if}
</div>
