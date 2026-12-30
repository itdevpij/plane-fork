#!/usr/bin/env bash
# Deploy stack Plane dev. Dipanggil manual atau lewat SSH:
#   ./deploy-dev.sh dev-<40-char-sha>
# Menolak tag rilis produksi dan tidak menyentuh folder/volume plane-app.
set -euo pipefail
umask 077

ROOT="$(dirname "$(readlink -f "$0")")"
cd "$ROOT"

if [[ "$ROOT" == *"/plane-app"* ]]; then
  echo "Jalankan skrip ini dari folder plane-dev, bukan plane-app." >&2
  exit 2
fi

TAG="${SSH_ORIGINAL_COMMAND:-${1:-}}"
if [[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-pesonna\.[0-9]+$ ]]; then
  echo "Tag rilis produksi ditolak: '$TAG'" >&2
  exit 2
fi
if ! [[ "$TAG" =~ ^dev-[0-9a-f]{40}$ ]]; then
  echo "Tag tidak valid: '$TAG' (wajib dev-<sha 40 hex>)" >&2
  exit 2
fi

ENV_FILE="${DEV_ENV_FILE:-$ROOT/dev.env}"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "File env tidak ada: $ENV_FILE" >&2
  exit 2
fi
if [[ "$ENV_FILE" == *"/plane-app/"* ]] || [[ "$(basename "$ENV_FILE")" == "plane.env" ]]; then
  echo "Jangan memakai env produksi." >&2
  exit 2
fi

if grep -Eq 'CHANGE_ME|plane-app' "$ENV_FILE"; then
  echo "dev.env masih berisi placeholder atau rujukan plane-app." >&2
  exit 2
fi

set -a
# shellcheck source=/dev/null
source "$ENV_FILE"
set +a

if [[ "${ENABLE_SIGNUP:-}" != "0" ]]; then
  echo "ENABLE_SIGNUP harus 0 di lingkungan dev publik." >&2
  exit 2
fi
if [[ "${COMPOSE_PROJECT_NAME:-}" != "plane-dev" ]]; then
  echo "COMPOSE_PROJECT_NAME harus plane-dev." >&2
  exit 2
fi

exec 9>/tmp/plane-dev-deploy.lock
flock -n 9 || { echo "Deploy dev lain sedang berjalan" >&2; exit 3; }

compose() { docker compose --project-name plane-dev --env-file "$ENV_FILE" -f "$ROOT/docker-compose.yml" "$@"; }

PREV="$(grep -E '^APP_RELEASE=' "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)"
ARCHIVE_DIR="$ROOT/archive"
mkdir -p "$ARCHIVE_DIR"

echo "==> ${PREV:-none} -> $TAG"

APP_RELEASE="$TAG" compose pull --quiet

if compose ps --status running --services 2>/dev/null | grep -qx plane-dev-db; then
  TS="$(date +%s)"
  docker exec plane-dev-plane-dev-db-1 sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' \
    > "$ARCHIVE_DIR/$TS.before-$TAG.dev.dump" || true
  find "$ARCHIVE_DIR" -maxdepth 1 -name '*.dev.dump' -printf '%T@ %p\n' | sort -nr | tail -n +6 | awk '{print $2}' | xargs -r rm --
fi

if grep -q '^APP_RELEASE=' "$ENV_FILE"; then
  sed -i "s|^APP_RELEASE=.*|APP_RELEASE=$TAG|" "$ENV_FILE"
else
  echo "APP_RELEASE=$TAG" >> "$ENV_FILE"
fi

compose up -d plane-dev-db plane-dev-redis plane-dev-mq plane-dev-minio
compose run --rm --no-deps migrator
compose up -d --remove-orphans

ok=0
for _ in $(seq 60); do
  if compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/instances/', timeout=5)" >/dev/null 2>&1; then
    ok=1
    break
  fi
  sleep 5
done

if [[ "$ok" -ne 1 ]]; then
  echo "==> GAGAL: /api/instances/ tidak sehat" >&2
  compose logs --tail 50 migrator api >&2 || true
  if [[ -n "${PREV}" && "$PREV" =~ ^dev-[0-9a-f]{40}$ ]]; then
    echo "==> Rollback image ke $PREV" >&2
    sed -i "s|^APP_RELEASE=.*|APP_RELEASE=$PREV|" "$ENV_FILE"
    APP_RELEASE="$PREV" compose pull --quiet || true
    compose up -d --remove-orphans || true
  fi
  echo "DB dev tidak di-restore otomatis. Dump ada di $ARCHIVE_DIR jika sempat dibuat." >&2
  exit 1
fi

compose exec -T \
  -e "SEED_EMAIL=${SEED_EMAIL}" \
  -e "SEED_PASSWORD=${SEED_PASSWORD}" \
  -e "SEED_WORKSPACE_NAME=${SEED_WORKSPACE_NAME}" \
  -e "SEED_WORKSPACE_SLUG=${SEED_WORKSPACE_SLUG}" \
  -e "SEED_FIRST_NAME=${SEED_FIRST_NAME:-Dev}" \
  -e "SEED_LAST_NAME=${SEED_LAST_NAME:-Pesonna}" \
  api python /seed_dev.py

echo "==> OK: $TAG di https://${DEV_DOMAIN}/"
