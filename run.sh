#!/usr/bin/env bash
# VoC Lens launcher for macOS:  ./run.sh
set -euo pipefail
cd "$(dirname "$0")"

# 1. find a Python >= 3.9
PY=""
for c in ${PYTHON:-} python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "✗ Python 3.9+ not found. Install Python 3.11 from https://www.python.org/downloads/macos/ and re-run."
  exit 1
fi
echo "→ Using $($PY --version) at $(command -v $PY)"

# 2. virtual environment (recreate if missing or broken)
if [ ! -x ".venv/bin/python" ] || ! .venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  echo "→ Creating virtual environment (.venv)…"
  rm -rf .venv
  "$PY" -m venv .venv
fi

# 3. install packages (only when requirements.txt changed)
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  echo "→ Installing packages (first time takes a few minutes)…"
  .venv/bin/python -m pip install --upgrade pip -q
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/.installed
fi

# 4. pick a free port
PORT=${PORT:-8000}
while lsof -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; do
  echo "  port $PORT is busy, trying $((PORT + 1))"
  PORT=$((PORT + 1))
done

# 5. start
echo "→ Starting VoC Lens on http://127.0.0.1:$PORT   (press Ctrl+C to stop)"
( for i in $(seq 1 120); do
    if curl -s -o /dev/null "http://127.0.0.1:$PORT/api/health"; then
      echo "✓ Server ready - opening http://127.0.0.1:$PORT"
      open "http://127.0.0.1:$PORT"; exit 0
    fi
    sleep 1
  done
  echo "✗ Server did not start within 2 minutes - check the messages above" ) &
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port "$PORT"
