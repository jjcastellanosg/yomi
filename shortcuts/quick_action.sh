#!/usr/bin/env bash
# Yomi — system-wide quick action.
#
# Grabs text (from an argument, stdin, the current selection, or the clipboard),
# POSTs it to the local /api/quick-action endpoint, copies a clean result to the
# clipboard, and shows a native macOS notification + floating overlay dialog.
#
# Usage:
#   ./quick_action.sh "some text"      # explicit text
#   echo "some text" | ./quick_action.sh
#   ./quick_action.sh --grab           # copy current selection (Cmd+C) then run
#   ./quick_action.sh                  # fall back to current clipboard
#
# Wire it to a global hotkey via an Apple Shortcut, Automator Quick Action, or
# Raycast (see shortcuts/README.md). `--grab` makes it work from ANY app.

set -euo pipefail

API_URL="${LW_API_URL:-http://localhost:8000}"
ENDPOINT="${API_URL}/api/quick-action"

notify() { osascript -e "display notification \"$2\" with title \"Yomi\" subtitle \"$1\"" >/dev/null 2>&1 || true; }
fail()   { notify "Error" "$1"; echo "Error: $1" >&2; exit 1; }

# --- 1. Acquire input text --------------------------------------------------
TEXT=""
if [[ "${1:-}" == "--grab" ]]; then
  # Copy the current selection from the frontmost app, then read the clipboard.
  osascript -e 'tell application "System Events" to keystroke "c" using command down' >/dev/null 2>&1 || true
  sleep 0.2
  TEXT="$(pbpaste)"
elif [[ -n "${1:-}" ]]; then
  TEXT="$*"
elif [[ ! -t 0 ]]; then
  TEXT="$(cat)"
fi
# Fall back to clipboard if still empty.
[[ -z "${TEXT//[[:space:]]/}" ]] && TEXT="$(pbpaste || true)"
[[ -z "${TEXT//[[:space:]]/}" ]] && fail "No text selected or on the clipboard."

# --- 2. Call the local API --------------------------------------------------
# Build the JSON body safely with python3 (handles quotes/newlines/unicode).
BODY="$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1]}))' "$TEXT")"

RESPONSE="$(curl -sS --max-time 150 -X POST "$ENDPOINT" \
  -H 'Content-Type: application/json' \
  --data-binary "$BODY" 2>/dev/null)" || fail "Cannot reach backend at $API_URL."
[[ -z "$RESPONSE" ]] && fail "Empty response — is Ollama running?"

# --- 3. Format result + copy to clipboard -----------------------------------
# Produces two things on stdout: a clipboard block, then a NUL, then a short
# notification body. python3 does the parsing/formatting.
FORMATTED="$(python3 - "$RESPONSE" <<'PY'
import json, sys
try:
    d = json.loads(sys.argv[1])
except Exception:
    # Backend returned an error payload (FastAPI {"detail": "..."}).
    try:
        msg = json.loads(sys.argv[1]).get("detail", "Unexpected response.")
    except Exception:
        msg = "Unexpected response."
    sys.stdout.write("\x00" + msg)
    sys.exit(0)

lang = (d.get("detected_language") or "??").upper()
src = d.get("source_text", "")
lines = [
    f"[{lang}] {src}",
    "",
    f"EN: {d.get('translation_en','')}",
    f"ES: {d.get('translation_es','')}",
    "",
    f"Summary: {d.get('summary','')}",
    f"Grammar: {d.get('grammar_note','')}",
]
vocab = d.get("vocabulary") or []
if vocab:
    lines.append("")
    lines.append("Vocabulary:")
    for v in vocab:
        reading = f" ({v.get('reading')})" if v.get("reading") else ""
        lines.append(f"  • {v.get('term','')}{reading} — {v.get('meaning_en','')} / {v.get('meaning_es','')}")

clipboard = "\n".join(lines)
notif = (d.get("summary") or d.get("translation_en") or "Done")[:180]
sys.stdout.write(clipboard + "\x00" + notif)
PY
)"

CLIP="${FORMATTED%%$'\x00'*}"
NOTE="${FORMATTED#*$'\x00'}"

# If the clip portion is empty, it was an error payload (clip before NUL empty).
if [[ -z "$CLIP" ]]; then
  fail "$NOTE"
fi

printf '%s' "$CLIP" | pbcopy
notify "Copied to clipboard" "$NOTE"

# --- 4. Floating overlay (native dialog) ------------------------------------
# Cap length so the dialog stays readable; full result is on the clipboard.
OVERLAY="$CLIP"
if [[ "${#OVERLAY}" -gt 1200 ]]; then
  OVERLAY="${OVERLAY:0:1200}…"
fi
# Pass the text as an argv so AppleScript quotes it safely (no bash 4 needed).
osascript - "$OVERLAY" <<'OSA' >/dev/null 2>&1 || true
on run argv
  display dialog (item 1 of argv) with title "Yomi" buttons {"Close"} default button 1 with icon note
end run
OSA

printf '%s\n' "$CLIP"
