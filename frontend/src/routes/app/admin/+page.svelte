<script lang="ts">
	import { onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import GamePill from '#lib/components/GamePill.svelte';
	import Icon from '#lib/components/Icon.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { adminApi, connectionsApi, errorMessage } from '#lib/api.ts';
	import { statusLabel } from '#lib/format.ts';
	import type { Connection, ServiceSearchStatus } from '#lib/types.ts';

	let status = $state<ServiceSearchStatus | null>(null);
	let connections = $state<Connection[]>([]);
	let loading = $state(true);
	let cookie = $state('');
	let saving = $state(false);
	let toggling = $state(false);
	let deleting = $state(false);
	let usingConn = $state<number | null>(null);
	let error = $state('');
	let notice = $state('');
	let showCookieForm = $state(false);
	let currentStatus = $derived(status);
	let hasUsableConnection = $derived(connections.some((c) => c.has_cookies));

	const ALLOWED_DESCRIPTIONS: Record<string, string> = {
		summary: 'Ringkasan akun & statistik',
		characters: 'Karakter / agent',
		endgame: 'Spiral Abyss / Memory of Chaos / Abyss'
	};

	async function load() {
		loading = true;
		error = '';
		try {
			[status, connections] = await Promise.all([
				adminApi.getPublicSearch(),
				connectionsApi.list()
			]);
			showCookieForm = !status.configured;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			loading = false;
		}
	}

	onMount(load);

	async function save(event: SubmitEvent) {
		event.preventDefault();
		error = '';
		notice = '';
		saving = true;
		try {
			status = await adminApi.savePublicSearch(cookie, true);
			cookie = '';
			showCookieForm = false;
			notice = 'Cookie pencarian publik tersimpan dan sudah terverifikasi ke HoYoLAB.';
		} catch (e) {
			error = errorMessage(e);
		} finally {
			saving = false;
		}
	}

	async function useConnection(id: number) {
		error = '';
		notice = '';
		usingConn = id;
		try {
			status = await adminApi.useConnectionForPublicSearch(id);
			showCookieForm = false;
			notice = 'Cookie dari koneksi berhasil dijadikan cookie layanan pencarian publik.';
		} catch (e) {
			error = errorMessage(e);
		} finally {
			usingConn = null;
		}
	}

	async function toggle(enabled: boolean) {
		error = '';
		notice = '';
		toggling = true;
		try {
			status = await adminApi.togglePublicSearch(enabled);
			notice = enabled ? 'Pencarian publik diaktifkan.' : 'Pencarian publik dinonaktifkan.';
		} catch (e) {
			error = errorMessage(e);
		} finally {
			toggling = false;
		}
	}

	async function remove() {
		if (!window.confirm('Hapus cookie layanan pencarian publik? Fitur pencarian akan berhenti sampai cookie baru disimpan.')) return;
		error = '';
		notice = '';
		deleting = true;
		try {
			await adminApi.deletePublicSearch();
			status = null;
			showCookieForm = true;
			notice = 'Cookie layanan dihapus.';
			await load();
		} catch (e) {
			error = errorMessage(e);
		} finally {
			deleting = false;
		}
	}
</script>

<svelte:head><title>Pencarian Publik (Admin) — Genshin Tools</title></svelte:head>

<div class="space-y-6">
	<div>
		<h1 class="font-display text-2xl font-bold text-white sm:text-3xl">Pencarian Pemain Publik</h1>
		<p class="mt-1 max-w-3xl text-sm text-mist-400">
			Atur cookie HoYoLAB milik situs agar semua pengunjung bisa mencari pemain lain berdasarkan UID
			tanpa login. Cookie ini hanya dipakai untuk data Battle Chronicle yang publik dan read-only.
		</p>
	</div>

	{#if error}<Alert kind="error" message={error} />{/if}
	{#if notice}<Alert kind="success" message={notice} />{/if}

	{#if loading}
		<div class="card-pad"><Spinner label="Memuat status..." /></div>
	{:else if status}
		<section class="card-pad space-y-4">
			<div class="flex flex-wrap items-start justify-between gap-3">
				<div>
					<h2 class="text-base font-bold text-white">Status layanan</h2>
					<div class="mt-2 flex flex-wrap items-center gap-2">
						<span
							class="badge border {status.available
								? 'border-teal-400/30 bg-teal-400/10 text-teal-400'
								: status.status === 'invalid'
									? 'border-ember-400/30 bg-ember-400/10 text-ember-400'
									: 'border-white/10 bg-white/5 text-mist-300'}"
						>
							{status.available ? 'Aktif & berfungsi' : statusLabel(status.status)}
						</span>
						{#if status.hoyolab_uid}
							<span class="text-xs text-mist-400">HoYoLAB UID layanan: {status.hoyolab_uid}</span>
						{/if}
					</div>
					{#if status.last_error}
						<p class="mt-2 text-xs text-ember-400">{status.last_error}</p>
					{/if}
				</div>
				<div class="flex flex-wrap gap-2">
					{#if status.configured}
						<button
							class="btn {status.enabled
								? 'border border-teal-400/30 bg-teal-400/10 text-teal-400'
								: 'border border-white/10 bg-white/5 text-mist-200'}"
							disabled={toggling}
							onclick={() => toggle(!currentStatus!.enabled)}
						>
							{status.enabled ? 'Pencarian: AKTIF' : 'Pencarian: NONAKTIF'}
						</button>
						<button class="btn-secondary" onclick={() => (showCookieForm = !showCookieForm)}>
							{showCookieForm ? 'Tutup formulir' : 'Ganti cookie'}
						</button>
						<button class="btn-danger" disabled={deleting} onclick={remove}>
							<Icon name="trash" class="size-4" /> {deleting ? 'Menghapus...' : 'Hapus'}
						</button>
					{/if}
				</div>
			</div>

			<div class="grid gap-2.5 sm:grid-cols-3">
				{#each status.allowed_sections as section}
					<div class="rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-3">
						<p class="text-sm font-semibold text-white">{section}</p>
						<p class="mt-0.5 text-xs text-mist-400">{ALLOWED_DESCRIPTIONS[section] ?? section}</p>
					</div>
				{/each}
			</div>
			<p class="text-xs text-mist-400">
				Section privat (Real-time Notes, Diary, Wish history, klaim harian, redeem, transaksi) tidak
				pernah bisa diakses lewat cookie layanan ini — hanya lewat koneksi pribadi masing-masing
				pengguna.
			</p>
		</section>

		<section class="card-pad">
			<h2 class="text-base font-bold text-white">Pakai cookie dari koneksi saya</h2>
			<p class="mt-1 text-sm text-mist-400">
				Kalau kamu sudah menghubungkan akun di menu Koneksi, jadikan cookie koneksi itu sebagai
				cookie layanan tanpa menempel ulang. Hanya koneksi milik admin yang bisa dipakai.
			</p>
			{#if connections.length === 0}
				<p class="mt-3 text-sm text-mist-400">
					Belum ada koneksi. <a class="underline" href="/app/connections">Hubungkan akun di sini</a>.
				</p>
			{:else}
				<div class="mt-4 space-y-2">
					{#each connections as conn (conn.id)}
						<div class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/8 bg-white/[0.03] px-3.5 py-2.5">
							<div class="min-w-0">
								<p class="truncate text-sm font-semibold text-white">{conn.label}</p>
								<div class="mt-1 flex flex-wrap items-center gap-1.5">
									{#each [...new Set(conn.accounts.map((a) => a.game))] as g}
										<GamePill game={g} size="sm" />
									{/each}
									<span class="text-[11px] text-mist-400">
										{conn.has_cookies ? 'Cookie aktif' : 'Cookie tidak tersedia (mode sesi kedaluwarsa/restart)'}
									</span>
								</div>
							</div>
							<button
								class="btn-primary px-3 py-1.5 text-xs"
								disabled={!conn.has_cookies || usingConn !== null}
								onclick={() => useConnection(conn.id)}
							>
								{usingConn === conn.id ? 'Menyimpan...' : 'Jadikan cookie layanan'}
							</button>
						</div>
					{/each}
				</div>
				{#if !hasUsableConnection}
					<p class="mt-3 text-xs text-gold-300">
						Tidak ada koneksi dengan cookie aktif. Koneksi mode sesi kehilangan cookie setelah
						server restart — tempel ulang cookie di halaman koneksi (atau ubah ke mode persisten),
						lalu kembali ke sini.
					</p>
				{/if}
			{/if}
		</section>

		{#if showCookieForm || !status.configured}
			<section class="card-pad">
				<h2 class="text-base font-bold text-white">
					{status.configured ? 'Ganti cookie layanan' : 'Simpan cookie layanan'}
				</h2>
				<p class="mt-1 text-sm text-mist-400">
					Gunakan akun HoYoLAB khusus/alt bila memungkinkan. Cookie disimpan terenkripsi AES-256-GCM
					dan tidak pernah ditampilkan kembali. Cookie akan diverifikasi ke HoYoLAB sebelum disimpan.
				</p>
				<form class="mt-4 space-y-4" onsubmit={save}>
					<div>
						<label class="label" for="service-cookie">Cookie HoYoLAB (ltuid, ltoken, ...)</label>
						<textarea
							id="service-cookie"
							class="input min-h-28 font-mono text-xs"
							required
							placeholder="ltuid=123456789; ltoken=xxxxxxxx; ..."
							bind:value={cookie}
						></textarea>
					</div>
					<button class="btn-primary" type="submit" disabled={saving || !cookie.trim()}>
						{#if saving}<Spinner label="" />{/if}
						Verifikasi & simpan
					</button>
				</form>
				<details class="mt-4 rounded-xl border border-white/8 bg-white/[0.02] px-4 py-3 text-sm">
					<summary class="cursor-pointer font-semibold text-mist-200">Cara menyalin cookie HoYoLAB</summary>
					<ol class="mt-2 list-decimal space-y-1 pl-5 text-xs leading-relaxed text-mist-400">
						<li>Login ke <span class="text-mist-200">hoyolab.com</span> di browser.</li>
						<li>Tekan <span class="text-mist-200">F12</span> → tab <span class="text-mist-200">Network</span> → refresh halaman.</li>
						<li>Klik salah satu request ke <span class="text-mist-200">hoyolab.com</span> → <span class="text-mist-200">Request Headers</span> → salin seluruh nilai header <span class="text-mist-200">Cookie</span>.</li>
						<li>Tempel di kolom di atas. Minimal berisi <code>ltuid</code>/<code>ltuid_v2</code> dan <code>ltoken</code>/<code>ltoken_v2</code>.</li>
					</ol>
				</details>
			</section>
		{/if}

		<section class="card-pad text-xs leading-relaxed text-mist-400">
			<h3 class="text-sm font-bold text-mist-200">Catatan keamanan & ToS</h3>
			<ul class="mt-2 list-disc space-y-1.5 pl-5">
				<li>
					Cookie akun HoYoLAB setara kredensial akunmu. Karena itu fitur ini hanya memanggil endpoint
					<strong>publik read-only</strong>; jangan pernah menempelkan cookie ini di tempat lain.
				</li>
				<li>
					Pencarian dibatasi 30 permintaan/menit per IP dan 600 permintaan/10 menit secara global,
					dengan cache 5–30 menit per UID. Bila HoYoLAB membalas rate limit, pencarian otomatis
					masuk cooldown 5 menit.
				</li>
				<li>
					Bila suatu saat HoYoLAB menolak cookie (kedaluwarsa/di-logout), status berubah menjadi
					<em>invalid</em> dan pencarian publik berhenti otomatis sampai kamu memperbarui cookie.
				</li>
				<li>
					Penggunaan API tidak resmi untuk pencarian publik berada di luar ToS HoYoverse — pertimbangkan
					risiko pada akun yang cookie-nya dipakai.
				</li>
			</ul>
		</section>
	{/if}
</div>
