#!/usr/bin/env bash
# Yomi — one-command setup for a fresh clone (macOS).
# Checks prerequisites, creates the Python venv + installs deps, installs the
# frontend packages, creates .env, and offers to pull the local Ollama model.
# Safe to re-run: every step is idempotent.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

bold() { printf "\n\033[1m%s\033[0m\n" "$1"; }
ok()   { printf "  \033[32m✓\033[0m %s\n" "$1"; }
warn() { printf "  \033[33m!\033[0m %s\n" "$1"; }
die()  { printf "  \033[31m✗ %s\033[0m\n" "$1" >&2; exit 1; }

bold "Yomi setup"

# 1. Platform ---------------------------------------------------------------
if [ "$(uname)" = "Darwin" ]; then
  ok "macOS detected"
else
  warn "Not macOS — native Vision OCR (/api/ocr) will be unavailable."
fi

# 2. Python (need 3.10+, prefer 3.12) ---------------------------------------
PY=""
for c in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1; then
    v="$("$c" -c 'import sys; print(sys.version_info[0]*100 + sys.version_info[1])' 2>/dev/null || echo 0)"
    if [ "$v" -ge 310 ]; then PY="$c"; break; fi
  fi
done
[ -n "$PY" ] || die "Python 3.10+ not found. Install it, e.g.  brew install python@3.12"
ok "Python $("$PY" --version 2>&1 | awk '{print $2}') ($PY)"

# 3. Backend venv + dependencies --------------------------------------------
bold "Backend"
"$PY" -m venv backend/.venv
backend/.venv/bin/python -m pip install -q --upgrade pip
backend/.venv/bin/python -m pip install -q -r backend/requirements.txt
ok "Python dependencies installed into backend/.venv"

# 4. .env -------------------------------------------------------------------
if [ -f .env ]; then
  ok ".env already present"
else
  cp .env.example .env
  ok "Created .env from .env.example"
fi

# 5. Frontend dependencies --------------------------------------------------
bold "Frontend"
if command -v npm >/dev/null 2>&1; then
  ( cd frontend && npm install --no-audit --no-fund >/dev/null 2>&1 )
  ok "Node dependencies installed (frontend/node_modules)"
else
  warn "npm not found — install Node 18+ (brew install node), then: cd frontend && npm install"
fi

# 6. Ollama + model ---------------------------------------------------------
bold "Local model (Ollama)"
MODEL="$(grep -E '^OLLAMA_MODEL=' .env 2>/dev/null | head -1 | cut -d= -f2 | tr -d '[:space:]')"
MODEL="${MODEL:-qwen2.5:7b}"
if command -v ollama >/dev/null 2>&1; then
  ok "Ollama installed ($(ollama --version 2>/dev/null | head -1))"
  if ollama list 2>/dev/null | grep -q "${MODEL%%:*}"; then
    ok "Model $MODEL already pulled"
  else
    warn "Model $MODEL is not pulled yet (qwen2.5:7b is ~4.7 GB)."
    read -r -p "  Pull it now? [y/N] " answer || answer=""
    if [[ "$answer" =~ ^[Yy]$ ]]; then
      ollama pull "$MODEL" && ok "Pulled $MODEL"
    else
      warn "Skipped. Pull later with:  ollama pull $MODEL"
    fi
  fi
else
  warn "Ollama not installed. Get it from https://ollama.com (or brew install ollama),"
  warn "then:  ollama pull $MODEL"
fi

# Done ----------------------------------------------------------------------
bold "Setup complete"
cat <<'EOF'
Start Yomi:
  ./scripts/dev.sh            # backend + frontend together, then open http://localhost:5173

Or run each piece manually:
  cd backend && source .venv/bin/activate && uvicorn app.main:app --port 8000
  cd frontend && npm run dev
EOF
