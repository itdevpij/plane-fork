# Proposal lingkungan dev Plane (URL preview, kapasitas kecil)

Dokumen ini hanya usulan. Tidak mengubah CI, deploy, compose, atau server.

Tujuan: branch `pesonna/dev` bisa menghasilkan URL yang bisa dibuka di browser, supaya perubahan (misalnya Kanban di Workspace Views) dicek sebelum masuk produksi, tanpa meniru stack produksi yang berat.

## Kondisi sekarang (dari repo)

Produksi: https://plane.pesonna.co.id di VPS, folder `/home/developer/apps/intools/plane/plane-app`, user `developer`. Tidak ada staging. `PESONNA.md` menulis bahwa Plane termasuk intools dan hanya punya satu environment.

Alur rilis di `pesonna/main` hari ini:

1. Push tag `v*-pesonna.*` (contoh yang sudah ada: `v1.5.1-pesonna.0` di commit `941d62b9a`) memicu `.github/workflows/pesonna-build-images.yml`.
2. Workflow itu mem-build enam image `linux/amd64` di GitHub Actions dan mendorongnya ke GHCR: `ghcr.io/itdevpij/plane-{backend,frontend,space,admin,live,proxy}:<tag>`. Build sukses tercatat untuk `v1.3.1-pesonna.0` dan `v1.5.1-pesonna.0`.
3. Deploy ke VPS masih manual: backup Postgres, samakan `PLANE_IMAGE_PREFIX=ghcr.io/itdevpij` dan `APP_RELEASE` di `plane.env` serta `.env`, lalu `docker compose --env-file plane.env pull && up -d`.
4. Image tidak di-build di VPS karena RAM VPS tidak cukup dan bisa mematikan aplikasi lain di mesin yang sama.
5. Compose produksi di VPS tidak ada di repo. Yang ada di repo adalah template upstream (`docker-compose.yml`, `deployments/cli/community/docker-compose.yml`). `PESONNA.md` menyebut compose di VPS memakai label Traefik dan `PLANE_IMAGE_PREFIX`; `./setup.sh upgrade` dilarang karena menimpa file itu dan kembali ke image `makeplane/*`.

Branch `chore/pesonna-cicd` (belum di-merge, 2 commit di atas `pesonna/main`: `57bdb0350`, `4dda78fcf`) menambah:

- `.github/workflows/pesonna-ci.yml`: format/lint/types web dan ruff API pada PR ke `pesonna/main`.
- Job `deploy` di workflow build image: setelah tag rilis `vX.Y.Z-pesonna.N` dan keenam image lolos, SSH ke VPS dan menjalankan `deployments/pesonna/deploy.sh`. Secret yang disebut namanya saja: `DEPLOY_SSH_KEY`, `DEPLOY_SSH_TARGET`, `DEPLOY_KNOWN_HOSTS`, environment GitHub `production`.
- `deploy.sh`: validasi tag, pull image, dump DB, ganti `APP_RELEASE`, `up -d`, tunggu `/api/instances/` HTTP 200, rollback image jika gagal.
- Wrapper MCP `tools/pesonna/plane_mcp_pesonna.py` dan perluasan `PESONNA.md`.

Push ke `pesonna/dev` saat ini tidak men-deploy apa pun. Workflow build hanya jalan pada tag atau `workflow_dispatch`. Branch default GitHub fork masih `preview`. Jangan "Sync fork" dan jangan push tag hanya untuk mencoba preview: tag `v*-pesonna.*` membangun image, dan setelah CI/CD itu di-merge, tag rilis juga men-deploy produksi.

Stack penuh Community (dari compose upstream) kira-kira: `web`, `space`, `admin`, `live`, `api`, `worker`, `beat-worker`, `migrator`, Postgres 15, Valkey 7.2, RabbitMQ 3.13, MinIO/Silo, plus proxy Caddy jika tidak ada reverse proxy lain. Plane mendokumentasikan minimum 2 vCPU / 4 GB RAM untuk stack penuh, 8 GB disarankan untuk produksi. Pengembangan lokal di `CONTRIBUTING.md` meminta 12 GB RAM. Satu uji homelab Plane (edisi lain, aktivitas minimal) memakai sekitar 5 GB memori kontainer.

Yang relevan untuk cek UI Workspace Views / Kanban:

- `apps/web` adalah SPA statis (`ssr: false`). Image `plane-frontend` menyajikan `apps/web/build/client` lewat Caddy. `VITE_API_BASE_URL` kosong berarti browser memanggil API di origin yang sama.
- Proxy merutekan `/api`, `/auth`, `/static` ke API, `/uploads` ke MinIO, `/` ke web. `/live`, `/spaces`, `/god-mode` hanya perlu jika kolaborasi dokumen, Space publik, atau admin instance ikut diuji.
- Session memakai cookie (`session-id`). Origin web dan API harus cocok dengan `WEB_URL` / `CORS_ALLOWED_ORIGINS`.
- Celery memakai broker AMQP (`AMQP_URL` atau variabel `RABBITMQ_*`). Mengganti RabbitMQ dengan Redis tidak didukung di konfigurasi default; jangan diandalkan untuk preview.
- Kanban yang mengubah work item tetap butuh API + Postgres. Worker dibutuhkan jika perubahan menyentuh tugas latar (notifikasi, versi deskripsi, ekspor).

Angka RAM/CPU/disk di bawah adalah perkiraan kasar untuk 1–2 orang yang membuka UI, bukan hasil ukur di VPS Pesonna. Kapasitas VPS yang tersisa tidak tertulis di repo; itu harus diukur pemilik sebelum memilih host.

Aturan data yang berlaku untuk semua opsi:

- Jangan memakai database, Redis, RabbitMQ, bucket, `SECRET_KEY`, kunci MinIO, atau token produksi.
- Jangan restore dump produksi ke lingkungan dev kecuali ada keputusan terpisah, data dibersihkan, dan akses dibatasi. Default: DB kosong + seed kecil.
- Jangan mengarahkan frontend preview ke API/DB produksi. Setiap drag Kanban, edit, atau unggah akan menulis data nyata di https://plane.pesonna.co.id.

---

## Opsi A — Compose ramping di host yang sama atau VPS kecil, URL tetap

Satu stack dev yang hidup terus atau bangun saat dibutuhkan, di belakang Traefik yang sudah ada, misalnya `https://plane-dev.pesonna.co.id`.

Layanan yang dijalankan: `web`, `api`, `worker`, `migrator` (sekali jalan), Postgres, Valkey, RabbitMQ, MinIO, dan proxy kecil atau router Traefik. `space`, `admin`, dan `live` dimatikan. `beat-worker` boleh dimatikan jika yang dicek hanya tampilan Kanban; nyalakan jika perlu tugas terjadwal.

Image di-build di GitHub Actions saat push ke `pesonna/dev` (tag image misalnya `dev-<sha>`), bukan di VPS. Batasi memori/CPU per kontainer. Setelah idle (misalnya 2 jam tanpa request), `compose stop`; start lagi lewat tautan atau webhook sederhana. Volume data dev tetap terpisah dari volume `plane-app`.

Perkiraan saat aktif, 1–2 pengguna:

| | Perkiraan |
|---|---|
| RAM | 1,5–2,5 GB (RabbitMQ + API + worker yang paling besar) |
| CPU | 1 vCPU cukup; 2 vCPU lebih nyaman saat pull/start |
| Disk | 8–15 GB (image yang di-pull + volume DB/unggahan kecil) |
| Saat idle setelah stop | mendekati 0 RAM; disk volume tetap |

Biaya bulanan: Rp 0 tambahan jika VPS produksi masih punya sisa ~2,5 GB RAM dan ~10 GB disk. Jika tidak, VPS terpisah 2 vCPU / 4 GB biasanya di kisaran USD 5–12/bulan tergantung penyedia. GitHub Actions untuk build image memakai kuota Actions yang sudah dipakai rilis.

Yang harus disediakan pemilik:

- Konfirmasi sisa RAM/disk VPS (`free -h`, `df -h`, `docker stats` produksi) **atau** VPS/dev host terpisah.
- Akses untuk memasang compose dev, jaringan Docker, dan label Traefik. Kunci SSH deploy produksi yang dikunci ke `deploy.sh` tidak cukup dan tidak boleh dipakai ulang untuk perintah bebas.
- Record DNS `plane-dev.pesonna.co.id` (atau nama lain) ke host yang dipilih.
- Secret baru: password DB/Redis/RabbitMQ/MinIO dev, `SECRET_KEY` dev. Jika build+deploy otomatis: token GHCR read di host, dan secret SSH **dev** yang terpisah dari produksi.
- Akun uji di instance dev (bukan akun produksi).

Keamanan data: tinggi, selama compose dev tidak dihubungkan ke container/volume `plane-app-*`. Risiko utama opsi ini adalah salah mount volume atau memakai `plane.env` produksi.

Upaya: sedang. Perlu compose baru, workflow build untuk branch (bukan tag rilis), skrip deploy dev yang menolak tag produksi, batas resource, dan auto-stop. Cocok untuk Kanban karena web dan API sama-sama dari `pesonna/dev`.

Catatan kapasitas: `PESONNA.md` sudah menyatakan RAM VPS tidak cukup untuk **build**. Menjalankan stack ramping **mungkin** muat, tetapi hanya setelah diukur. Jika sisa RAM di bawah ~2,5 GB, jangan taruh stack ini di VPS produksi.

---

## Opsi B — Hanya frontend statis di host gratis, API terpisah

`apps/web` bisa di-build dan di-host sebagai file statis (Cloudflare Pages, atau Caddy kecil). Biaya hosting frontend bisa USD 0.

Ini **tidak** menghasilkan lingkungan uji yang aman atau lengkap jika frontend itu memanggil API produksi:

- SPA memakai cookie session. Origin `*.pages.dev` berbeda dari `plane.pesonna.co.id`, jadi login/CORS/`WEB_URL` produksi harus diubah — itu menyentuh produksi.
- Setiap aksi Kanban (pindah kolom, edit work item) menulis ke DB produksi.
- Perubahan API di `pesonna/dev` tidak ikut ter-preview.

Agar opsi B berguna, frontend preview harus menunjuk **API dev**, dan API dev tetap butuh Postgres/Redis/RabbitMQ seperti opsi A. Menghemat biaya hanya di sisi web; backend tetap harus ada di suatu host. Image web saat ini mengosongkan `VITE_API_BASE_URL` (same-origin). Preview beda origin perlu build dengan URL API dev, CORS, dan cookie yang disetel untuk origin itu — lebih rapuh daripada satu origin `plane-dev.pesonna.co.id`.

Perkiraan:

| Bagian | RAM | CPU | Disk | Biaya |
|---|---|---|---|---|
| Frontend statis saja | ~0 di server kita | ~0 | kecil, di CDN | USD 0 |
| API dev yang tetap wajib | 1,2–2,0 GB | 1 vCPU | 8–12 GB | sama seperti backend opsi A |

Yang harus disediakan pemilik: akun host statis, DNS, **dan** tetap API+DB dev. Tanpa API dev, opsi ini ditolak.

Keamanan data: aman hanya jika API-nya instance dev. Menghubungkan Pages ke produksi tidak boleh.

Upaya: rendah untuk mock UI tanpa data; tinggi jika dipaksa jadi preview sungguhan karena CORS, cookie, dan dua tempat deploy. Tidak disarankan sebagai jalur utama Kanban.

---

## Opsi C — Lingkungan ephemeral per PR

Setiap PR mendapat URL sendiri (`pr-123.plane-dev...`), stack dibuat saat PR dibuka dan dihapus saat PR ditutup.

Ini memakai pola yang sama dengan opsi A, dikali jumlah PR yang aktif. Satu stack ramping ~2 GB RAM. Dua PR bersamaan sudah ~4 GB, di luar sisa kapasitas yang aman di VPS intools. Isolasi data bagus (DB per PR, dibuang setelahnya), tetapi orkestrasi, DNS wildcard, pembersihan volume, dan antrian build jauh lebih besar daripada kebutuhan "satu URL untuk cek `pesonna/dev`".

Perkiraan per PR aktif: 1,5–2,5 GB RAM, 1 vCPU, 8–15 GB disk sementara. Biaya: VPS lebih besar, atau beberapa environment berbayar. Di VPS produksi, opsi ini tidak masuk akal.

Yang harus disediakan pemilik: host dengan RAM longgar, DNS wildcard, secret, dan kebijakan siapa yang boleh membuka URL PR.

Upaya: tinggi. Bisa dipertimbangkan belakangan jika ada beberapa fitur paralel; tidak untuk langkah pertama.

---

## Rekomendasi

Pakai **opsi A**, dengan syarat kapasitas:

1. Ukur dulu sisa RAM dan disk VPS produksi saat stack intools berjalan.
2. Jika sisa RAM ≥ ~2,5 GB dan disk ≥ ~15 GB: pasang stack ramping di VPS yang sama, project compose terpisah (misalnya `plane-dev`), volume terpisah, batas memori, auto-stop saat idle, URL `https://plane-dev.pesonna.co.id`.
3. Jika sisa RAM di bawah itu: VPS kecil terpisah (2 vCPU / 4 GB) dengan stack ramping yang sama. Jangan menjejalkan stack kedua ke VPS yang sudah sesak.
4. Build image tetap di GitHub Actions. Jangan build di VPS.
5. Picu dari push ke `pesonna/dev`. Jangan memakai tag `v*-pesonna.*` untuk preview.
6. Data dev kosong atau seed sintetis. Tidak ada koneksi ke Postgres/Redis/MinIO/secret produksi.
7. Untuk Kanban Workspace Views, origin yang sama untuk web+API lebih sederhana daripada frontend di host lain.

Opsi B hanya masuk akal sebagai tambahan belakangan, dan hanya jika API-nya instance dev. Opsi C ditunda.

Usulan batas kontainer awal (boleh disetel setelah `docker stats`):

| Layanan | Batas memori kasar |
|---|---|
| web | 64–128 MB |
| api (`GUNICORN_WORKERS=1`) | 512 MB |
| worker | 384–512 MB |
| postgres (`max_connections` kecil, mis. 50) | 256 MB |
| valkey | 64 MB |
| rabbitmq | 256–384 MB |
| minio | 128–256 MB |
| proxy/caddy jika dipakai | 64 MB |

Total plafon sekitar 2–2,5 GB. Jika kontainer kena OOM, naikkan hanya layanan itu; jangan diam-diam menyalakan space/admin/live.

Alur yang diusulkan setelah opsi ini disetujui (belum dikerjakan di PR ini):

1. Pemilik mengukur VPS dan memilih host + nama DNS.
2. Siapkan folder dan env dev di host, terpisah dari `plane-app`.
3. Tambah workflow build image `dev` dan deploy ke environment GitHub `development` (bukan `production`).
4. Seed workspace uji, buka URL, cek Kanban, lalu biarkan auto-stop bekerja.

Yang tidak boleh dilakukan saat implementasi nanti: merge ke `pesonna/main` hanya untuk mencoba preview, push tag, memakai ulang secret production, atau mengarahkan `plane-dev` ke database produksi.

## Keputusan yang diminta dari pemilik

- Setuju opsi A (disarankan), atau pilih B/C dengan alasan.
- Hasil ukur RAM/disk VPS, atau keputusan memakai host terpisah.
- Nama DNS yang diinginkan (`plane-dev.pesonna.co.id` atau lain).
- Apakah URL dev boleh publik di internet, atau hanya untuk IP/VPN tertentu.
- Apakah data uji cukup seed kosong, atau perlu salinan data yang sudah dianonimkan (bukan dump produksi mentah).
