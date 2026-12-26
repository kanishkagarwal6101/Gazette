#!/bin/sh
# Daily collect. Cron runs this at 09:00 local time.
# Postgres must be up (docker compose). The external drive must be mounted.
set -eu

ROOT="/Volumes/BatArchive/personal code/Gazette"
cd "$ROOT"
mkdir -p logs

LOG="$ROOT/logs/collect-$(date +%Y%m%d).log"
{
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
  "$ROOT/.venv/bin/python" -m app.collectors
} >> "$LOG" 2>&1
