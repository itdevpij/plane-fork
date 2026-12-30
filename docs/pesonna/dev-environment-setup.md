# Setup lingkungan Plane dev

Panduan operator. File stack ada di `deployments/pesonna/dev/`. PR ini tidak men-deploy dan tidak menyentuh server.

URL yang dipakai: **https://plane-dev.pesonna.co.id** (publik, tanpa allowlist IP). Sign-up dimatikan (`ENABLE_SIGNUP=0`), jadi hanya akun seed yang bisa login. HTTPS lewat Traefik. Secret, database, Redis, RabbitMQ, dan bucket milik instance dev sendiri, terpisah dari produksi.

Jangan push tag untuk mencoba preview. Jangan memakai `plane.env`, volume `plane-app_*`, atau secret GitHub `DEPLOY_*` / environment `production`.

## 1. Ukur VPS produksi

Jalankan di VPS saat stack intools sedang hidup:

```bash
free -h
df -h
docker stats --no-stream
```

- Jika RAM tersedia kira-kira **≥ 2,5 GB** dan disk tersedia **≥ 15 GB**, stack dev boleh dipasang di VPS yang sama.
- Jika kurang, pakai VPS kecil terpisah (minimal 2 vCPU / 4 GB). File stack-nya sama; yang berubah hanya host, DNS, dan secret SSH.

Jangan build image di VPS.

## 2. DNS

Tambah record:

| Nama                      | Tipe           | Nilai                             |
| ------------------------- | -------------- | --------------------------------- |
| `plane-dev.pesonna.co.id` | A (atau CNAME) | IP host yang dipilih di langkah 1 |

Tunggu sampai nama itu mengarah ke host tersebut. Traefik di host itu yang menerbitkan sertifikat HTTPS.

## 3. Siapkan folder di host

Contoh path (boleh disesuaikan, asal **bukan** `plane-app`):

```bash
sudo mkdir -p /home/developer/apps/intools/plane/plane-dev
sudo chown developer:developer /home/developer/apps/intools/plane/plane-dev
```

Salin isi `deployments/pesonna/dev/` ke folder itu. Lalu:

```bash
cd /home/developer/apps/intools/plane/plane-dev
cp dev.env.example dev.env
chmod 600 dev.env
chmod +x deploy-dev.sh start-dev.sh idle-stop.sh
```

Isi `dev.env`:

- Generate secret baru untuk `SECRET_KEY`, `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, dan `SEED_PASSWORD`.
- Ganti `SEED_EMAIL` ke email uji yang dikontrol.
- Samakan `TRAEFIK_NETWORK`, `TRAEFIK_ENTRYPOINT`, dan `TRAEFIK_CERTRESOLVER` dengan Traefik di host.
- Biarkan `ENABLE_SIGNUP=0`.
- Jangan menempel nilai dari produksi.

Pastikan network Docker Traefik sudah ada (`docker network ls`). Nama default di template: `traefik`.

Login GHCR di host jika package image bersifat privat:

```bash
echo "$GHCR_READ_TOKEN" | docker login ghcr.io -u <github-user> --password-stdin
```

## 4. Secret dan environment GitHub

Repo `itdevpij/plane-fork` → Settings → Environments → buat environment **`development`** (bukan `production`).

Secret di environment itu:

| Secret            | Isi                                                                    |
| ----------------- | ---------------------------------------------------------------------- |
| `DEV_SSH_KEY`     | Private key khusus deploy dev. Jangan pakai `DEPLOY_SSH_KEY` produksi. |
| `DEV_SSH_TARGET`  | `developer@<ip-host-dev>`                                              |
| `DEV_KNOWN_HOSTS` | Keluaran `ssh-keyscan -t ed25519 <ip-host-dev>`                        |

Di host, kunci publik itu dikunci ke skrip deploy dev:

```
command="/home/developer/apps/intools/plane/plane-dev/deploy-dev.sh",restrict ssh-ed25519 AAAA... github-actions-plane-dev
```

Selama ketiga secret itu kosong, workflow `.github/workflows/pesonna-dev-deploy.yml` tetap hijau dan **melewati** deploy.

## 5. Auto-stop idle

Setelah folder terpasang:

```bash
sudo cp plane-dev-idle.service plane-dev-idle.timer /etc/systemd/system/
# Sesuaikan WorkingDirectory dan ExecStart jika path folder berbeda.
sudo systemctl daemon-reload
sudo systemctl enable --now plane-dev-idle.timer
```

Timer memeriksa setiap 15 menit. Jika log `web`/`api` diam ≥ 2 jam, stack di-`stop` (volume tetap). Nyalakan lagi:

```bash
./start-dev.sh
```

Atau tunggu deploy berikutnya dari push ke `pesonna/dev`.

## 6. Deploy pertama (setelah PR stack di-merge ke `pesonna/dev`)

Push ke `pesonna/dev` mem-build `plane-backend` dan `plane-frontend` dengan tag `dev-<sha>`, lalu SSH menjalankan `deploy-dev.sh`. Skrip itu pull, migrate, `up -d`, cek `/api/instances/`, seed user + workspace kosong, dan memastikan `ENABLE_SIGNUP=0`.

Cek:

```bash
curl -I https://plane-dev.pesonna.co.id/api/instances/
```

Login dengan `SEED_EMAIL` / `SEED_PASSWORD`. Mencoba daftar akun baru harus ditolak.

Rollback image: jalankan `./deploy-dev.sh dev-<sha-lama>`. Dump DB dev ada di `archive/` jika database sempat hidup sebelum deploy.

## Yang tidak boleh

- Menyalin dump, password, atau kunci produksi ke `dev.env`
- Mengarahkan `plane-dev.pesonna.co.id` ke API atau DB `plane.pesonna.co.id`
- Menjalankan compose ini dengan project name `plane-app`
- Push tag `v*-pesonna.*` hanya untuk mendapat URL dev
