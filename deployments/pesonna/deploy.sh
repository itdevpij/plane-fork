#!/usr/bin/env bash
# Deploy Plane versi Pesonna di VPS: ./deploy.sh vX.Y.Z-pesonna.N
#
# Dipasang di /home/developer/apps/intools/plane/plane-app/deploy.sh dan dipanggil
# GitHub Actions lewat SSH dengan kunci yang di authorized_keys dikunci ke skrip ini
# (command="..."), jadi tag datang dari $SSH_ORIGINAL_COMMAND. Lihat PESONNA.md.
set -euo pipefail
umask 077 # dump DB berisi hash password user

cd"$(dirname "$(readlink -f "$0")")"

TAG="${SSH_ORIGINAL_COMMAND:-${1:-}}"
# Input dari luar: hanya tag rilis yang lolos, tidak ada karakter shell lain.
if ! [[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-pesonna\.[0-9]+$ ]]; then
  echo "Tag tidak valid: '$TAG' (format: vX.Y.Z-pesonna.N)" >&2
  exit 2
fi

exec 9>/tmp/plane-deploy.lock
flock -n 9 || { echo "Deploy lain sedang berjalan" >&2; exit 3; }

URL="https://$(sed -n 's/^APP_DOMAIN=//p' plane.env)/api/instances/"
PREV="$(sed -n 's/^APP_RELEASE=//p' plane.env)"
TS="$(date +%s)"
compose() { docker compose --env-file plane.env "$@"; }
set_release() { sed -i "s|^APP_RELEASE=.*|APP_RELEASE=$1|" plane.env; }

echo "==> $PREV -> $TAG"

# 1. Pull dulu: kalau image belum ada/gagal, aplikasi tidak tersentuh.
APP_RELEASE="$TAG" compose pull --quiet

# 2. Backup DB sebelum migrasi. Simpan 10 terakhir.
docker exec plane-app-plane-db-1 sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' \
  > "archive/$TS.before-$TAG.deploy.dump"
ls -1t archive/*.deploy.dump | tail -n +11 | xargs -r rm --
echo "==> Backup: archive/$TS.before-$TAG.deploy.dump"

# 3. Ganti versi dan jalankan.
set_release "$TAG"
compose up -d

# 4. Tunggu API sehat (maks 5 menit, migrasi ikut di dalamnya).
for _ in $(seq 60); do
  if [ "$(curl -s -o /dev/null -w '%{http_code}' "$URL")" = "200" ]; then
    echo "==> OK: $TAG jalan"
    exit 0
  fi
  sleep 5
done

# 5. Gagal: kembalikan image lama. DB tidak di-restore otomatis.
echo "==> GAGAL: API tidak sehat. Kembali ke $PREV" >&2
compose logs --tail 50 migrator api >&2 || true
set_release "$PREV"
compose up -d
echo "Kalau migrasi $TAG merusak data, restore manual dari archive/$TS.before-$TAG.deploy.dump (lihat PESONNA.md)." >&2
exit 1
