# Genshin Tools

Web publik multi-user untuk Genshin Impact, Honkai: Star Rail, Honkai Impact 3rd, dan Zenless Zone Zero — dibangun di atas [genshin.py](https://github.com/seriaati/genshin.py). Hanya mendukung region global (HoYoLAB overseas); fitur khusus Tiongkok/Miyoushe sengaja tidak diimplementasikan.

## Fitur

- **Analisis Wish / Warp / Signal** — impor riwayat gacha via authkey, pity counter per banner, soft/hard pity, riwayat bintang 5, win rate 50/50, rata-rata pull, filter & tabel pull, tautan berbagi publik read-only (UID disembunyikan secara default).
- **Battle Chronicle** — ringkasan akun & statistik, daftar karakter/agent, Spiral Abyss, Memory of Chaos, Abyss HI3, Real-time Notes (resin/Trailblaze Power/stamina/Battery Charge), dan Diary pemasukan.
- **Otomasi (opsional)** — klaim hadiah check-in harian HoYoLAB per game, dengan log riwayat, hanya aktif pada koneksi mode persisten.
- **Pencarian Pemain by UID (publik)** — pengunjung tanpa login bisa mencari pemain lain lewat UID untuk Genshin, Star Rail, HI3, dan ZZZ: ringkasan Battle Chronicle, karakter/agent, dan endgame. Memakai cookie layanan milik admin (`ServiceCredential`, terenkripsi), hanya section publik read-only, dengan cache 5–30 menit, rate limit per IP + global, cooldown otomatis saat HoYoLAB membalas 429, dan status `invalid` otomatis bila cookie ditolak.
- **Tools** — banner aktif, daftar item gacha, redeem code, cek kartu profil HoYoLAB.
- **Vault kredensial** — cookie & authkey dienkripsi AES-256-GCM; dua mode penyimpanan: `session` (hanya di cache TTL, tidak masuk database) dan `persistent` (terenkripsi di database, dibutuhkan untuk otomasi). Hook `on_cookie_update` menyimpan cookie yang di-rotate genshin.py.
- **Multi-game, multi-akun** — satu koneksi HoYoLAB mencakup keempat game; tiap game bisa memilih akun (UID) aktif.

## Struktur

```
backend/    FastAPI + genshin.py + SQLAlchemy (async) + vault terenkripsi + scheduler/ARQ worker
frontend/   SvelteKit + Svelte 5 (runes) + Tailwind CSS v4
scripts/    dev.ps1 untuk menjalankan backend + frontend sekaligus
```

## Menjalankan lokal (Windows, tanpa Docker)

Semua langkah dari root repo:

```powershell
# 1. Backend
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env

# 2. Frontend
cd frontend; npm install; cd ..

# 3. Jalankan keduanya
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```

Atau lewat script npm di root:

```powershell
npm run api    # uvicorn di http://127.0.0.1:8000  (docs: /api/docs)
npm run web    # SvelteKit di http://localhost:5173 (proxy /api -> backend)
npm run test:api
npm run check:web
```

Default lokal: SQLite (`backend/data/app.db`) + cache in-memory + scheduler built-in (`ENABLE_BACKGROUND_JOBS=true`). Tidak perlu Redis/Postgres.

## Konfigurasi

Lihat `backend/.env.example`. Yang penting:

| Variabel | Keterangan |
|---|---|
| `SECRET_KEY` | **Wajib diganti di produksi.** Kunci turunan enkripsi vault. |
| `ADMIN_EMAILS` | Email admin situs (dipisah koma). Kosong = pengguna pertama yang terdaftar dianggap admin. |
| `DATABASE_URL` | Default SQLite. Untuk Postgres: `postgresql+asyncpg://...`. |
| `REDIS_URL` | Opsional. Jika diisi: cache + lock lintas proses + ARQ worker. |
| `ENABLE_BACKGROUND_JOBS` | `false` bila memakai worker ARQ terpisah. |
| `SECURE_COOKIES` | `true` di belakang HTTPS. |
| `CORS_ORIGINS` | Origin frontend yang diizinkan (dev: `http://localhost:5173`). |

## Deploy (serverless / cloud)

- **Static build** frontend: `cd frontend && npm run build` (SPA, `ssr = false`), sajikan dari CDN/host static (Vercel/Cloudflare Pages/Netlify). Arahkan `/api/*` ke backend (rewrite/proxy) agar cookie sesi tetap first-party.
- **Backend**: container FastAPI (`uvicorn app.main:app --host 0.0.0.0 --port 8000`, tambahkan `--proxy-headers`), misalnya Cloud Run / Fly Machines / Railway. Set `SECURE_COOKIES=true`, `DATABASE_URL` ke Postgres (Neon dsb.), `REDIS_URL` ke Redis (Upstash dsb.).
- **Worker/scheduler**: jalankan proses yang hidup terus: `python -m arq app.workers.WorkerSettings` (butuh Redis), lalu set `ENABLE_BACKGROUND_JOBS=false` di API.
- **Impor wish di serverless**: panggil `POST /api/connections/{id}/wishes/import` lalu `POST /api/connections/{id}/wishes/imports/{import_id}/run` (atau serahkan ke worker ARQ untuk impor besar).

## Pencarian pemain publik (cookie layanan)

1. Login sebagai admin (email di `ADMIN_EMAILS`; pengguna pertama otomatis admin bila kosong).
2. Buka `/app/admin`. Ada dua cara mengisi cookie layanan:
   - **Pakai cookie dari koneksi saya** — satu klik untuk memakai cookie koneksi admin yang sudah terhubung (tanpa tempel ulang; koneksi mode sesi harus masih punya cookie aktif), atau
   - **Tempel cookie HoYoLAB** langsung di formulir → **Verifikasi & simpan**.
3. Pengunjung membuka `/search`, memasukkan UID, dan memilih game/tab. Tanpa login.
4. Hanya section publik yang tersedia: `summary`, `characters`, `endgame` (Genshin & HSR). Notes/Diary/Wish/klaim harian/redeem tidak bisa diakses lewat cookie layanan ini.
5. Bila cookie kedaluwarsa, admin mendapat status `invalid` dan pencarian berhenti otomatis sampai cookie diperbarui. Menu nonaktifkan/hapus tersedia di `/app/admin`.

## Keamanan & batasan

- Kredensial tidak pernah dikembalikan API setelah disimpan dan tidak ditulis ke log. Authkey disimpan dengan `expires_at` (≤24 jam) dan dibersihkan otomatis.
- Rate limit sederhana per IP untuk endpoint sensitif; serialisasi request per koneksi (`asyncio.Lock` + lock Redis) untuk mengurangi `TooManyRequests` dari HoYoLAB.
- Error genshin.py dipetakan ke HTTP: cookie/authkey invalid → 401, rate limit → 429, captcha → 409, data tidak publik → 403.
- Klaim harian otomatis tidak mencoba melewati captcha; bila HoYoLAB meminta verifikasi, status dicatat `needs_verification`.
- Fan-made project, tidak berafiliasi dengan HoYoverse. Halaman `/legal` memuat disclaimer & kebijakan privasi.

## Testing

```powershell
cd backend; .venv\Scripts\python.exe -m pytest -q   # 30 test: engine statistik wish, vault, API, impor wish, pencarian publik (HoYoLAB dimock)
cd frontend; npm run check; npm run build
```

## Ide pengembangan berikutnya

- Halaman Battle Chronicle khusus HSR (Pure Fiction, Apocalyptic Shadow, Rogue) dan HI3 (Memorial Arena, Elysian Realm).
- Statistik pull lanjutan (grafik per bulan, distribusi pity, import dari file UIGF).
- Login OAuth (GitHub/Google) selain email+password.
- Migrasi Alembic untuk skema database.
- Notifikasi (Discord/Telegram/email) saat resin penuh atau klaim harian gagal.
