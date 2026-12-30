#!/usr/bin/env bash
# Hentikan stack plane-dev jika tidak ada log request web/api selama IDLE_STOP_SECONDS.
# Tidak menjalankan compose down: volume data dev tetap ada.
set -euo pipefail

ROOT="$(dirname "$(readlink -f "$0")")"
cd "$ROOT"
ENV_FILE="${DEV_ENV_FILE:-$ROOT/dev.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "File env tidak ada: $ENV_FILE" >&2
  exit 0
fi

set -a
# shellcheck source=/dev/null
source "$ENV_FILE"
set +a

IDLE_STOP_SECONDS="${IDLE_STOP_SECONDS:-7200}"
compose() { docker compose --project-name plane-dev --env-file "$ENV_FILE" -f "$ROOT/docker-compose.yml" "$@"; }

running="$(compose ps --status running --services 2>/dev/null || true)"
if [[ -z "$running" ]]; then
  exit 0
fi

# Ambil timestamp log terakhir dari web dan api. Format docker: 2026-12-30T08:00:00.000000000Z
latest=""
while IFS= read -r line; do
  ts="${line%% *}"
  if [[ "$ts" > "$latest" ]]; then
    latest="$ts"
  fi
done < <(compose logs --no-color --timestamps --tail 20 web api 2>/dev/null || true)

now_epoch="$(date -u +%s)"
if [[ -z "$latest" ]]; then
  echo "Tidak ada log web/api; stack dibiarkan menyala."
  exit 0
fi

latest_epoch="$(date -u -d "$latest" +%s 2>/dev/null || true)"
if [[ -z "$latest_epoch" ]]; then
  echo "Tidak bisa membaca waktu log terakhir: $latest" >&2
  exit 0
fi

idle_for=$((now_epoch - latest_epoch))
if (( idle_for >= IDLE_STOP_SECONDS )); then
  echo "Idle ${idle_for}s >= ${IDLE_STOP_SECONDS}s; menghentikan plane-dev."
  compose stop
else
  echo "Masih aktif: idle ${idle_for}s < ${IDLE_STOP_SECONDS}s."
fi
