#!/usr/bin/env bash
# Yomi — start the backend and frontend together for local development.
# Also starts `ollama serve` if it is installed but not already running.
# Ctrl+C stops everything this script started.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

[ -x backend/.venv/bin/python ] || { echo "No backend venv — run ./scripts/setup.sh first."; exit 1; }
[ -d frontend/node_modules ]    || { echo "No frontend deps — run ./scripts/setup.sh first."; exit 1; }

PIDS=()
STARTED_OLLAMA=""
cleanup() {
  echo
  echo "Stopping…"
  for pid in "${PIDS[@]:-}"; do kill "$pid" 2>/dev/null || true; done
  [ -n "$STARTED_OLLAMA" ] && kill "$STARTED_OLLAMA" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Ensure Ollama is reachable; start it if installed but not running.
BASE="$(grep -E '^OLLAMA_BASE_URL=' .env 2>/dev/null | head -1 | cut -d= -f2 | tr -d '[:space:]')"
BASE="${BASE:-http://localhost:11434}"
if ! curl -sf "$BASE/api/tags" >/dev/null 2>&1; then
  if command -v ollama >/dev/null 2>&1; then
    echo "Starting ollama serve…"
    ollama serve >/tmp/yomi-ollama.log 2>&1 &
    STARTED_OLLAMA=$!
    for _ in $(seq 1 20); do
      curl -sf "$BASE/api/tags" >/dev/null 2>&1 && break
      sleep 0.5
    done
  else
    echo "⚠ Ollama is not running at $BASE and not installed — translation/analysis will return 503."
  fi
fi

echo "Backend  → http://localhost:8000   (API docs: /docs)"
( cd backend && exec .venv/bin/python -m uvicorn app.main:app --port 8000 ) &
PIDS+=($!)

echo "Frontend → http://localhost:5173"
( cd frontend && exec npm run dev ) &
PIDS+=($!)

echo
echo "Yomi is starting. Open http://localhost:5173  —  press Ctrl+C to stop."
wait
