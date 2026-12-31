<script lang="ts">
	import { onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import StatusBadge from '#lib/components/StatusBadge.svelte';
	import { connectionsApi, errorMessage } from '#lib/api.ts';
	import { formatDateTime, timeAgo } from '#lib/format.ts';
	import { GAME_KEYS, gameMeta } from '#lib/games.ts';
	import type { Connection, GameAccount } from '#lib/types.ts';

	let connections = $state<Connection[]>([]);
	let loading = $state(true);
	let pageError = $state('');
	let showForm = $state(false);
	let tab = $state<'cookie' | 'authkey'>('cookie');
	let cookie = $state('');
	let authkey = $state('');
	let uid = $state('');
	let game = $state('genshin');
	let storageMode = $state<'session' | 'persistent'>('session');
	let label = $state('');
	let submitting = $state(false);
	let formError = $state('');
	let formSuccess = $state('');
	let busy = $state<Record<number, string>>({});

	async function load() {
		loading = true;
		pageError = '';
		try {
			connections = await connectionsApi.list();
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			loading = false;
		}
	}

	onMount(load);

	function replace(updated: Connection) {
		connections = connections.map((c) => (c.id === updated.id ? updated : c));
	}

	function resetForm() {
		cookie = '';
		authkey = '';
		uid = '';
		label = '';
		storageMode = 'session';
		game = 'genshin';
	}

	async function submit(event: SubmitEvent) {
		event.preventDefault();
		formError = '';
		formSuccess = '';
		submitting = true;
		try {
			const created =
				tab === 'cookie'
					? await connectionsApi.create({
							cookie,
							storage_mode: storageMode,
							label: label || undefined
						})
					: await connectionsApi.create({
							authkey,
							uid,
							game,
							storage_mode: storageMode,
							label: label || undefined
						});
			connections = [created, ...connections];
			formSuccess = `Koneksi "${created.label}" berhasil ditambahkan.`;
			resetForm();
			showForm = false;
		} catch (e) {
			formError = errorMessage(e);
		} finally {
			submitting = false;
		}
	}

	async function refresh(conn: Connection) {
		busy[conn.id] = 'refresh';
		pageError = '';
		try {
			replace(await connectionsApi.refresh(conn.id));
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			delete busy[conn.id];
		}
	}

	async function setMode(conn: Connection, mode: 'session' | 'persistent') {
		busy[conn.id] = 'mode';
		pageError = '';
		try {
			replace(await connectionsApi.update(conn.id, { storage_mode: mode }));
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			delete busy[conn.id];
		}
	}

	async function remove(conn: Connection) {
		if (
			!window.confirm(
				`Hapus koneksi "${conn.label}"? Semua cookie, authkey, data wish, dan tautan berbagi milik koneksi ini akan dihapus.`
			)
		)
			return;
		busy[conn.id] = 'delete';
		pageError = '';
		try {
			await connectionsApi.remove(conn.id);
			connections = connections.filter((c) => c.id !== conn.id);
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			delete busy[conn.id];
		}
	}

	async function chooseAccount(conn: Connection, account: GameAccount) {
		busy[conn.id] = `account-${account.id}`;
		pageError = '';
		try {
			replace(await connectionsApi.selectAccount(conn.id, account.id));
		} catch (e) {
			pageError = errorMessage(e);
		} finally {
			delete busy[conn.id];
		}
	}

	function accountsByGame(conn: Connection, gameKey: string): GameAccount[] {
		return conn.accounts.filter((a) => a.game === gameKey);
	}

	function gamesOf(conn: Connection): string[] {
		return GAME_KEYS.filter((g) => conn.accounts.some((a) => a.game === g));
	}
</script>

<svelte:head><title>Koneksi — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<div class="flex flex-wrap items-end justify-between gap-3">
		<div>
			<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">Koneksi HoYoLAB</h1>
			<p class="mt-1 text-sm text-mist-400">
				Hubungkan akun untuk mengakses Battle Chronicle, catatan real-time, Diary, dan klaim harian.
			</p>
		</div>
		<button class="btn-primary" onclick={() => (showForm = !showForm)}>
			<Icon name={showForm ? 'shield' : 'plus'} /> {showForm ? 'Tutup formulir' : 'Tambah koneksi'}
		</button>
	</div>

	{#if formSuccess}<Alert kind="success" message={formSuccess} />{/if}
	{#if pageError}<Alert kind="error" message={pageError} />{/if}

	{#if showForm}
		<section class="card-pad">
			<h2 class="text-lg font-bold text-white">Tambah koneksi</h2>
			<div class="mt-4 flex gap-2">
				<button
					class="btn {tab === 'cookie' ? 'bg-gold-400 text-night-950' : 'btn-secondary'}"
					type="button"
					onclick={() => (tab = 'cookie')}
				>
					Cookie HoYoLAB
				</button>
				<button
					class="btn {tab === 'authkey' ? 'bg-gold-400 text-night-950' : 'btn-secondary'}"
					type="button"
					onclick={() => (tab = 'authkey')}
				>
					Authkey saja
				</button>
			</div>

			{#if formError}
				<div class="mt-4"><Alert kind="error" message={formError} /></div>
			{/if}

			<form class="mt-5 space-y-5" onsubmit={submit}>
				{#if tab === 'cookie'}
					<div>
						<label class="label" for="cookie">Cookie HoYoLAB</label>
						<textarea
							id="cookie"
							class="input min-h-28 font-mono text-xs"
							required
							placeholder="ltuid=123456789; ltoken=xxxxxxxx; cookie_token_v2=xxxxxxxx"
							bind:value={cookie}
						></textarea>
						<p class="mt-1.5 text-xs text-mist-400">
							Satu cookie mencakup semua game yang tertaut di HoYoLAB. Sertakan
							<code class="text-mist-300">ltuid</code> dan <code class="text-mist-300">ltoken</code>;
							tambahkan <code class="text-mist-300">cookie_token_v2</code>,
							<code class="text-mist-300">account_mid_v2</code>, dan
							<code class="text-mist-300">account_id_v2</code> agar authkey wish bisa dibuat otomatis.
						</p>
					</div>
				{:else}
					<div class="grid gap-4 sm:grid-cols-2">
						<div>
							<label class="label" for="authkey-game">Game</label>
							<select id="authkey-game" class="input" bind:value={game}>
								{#each GAME_KEYS.filter((g) => gameMeta(g).hasWishes) as key}
									<option value={key}>{gameMeta(key).name}</option>
								{/each}
							</select>
						</div>
						<div>
							<label class="label" for="authkey-uid">UID game</label>
							<input
								id="authkey-uid"
								class="input"
								required
								inputmode="numeric"
								placeholder="Contoh: 800000001"
								bind:value={uid}
							/>
						</div>
					</div>
					<div>
						<label class="label" for="authkey">Authkey</label>
						<textarea
							id="authkey"
							class="input min-h-28 font-mono text-xs"
							required
							placeholder="Tempel authkey (base64, ±1000 karakter) atau URL lengkap yang mengandung authkey=..."
							bind:value={authkey}
						></textarea>
						<p class="mt-1.5 text-xs text-mist-400">
							Authkey bersifat read-only dan berlaku ±24 jam, cukup untuk analisis {gameMeta(game).wishLabel}.
						</p>
					</div>
				{/if}

				<div class="grid gap-4 sm:grid-cols-2">
					<div>
						<label class="label" for="label">Label (opsional)</label>
						<input
							id="label"
							class="input"
							maxlength="80"
							placeholder="Contoh: Akun utama"
							bind:value={label}
						/>
					</div>
					<div>
						<span class="label">Mode penyimpanan</span>
						<div class="grid grid-cols-2 gap-2">
							<button
								type="button"
								class="rounded-xl border px-3 py-2.5 text-left text-xs transition {storageMode === 'session'
									? 'border-gold-400/60 bg-gold-400/10 text-white'
									: 'border-white/10 bg-night-900/60 text-mist-300 hover:border-white/20'}"
								onclick={() => (storageMode = 'session')}
							>
								<span class="block font-semibold">Sesi</span>
								<span class="mt-0.5 block text-mist-400">Tidak disimpan ke database</span>
							</button>
							<button
								type="button"
								class="rounded-xl border px-3 py-2.5 text-left text-xs transition {storageMode === 'persistent'
									? 'border-gold-400/60 bg-gold-400/10 text-white'
									: 'border-white/10 bg-night-900/60 text-mist-300 hover:border-white/20'}"
								onclick={() => (storageMode = 'persistent')}
							>
								<span class="block font-semibold">Persisten</span>
								<span class="mt-0.5 block text-mist-400">Terenkripsi, untuk klaim otomatis</span>
							</button>
						</div>
					</div>
				</div>

				<div class="flex flex-wrap gap-2">
					<button class="btn-primary" type="submit" disabled={submitting}>
						{#if submitting}<Spinner label="" />{/if}
						Verifikasi & simpan
					</button>
					<button class="btn-secondary" type="button" onclick={() => (showForm = false)}>Batal</button>
				</div>
			</form>

			<details class="mt-5 rounded-xl border border-white/8 bg-white/[0.02] px-4 py-3 text-sm">
				<summary class="cursor-pointer font-semibold text-mist-200">Cara mendapatkan cookie HoYoLAB</summary>
				<ol class="mt-2 list-decimal space-y-1 pl-5 text-xs leading-relaxed text-mist-400">
					<li>Buka <span class="text-mist-200">hoyolab.com</span> dan login ke akunmu.</li>
					<li>Tekan <span class="text-mist-200">F12</span> → tab <span class="text-mist-200">Application</span> → <span class="text-mist-200">Cookies</span> → <span class="text-mist-200">https://www.hoyolab.com</span>.</li>
					<li>Salin nilai <code>ltuid_v2</code> (atau <code>ltuid</code>) dan <code>ltoken_v2</code> (atau <code>ltoken</code>) lalu tempel dengan format <code>ltuid=...; ltoken=...</code>.</li>
					<li>Untuk impor wish otomatis tanpa authkey manual, salin juga <code>cookie_token_v2</code>, <code>account_mid_v2</code>, dan <code>account_id_v2</code>.</li>
				</ol>
			</details>
			<details class="mt-2 rounded-xl border border-white/8 bg-white/[0.02] px-4 py-3 text-sm">
				<summary class="cursor-pointer font-semibold text-mist-200">Cara mendapatkan authkey</summary>
				<p class="mt-2 text-xs leading-relaxed text-mist-400">
					Authkey muncul di URL saat membuka halaman riwayat wish di dalam game (PC) atau bisa
					diperoleh lewat alat pihak ketiga seperti stardb.gg. Nilainya berupa string base64 panjang
					yang mengandung <code>authkey=</code>. Cukup tempel URL lengkapnya; kami akan mengekstrak
					authkey-nya.
				</p>
			</details>
		</section>
	{/if}

	{#if loading}
		<div class="card-pad"><Spinner label="Memuat koneksi..." /></div>
	{:else if connections.length === 0}
		<div class="card-pad py-10 text-center">
			<p class="text-base font-semibold text-white">Belum ada koneksi</p>
			<p class="mt-1 text-sm text-mist-400">
				Klik "Tambah koneksi" untuk menghubungkan akun HoYoLAB pertamamu.
			</p>
		</div>
	{:else}
		<div class="space-y-4">
			{#each connections as conn (conn.id)}
				{@const busyState = busy[conn.id]}
				<article class="card-pad space-y-4">
					<div class="flex flex-wrap items-start justify-between gap-3">
						<div class="min-w-0">
							<div class="flex flex-wrap items-center gap-2">
								<a
									href="/app/connections/{conn.id}"
									class="truncate text-lg font-bold text-white hover:text-gold-300"
								>
									{conn.label}
								</a>
								<StatusBadge status={conn.cookie_status} />
							</div>
							<p class="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-mist-400">
								<span>{conn.storage_mode === 'persistent' ? 'Tersimpan (terenkripsi)' : 'Mode sesi'}</span>
								{#if conn.hoyolab_uid}<span>HoYoLAB UID: {conn.hoyolab_uid}</span>{/if}
								<span>
									{conn.has_cookies ? 'Cookie tersedia' : 'Tanpa cookie'}
								</span>
								{#if conn.last_verified_at}
									<span>Diverifikasi {timeAgo(conn.last_verified_at)}</span>
								{/if}
							</p>
						</div>
						<div class="flex flex-wrap gap-2">
							{#if conn.has_cookies}
								<button
									class="btn-secondary px-3 py-2 text-xs"
									disabled={!!busyState}
									onclick={() => refresh(conn)}
								>
									<Icon name="refresh" class="size-3.5" />
									{busyState === 'refresh' ? 'Memeriksa...' : 'Perbarui'}
								</button>
							{/if}
							{#if conn.storage_mode === 'session'}
								<button
									class="btn-secondary px-3 py-2 text-xs"
									disabled={!!busyState}
									onclick={() => setMode(conn, 'persistent')}
									title="Simpan kredensial terenkripsi di database agar klaim otomatis bisa berjalan"
								>
									Jadikan persisten
								</button>
							{:else}
								<button
									class="btn-secondary px-3 py-2 text-xs"
									disabled={!!busyState}
									onclick={() => setMode(conn, 'session')}
									title="Hapus kredensial dari database dan nonaktifkan klaim otomatis"
								>
									Jadikan mode sesi
								</button>
							{/if}
							<button
								class="btn-danger px-3 py-2 text-xs"
								disabled={!!busyState}
								onclick={() => remove(conn)}
							>
								<Icon name="trash" class="size-3.5" /> {busyState === 'delete' ? 'Menghapus...' : 'Hapus'}
							</button>
						</div>
					</div>

					{#if conn.last_error}
						<Alert kind="warning" message={conn.last_error} />
					{/if}

					<div class="grid gap-3 md:grid-cols-2">
						{#each gamesOf(conn) as gameKey}
							{@const accounts = accountsByGame(conn, gameKey)}
							<div class="rounded-xl border border-white/8 bg-white/[0.02] p-3.5">
								<div class="flex items-center justify-between gap-2">
									<GamePill game={gameKey} />
									<span class="text-[11px] text-mist-400">{accounts.length} akun</span>
								</div>
								<div class="mt-2.5 space-y-1.5">
									{#each accounts as account (account.id)}
										<button
											type="button"
											class="flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left transition {account.selected
												? 'border-gold-400/50 bg-gold-400/10'
												: 'border-white/8 bg-night-900/50 hover:border-white/20'}"
											disabled={!!busyState || account.selected}
											onclick={() => chooseAccount(conn, account)}
											title={account.selected ? 'Akun ini dipakai' : 'Pakai akun ini'}
										>
											<span class="min-w-0">
												<span class="block truncate text-sm font-semibold text-white">
													{account.nickname ?? 'Tanpa nama'}
												</span>
												<span class="block truncate text-[11px] text-mist-400">
													UID {account.uid}{#if account.level} · Lv.{account.level}{/if}{#if account.server} · {account.server}{/if}
												</span>
											</span>
											{#if account.selected}
												<span class="badge shrink-0 border border-gold-400/30 bg-gold-400/10 text-gold-300">Dipakai</span>
											{:else}
												<span class="shrink-0 text-[11px] text-mist-400">Pilih</span>
											{/if}
										</button>
									{/each}
								</div>
							</div>
						{/each}
					</div>

					{#if conn.authkeys.length > 0}
						<div class="flex flex-wrap items-center gap-2 text-xs text-mist-400">
							<span class="font-semibold text-mist-300">Authkey aktif:</span>
							{#each conn.authkeys as key (key.game)}
								<span class="badge border border-white/10 bg-white/5 text-mist-300">
									{gameMeta(key.game).short} · s/d {formatDateTime(key.expires_at)}
								</span>
							{/each}
						</div>
					{/if}

					<div class="flex flex-wrap gap-3 border-t border-white/8 pt-3 text-xs">
						<a class="font-semibold text-gold-300 hover:text-gold-400" href="/app/connections/{conn.id}">
							Buka Battle Chronicle & pengaturan →
						</a>
					</div>
				</article>
			{/each}
		</div>
	{/if}
</div>
