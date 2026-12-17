# Plane versi Pesonna

Fork dari [makeplane/plane](https://github.com/makeplane/plane) untuk fitur internal kita.
Produksi: https://plane.pesonna.co.id (VPS, `/home/developer/apps/intools/plane/plane-app`).

## Branch dan tag

| Ref | Isi |
|---|---|
| `pesonna/main` | Yang jalan di produksi: tag upstream dasar + semua perubahan kita. Hanya diubah lewat PR. |
| `feat/<nama>`, `fix/<nama>` | Fitur/perbaikan kita. Dari `pesonna/main`, PR ke `pesonna/main`. |
| `upstream/<nama>` | Cherry-pick fitur/perbaikan dari upstream (lihat di bawah). PR ke `pesonna/main`. |
| `upgrade/vX.Y.Z` | Naik versi upstream (merge tag upstream). PR ke `pesonna/main`. |
| `preview` | Salinan branch default upstream. Jangan dipakai untuk kerja. Jangan klik "Sync fork": workflow upstream (Build Branch, CodeQL) akan jalan dan gagal karena tidak ada secret Docker Hub. |
| `v1.5.1` | Tag upstream yang jadi dasar `pesonna/main` saat ini (sebelumnya `v1.3.1`). |
| `vX.Y.Z-pesonna.N` | Rilis kita. Push tag ini = build image + deploy ke produksi. |

Aturan nomor rilis `vX.Y.Z-pesonna.N`:
- `X.Y.Z` selalu sama dengan tag upstream dasar `pesonna/main`.
- `N` naik 1 setiap rilis (fitur kita, cherry-pick, atau perbaikan), mulai dari `0` di dasar baru.
  Contoh: `v1.5.1-pesonna.0` → `.1` → `.2`; setelah upgrade ke v1.6.0 → `v1.6.0-pesonna.0`.
- Tag hanya dibuat di commit `pesonna/main` dan tidak pernah dipindah/dihapus. Salah rilis = rilis `N+1`.

Remote lokal yang dipakai di perintah-perintah di bawah:

```bash
git remote add upstream git@github.com:makeplane/plane.git
# Cukup branch preview: upstream punya branch yang namanya hanya beda huruf besar/kecil
# dan itu merusak ref di macOS.
git config remote.upstream.fetch '+refs/heads/preview:refs/remotes/upstream/preview'
```

## Alur kerja

1. `git switch -c feat/nama-fitur origin/pesonna/main`, kerjakan, push, buka PR ke `pesonna/main`.
2. `Pesonna: CI` (`.github/workflows/pesonna-ci.yml`) mengecek format, lint, type (web) dan ruff (api).
3. Merge PR (squash untuk `feat/`/`fix/`; **merge commit** untuk `upgrade/` dan `upstream/`, supaya sha dan catatan `-x` upstream tetap ada).
4. Rilis: buat tag di `pesonna/main`.

## Rilis (build + deploy otomatis)

```bash
git fetch origin && git switch pesonna/main && git pull
git describe --tags --abbrev=0          # rilis terakhir, mis. v1.5.1-pesonna.0
git tag -a v1.5.1-pesonna.1 -m "ringkas isi rilis"
git push origin v1.5.1-pesonna.1
```

`.github/workflows/pesonna-build-images.yml` lalu:
1. mem-build 6 image ke `ghcr.io/itdevpij/plane-{backend,frontend,space,admin,live,proxy}:<tag>`;
2. kalau semua build lolos, job `deploy` (environment `production`) SSH ke VPS dan menjalankan
   `deploy.sh <tag>`: pull image → backup DB ke `archive/<waktu>.before-<tag>.deploy.dump`
   (10 terakhir disimpan) → ganti `APP_RELEASE` → `up -d` → tunggu `/api/instances/` 200
   (maks 5 menit). Kalau tidak sehat, image dikembalikan ke rilis sebelumnya dan job gagal.

Build manual dari tab Actions (tag apa saja, mis. `-rc1`) hanya build, tidak deploy.
Jangan build image di VPS: RAM-nya tidak cukup dan bisa mematikan aplikasi lain.

### Setup CD (sekali)

Di VPS, `deployments/pesonna/deploy.sh` disalin ke `plane-app/deploy.sh` (salin ulang tiap kali skrip itu berubah).
Kunci SSH khusus CI ada di `~/.ssh/authorized_keys` user `developer`, dikunci ke skrip itu:

```
command="/home/developer/apps/intools/plane/plane-app/deploy.sh",restrict ssh-ed25519 AAAA... github-actions-plane-deploy
```

Di GitHub repo `itdevpij/plane-fork` → Settings → Environments → `production` → secrets:
- `DEPLOY_SSH_KEY`: private key pasangan kunci di atas
- `DEPLOY_SSH_TARGET`: `developer@<ip-vps>`
- `DEPLOY_KNOWN_HOSTS`: keluaran `ssh-keyscan -t ed25519 <ip-vps>`

Kalau deploy perlu persetujuan, tambahkan "Required reviewers" di environment yang sama.

## Deploy / rollback manual

Di `/home/developer/apps/intools/plane/plane-app` (user `developer`):

```bash
./deploy.sh v1.5.1-pesonna.N      # deploy atau rollback ke rilis mana pun
docker compose --env-file plane.env logs -f migrator api
```

`.env` adalah symlink ke `plane.env`, jadi cukup satu file.
Kalau rilis membawa migrasi DB yang merusak data, rollback image saja tidak cukup: restore dump
`archive/*.before-<tag>.deploy.dump` (langkah restore ada di `upgrade-v1.5.1/UPGRADE.md` bagian Rollback).

Jangan jalankan `./setup.sh upgrade` lagi: itu menimpa `docker-compose.yaml` dengan versi upstream
(label Traefik dan `PLANE_IMAGE_PREFIX` hilang) dan kembali ke image `makeplane/*`.

## Aturan menulis perubahan

- Usahakan fitur dibuat di luar Plane dulu (REST API / webhook Plane). Fork hanya kalau memang harus.
- Perubahan kecil dan terkumpul. Makin sedikit file upstream yang disentuh, makin ringan upgrade.
- Model/tabel baru taruh di Django app sendiri (mis. `apps/api/plane/pesonna/`) dengan migrasinya
  sendiri, jangan menambah migrasi di app bawaan (`plane/db/migrations`). Nomor migrasinya akan
  bentrok saat upgrade upstream.
- Kode bersama frontend ada di `packages/`; perubahan di sana ikut mengubah beberapa image.
- Setiap perubahan di file upstream diberi komentar `PESONNA:` (mis. `// PESONNA: sembunyikan menu X`).
  Saat upgrade, `git grep -n PESONNA` dan `git diff vX.Y.Z pesonna/main --stat` menunjukkan semua yang kita ubah.
- File baru milik kita diberi nama/folder `pesonna` (workflow `pesonna-*.yml`, `deployments/pesonna/`, `plane/pesonna/`)
  supaya tidak pernah bentrok dengan file upstream.

## Ambil fitur/perbaikan dari upstream (cherry-pick)

Untuk mengambil commit tertentu tanpa naik versi:

```bash
git fetch upstream && git fetch origin
git log --oneline upstream/preview -- <path>      # cari commit yang diinginkan
git switch -c upstream/nama-singkat origin/pesonna/main
git cherry-pick -x <sha>                          # -x mencatat sha asal di pesan commit
# konflik: selesaikan, git add, git cherry-pick --continue
git push -u origin upstream/nama-singkat          # PR ke pesonna/main, merge commit
```

- Ambil commit fiturnya **beserta commit yang dibutuhkannya** (cek `git show <sha> --stat`; kalau menyentuh
  banyak file yang belum ada di basis kita, lebih aman tunggu upgrade versi).
- Hindari cherry-pick commit yang menambah migrasi di `plane/db/migrations`: migrasinya bergantung pada
  migrasi upstream sebelumnya. Kalau memang perlu, tunggu upgrade versi.
- Saat nanti upgrade ke versi yang sudah berisi commit itu, git biasanya menganggapnya sama; kalau konflik,
  pakai versi upstream (`git checkout --theirs <file>`) kecuali bagian yang bertanda `PESONNA:`.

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

Setelah di-merge: perbarui tabel di atas, lalu rilis `vX.Y.Z-pesonna.0`.
Baca catatan rilis upstream untuk setiap versi yang dilewati (perubahan env/compose).

## Akses Plane dari AI agent (MCP)

Pakai MCP server resmi [`plane-mcp-server`](https://github.com/makeplane/plane-mcp-server) (stdio).
Agent bertindak sebagai akun pemilik token: semua task/komentar tercatat atas nama orang itu.

1. Buat token di https://plane.pesonna.co.id/settings/profile/api-tokens/ (token pribadi, jangan dibagi).
2. Tambahkan ke config MCP agent (Claude Code, Cursor, Codex, dll.):

```json
{
  "mcpServers": {
    "plane": {
      "command": "uvx",
      "args": ["--from", "plane-mcp-server==0.3.7", "python", "-I", "<repo>/tools/pesonna/plane_mcp_pesonna.py"],
      "env": {
        "PLANE_BASE_URL": "https://plane.pesonna.co.id",
        "PLANE_WORKSPACE_SLUG": "it-pesonna-indonesia-jaya",
        "PLANE_API_KEY": "<token>"
      }
    }
  }
}
```

- `tools/pesonna/plane_mcp_pesonna.py` = MCP resmi + tool `image_upload`: unggah gambar (file lokal atau URL)
  dan dapatkan tag `<image-component>` untuk `description_html` / `comment_html`. MCP resmi saja tidak bisa
  menaruh gambar di deskripsi/komentar. Tanpa gambar, `"args": ["plane-mcp-server==0.3.7", "stdio"]` juga cukup.
- Butuh `uv` (https://docs.astral.sh/uv/). Versi dipin: versi baru bisa memakai API yang belum ada di basis Plane kita; naikkan setelah dites.
- Di macOS lebih aman simpan token di Keychain (`security add-generic-password -U -s plane-mcp -a "$USER" -w`)
  dan jalankan lewat skrip yang mengisi `PLANE_API_KEY="$(security find-generic-password -s plane-mcp -a "$USER" -w)"`
  lalu `exec` perintah `uvx` di atas, supaya token tidak tertulis di file config.
- Sudah dites di v1.5.1-pesonna.0: baca project, buat task, buat sub-task (`parent`), assign, edit, filter PQL, hapus,
  gambar di deskripsi dan komentar.
  Tool khusus Plane berbayar (customer, release, initiative, dll.) tidak jalan di versi kita.

## Lisensi

Plane berlisensi AGPL-3.0. Versi yang dimodifikasi dan dipakai lewat jaringan wajib menyediakan
source-nya ke penggunanya. Repo ini memenuhi itu selama bisa diakses pengguna Plane kita.
