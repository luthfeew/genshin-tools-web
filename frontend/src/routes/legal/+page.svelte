<svelte:head><title>Disclaimer & Privasi — Genshin Tools</title></svelte:head>

<div class="mx-auto max-w-3xl px-5 py-10">
	<a href="/" class="text-sm text-gold-300 hover:text-gold-400">← Kembali ke beranda</a>
	<h1 class="font-display mt-4 text-3xl font-bold text-white">Disclaimer & Kebijakan Privasi</h1>
	<p class="mt-2 text-sm text-mist-400">Terakhir diperbarui: Desember 2026</p>

	<div class="mt-8 space-y-5">
		<section class="card-pad">
			<h2 class="text-lg font-bold text-white">Bukan layanan resmi</h2>
			<p class="mt-2 text-sm leading-relaxed text-mist-300">
				Genshin Tools adalah proyek fan-made yang tidak berafiliasi, disponsori, atau didukung oleh
				HoYoverse / miHoYo. Genshin Impact, Honkai: Star Rail, Honkai Impact 3rd, dan Zenless Zone
				Zero beserta seluruh aset dan mereknya adalah milik HoYoverse. Layanan ini menggunakan API
				publik HoYoLAB melalui library open-source
				<span class="text-mist-200">genshin.py</span>. Penggunaan berada di luar ketentuan resmi
				HoYoverse dan menjadi risiko masing-masing pengguna.
			</p>
		</section>

		<section class="card-pad">
			<h2 class="text-lg font-bold text-white">Kredensial HoYoLAB</h2>
			<ul class="mt-2 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-mist-300">
				<li>
					<strong class="text-mist-200">Cookie HoYoLAB</strong> setara dengan kredensial akun. Kami
					menyimpannya dalam bentuk terenkripsi (AES-256-GCM) dan tidak pernah menampilkannya
					kembali di antarmuka maupun log. Mode <em>sesi</em> menyimpan cookie terenkripsi hanya di
					cache sementara dengan masa berlaku terbatas; mode <em>persisten</em> menyimpannya di
					database agar fitur klaim otomatis dapat berjalan.
				</li>
				<li>
					<strong class="text-mist-200">Authkey</strong> bersifat read-only, berlaku ±24 jam, dan
					aman dibagikan. Authkey juga disimpan terenkripsi dengan masa berlaku yang sama.
				</li>
				<li>
					Kamu dapat memutus koneksi kapan pun; seluruh cookie, authkey, data wish, dan tautan
					berbagi milik koneksi tersebut akan dihapus.
				</li>
				<li>
					Jangan pernah membagikan cookie atau password HoYoLAB kepada siapa pun, termasuk kepada
					layanan lain.
				</li>
			</ul>
		</section>

		<section class="card-pad">
			<h2 class="text-lg font-bold text-white">Data yang disimpan</h2>
			<p class="mt-2 text-sm leading-relaxed text-mist-300">
				Akun situs (email, nama tampilan, hash password), koneksi HoYoLAB (kredensial terenkripsi,
				daftar UID dan nama karakter, status), riwayat gacha yang kamu impor, tautan berbagi
				read-only, serta log klaim harian. Data dari HoYoLAB di-cache sementara (beberapa menit
				sampai beberapa jam) untuk mengurangi permintaan. Kami tidak menjual data dan tidak memakai
				analytics pihak ketiga di halaman yang memuat kredensial.
			</p>
		</section>

		<section class="card-pad">
			<h2 class="text-lg font-bold text-white">Batasan layanan</h2>
			<p class="mt-2 text-sm leading-relaxed text-mist-300">
				Layanan hanya mendukung region global (HoYoLAB overseas); fitur khusus region Tiongkok
				(Miyoushe) tidak disediakan. HoYoLAB dapat membatasi permintaan, meminta verifikasi captcha,
				atau mengubah API kapan saja sehingga sebagian fitur bisa gagal sementara. Klaim harian
				otomatis disediakan apa adanya dan dapat memicu verifikasi captcha; kamu dapat
				menonaktifkannya kapan pun.
			</p>
		</section>
	</div>
</div>
