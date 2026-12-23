#!/usr/bin/env sh
# Production start script (Render, Railway, Fly.io, VPS).
# Applies pending migrations, then starts one API process on $PORT.
set -e

alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
