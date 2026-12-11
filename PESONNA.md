# Plane versi Pesonna

Fork dari [makeplane/plane](https://github.com/makeplane/plane) untuk fitur internal kita.
Produksi: https://plane.pesonna.co.id (VPS, `/home/developer/apps/intools/plane/plane-app`).

## Branch dan tag

| Ref | Isi |
|---|---|
| `pesonna/main` | Branch kerja kita: tag upstream yang sedang dipakai + perubahan kita. Semua fitur di-merge ke sini. |
| `preview` | Salinan branch default upstream. Jangan dipakai untuk kerja. Jangan klik "Sync fork": workflow upstream (Build Branch, CodeQL) akan jalan dan gagal karena tidak ada secret Docker Hub. |
| `v1.5.1` | Tag upstream yang jadi dasar `pesonna/main` saat ini (sebelumnya `v1.3.1`). |
| `v1.5.1-pesonna.N` | Rilis kita. Push tag ini = build image. |

Fitur baru: buat branch dari `pesonna/main` (mis. `feat/nama-fitur`), PR ke `pesonna/main`.

## Rilis (build image)

```bash
git switch pesonna/main && git pull
git tag v1.5.1-pesonna.1
git push origin v1.5.1-pesonna.1
```

GitHub Actions (`.github/workflows/pesonna-build-images.yml`) mem-build 6 image ke
`ghcr.io/itdevpij/plane-{backend,frontend,space,admin,live,proxy}:<tag>`.
Jangan build image di VPS: RAM-nya tidak cukup dan bisa mematikan aplikasi lain.

## Deploy ke VPS

Di `/home/developer/apps/intools/plane/plane-app` (user `developer`):

1. Backup DB:
   `docker exec plane-app-plane-db-1 sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > archive/$(date +%s).plane.dump`
2. Ubah di **`plane.env` dan `.env`** (isinya harus sama):
   `PLANE_IMAGE_PREFIX=ghcr.io/itdevpij` dan `APP_RELEASE=v1.5.1-pesonna.N`
3. `docker compose --env-file plane.env pull && docker compose --env-file plane.env up -d`
4. Cek https://plane.pesonna.co.id dan `docker compose --env-file plane.env logs -f migrator api`.

Rollback: kembalikan `APP_RELEASE` ke rilis sebelumnya lalu ulangi langkah 3.
Kalau rilis baru membawa migrasi DB, restore dump dari langkah 1.

Jangan jalankan `./setup.sh upgrade` lagi: itu menimpa `docker-compose.yaml` dengan versi upstream
(label Traefik dan `PLANE_IMAGE_PREFIX` hilang) dan kembali ke image `makeplane/*`.

## Aturan menulis perubahan

- Usahakan fitur dibuat di luar Plane dulu (REST API / webhook Plane). Fork hanya kalau memang harus.
- Perubahan kecil dan terkumpul. Makin sedikit file upstream yang disentuh, makin ringan upgrade.
- Model/tabel baru taruh di Django app sendiri (mis. `apps/api/plane/pesonna/`) dengan migrasinya
  sendiri, jangan menambah migrasi di app bawaan (`plane/db/migrations`). Nomor migrasinya akan
  bentrok saat upgrade upstream.
- Kode bersama frontend ada di `packages/`; perubahan di sana ikut mengubah beberapa image.

## Development lokal

Ikuti `CONTRIBUTING.md` upstream (Node + pnpm + Python, `docker-compose-local.yml` untuk DB/Redis/MinIO).
Tidak ada environment staging Plane di VPS: Plane termasuk intools, satu environment saja.

## Upgrade ke versi upstream baru

```bash
git fetch upstream tag vX.Y.Z --no-tags
git switch -c upgrade/vX.Y.Z pesonna/main
git merge --no-ff vX.Y.Z             # merge, bukan rebase: pesonna/main dipakai bersama
# selesaikan konflik, tes lokal, lalu PR ke pesonna/main
```

Sebelum merge, bandingkan file deploy upstream dan terapkan perubahannya ke `plane-app/` di VPS:
`git diff vLAMA vX.Y.Z -- deployments/cli/community/docker-compose.yml deployments/cli/community/variables.env`

Setelah di-merge: perbarui tabel di atas, lalu rilis `vX.Y.Z-pesonna.1`.
Baca catatan rilis upstream untuk setiap versi yang dilewati (perubahan env/compose).

## Lisensi

Plane berlisensi AGPL-3.0. Versi yang dimodifikasi dan dipakai lewat jaringan wajib menyediakan
source-nya ke penggunanya. Repo ini memenuhi itu selama bisa diakses pengguna Plane kita.
