#!/usr/bin/env bash
# Nyalakan lagi stack plane-dev setelah idle auto-stop.
set -euo pipefail

ROOT="$(dirname "$(readlink -f "$0")")"
cd "$ROOT"
ENV_FILE="${DEV_ENV_FILE:-$ROOT/dev.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "File env tidak ada: $ENV_FILE" >&2
  exit 2
fi

docker compose --project-name plane-dev --env-file "$ENV_FILE" -f "$ROOT/docker-compose.yml" up -d --remove-orphans
echo "plane-dev dinyalakan. Buka https://$(sed -n 's/^DEV_DOMAIN=//p' "$ENV_FILE")/"
