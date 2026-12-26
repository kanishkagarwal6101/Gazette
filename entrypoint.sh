#!/bin/sh
set -eu

# Volumes that cannot store macOS extended attributes keep them in
# AppleDouble files named `._*`. Alembic loads every `*.py` under versions/,
# and those sidecar files are not Python.
find alembic -name '._*' -delete

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
