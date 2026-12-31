<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import Icon from '#lib/components/Icon.svelte';
	import { auth } from '#lib/auth.svelte.ts';

	onMount(() => {
		auth.ensure();
	});

	const features = [
		{
			icon: 'sparkles',
			title: 'Analisis Wish History',
			desc: 'Pity counter per banner, riwayat bintang 5, win rate 50/50, dan rata-rata pull — untuk Genshin, Star Rail, dan ZZZ.'
		},
		{
			icon: 'shield',
			title: 'Battle Chronicle',
			desc: 'Ringkasan akun, daftar karakter/agent, Spiral Abyss, Memory of Chaos, dan Abyss Honkai 3rd dalam satu dashboard.'
		},
		{
			icon: 'clock',
			title: 'Real-time Notes',
			desc: 'Pantau resin, Trailblaze Power, stamina, Battery Charge, dan lama waktu sampai penuh.'
		},
		{
			icon: 'gift',
			title: 'Diary Pemasukan',
			desc: 'Lihat asal-usul Primogem, Stellar Jade, dan Polychrome bulan ini beserta rincian kategorinya.'
		},
		{
			icon: 'refresh',
			title: 'Klaim Harian Otomatis',
			desc: 'Aktifkan check-in harian HoYoLAB untuk keempat game dan lihat riwayat klaimnya. Sepenuhnya opsional.'
		},
		{
			icon: 'users',
			title: 'Pencarian Pemain by UID',
			desc: 'Cek Battle Chronicle, karakter, Abyss, dan notes pemain lain hanya dengan UID — tanpa login, dengan cache dan batas laju.'
		},
		{
			icon: 'users',
			title: 'Multi-game, Multi-akun',
			desc: 'Satu koneksi HoYoLAB mencakup Genshin Impact, Honkai: Star Rail, Honkai Impact 3rd, dan Zenless Zone Zero.'
		}
	];

	const steps = [
		{ n: '01', title: 'Buat akun situs', desc: 'Akun situs hanya untuk menyimpan koneksi dan hasil analisis kamu.' },
		{ n: '02', title: 'Hubungkan HoYoLAB', desc: 'Tempel cookie (semua fitur) atau cukup authkey (khusus riwayat gacha, aman dibagikan).' },
		{ n: '03', title: 'Lihat & analisis', desc: 'Data di-cache, dihitung ulang secara lokal, dan bisa dibagikan lewat tautan read-only.' }
	];
</script>

<svelte:head><title>Genshin Tools — Dashboard & Analisis Wish HoYoLAB</title></svelte:head>

<div class="min-h-screen">
	<header class="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
		<a href="/" class="flex items-center gap-2.5">
			<span
				class="flex size-9 items-center justify-center rounded-xl bg-gold-400 text-base font-black text-night-950"
			>
				G
			</span>
			<span class="font-display text-lg font-bold tracking-wide text-white">Genshin Tools</span>
		</a>
		<nav class="flex items-center gap-2">
			{#if auth.user}
				<a class="btn-primary" href="/app">Buka Dashboard</a>
			{:else}
				<a class="btn-ghost" href="/login">Masuk</a>
				<a class="btn-primary" href="/register">Daftar gratis</a>
			{/if}
		</nav>
	</header>

	<main class="mx-auto max-w-6xl px-5">
		<section class="relative overflow-hidden py-14 sm:py-20">
			<div class="max-w-3xl">
				<p class="badge border border-gold-400/25 bg-gold-400/10 text-gold-300">
					<span class="size-1.5 rounded-full bg-gold-400"></span>
					Berdasarkan genshin.py · hanya region global (HoYoLAB)
				</p>
				<h1 class="font-display mt-5 text-4xl leading-tight font-bold text-white sm:text-6xl">
					Semua data akun <span class="text-gold-400">HoYoLAB</span>-mu, rapi dalam satu tempat.
				</h1>
				<p class="mt-5 max-w-2xl text-base leading-relaxed text-mist-300 sm:text-lg">
					Analisis wish history dengan pity counter, pantau Battle Chronicle, cek resin dan Diary,
					serta otomatiskan klaim harian untuk Genshin Impact, Honkai: Star Rail, Honkai Impact 3rd,
					dan Zenless Zone Zero.
				</p>
				<div class="mt-8 flex flex-wrap gap-3">
					<a class="btn-primary px-5 py-3 text-base" href="/register">
						Mulai sekarang <Icon name="arrow" />
					</a>
					<a class="btn-secondary px-5 py-3 text-base" href="/search">Cari pemain by UID</a>
					<a class="btn-secondary px-5 py-3 text-base" href="/login">Sudah punya akun</a>
				</div>
				<p class="mt-4 text-xs text-mist-400">
					Tanpa aplikasi tambahan · kredensial dienkripsi · bisa dicoba hanya dengan authkey
				</p>
			</div>
		</section>

		<section class="pb-8">
			<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
				{#each features as feature}
					<article class="card-pad">
						<div
							class="flex size-10 items-center justify-center rounded-xl border border-gold-400/20 bg-gold-400/10 text-gold-300"
						>
							<Icon name={feature.icon} class="size-5" />
						</div>
						<h3 class="mt-4 text-base font-bold text-white">{feature.title}</h3>
						<p class="mt-1.5 text-sm leading-relaxed text-mist-400">{feature.desc}</p>
					</article>
				{/each}
			</div>
		</section>

		<section class="py-12">
			<h2 class="font-display text-2xl font-bold text-white sm:text-3xl">Cara kerjanya</h2>
			<div class="mt-6 grid gap-4 md:grid-cols-3">
				{#each steps as step}
					<div class="card-pad relative">
						<span class="font-display text-3xl font-bold text-gold-400/50">{step.n}</span>
						<h3 class="mt-2 text-base font-bold text-white">{step.title}</h3>
						<p class="mt-1.5 text-sm text-mist-400">{step.desc}</p>
					</div>
				{/each}
			</div>
		</section>

		<section class="pb-16">
			<div
				class="card flex flex-col items-start justify-between gap-5 border-gold-400/20 p-6 sm:flex-row sm:items-center sm:p-8"
			>
				<div>
					<h2 class="text-xl font-bold text-white">Siap mencoba?</h2>
					<p class="mt-1 text-sm text-mist-400">
						Daftar gratis, lalu tempel authkey atau cookie HoYoLAB untuk mulai melihat datamu.
					</p>
				</div>
				<a class="btn-primary shrink-0 px-5 py-3" href="/register">
					Buat akun <Icon name="arrow" />
				</a>
			</div>
		</section>
	</main>

	<footer class="border-t border-white/8">
		<div
			class="mx-auto flex max-w-6xl flex-col gap-3 px-5 py-8 text-xs text-mist-400 sm:flex-row sm:items-center sm:justify-between"
		>
			<p>
				Fan-made project. Tidak berafiliasi dengan HoYoverse / miHoYo. Genshin Impact, Honkai: Star
				Rail, Honkai Impact 3rd, dan Zenless Zone Zero adalah merek milik HoYoverse.
			</p>
			<a class="shrink-0 hover:text-mist-200" href="/legal">Disclaimer & Privasi</a>
		</div>
	</footer>
</div>
