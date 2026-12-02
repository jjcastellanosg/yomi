#!/usr/bin/env bash
# Raycast Script Command — Yomi quick action.
#
# @raycast.schemaVersion 1
# @raycast.title Yomi Quick Action
# @raycast.mode compact
# @raycast.packageName Yomi
# @raycast.icon 🌐
# @raycast.argument1 { "type": "text", "placeholder": "text (blank = clipboard)", "optional": true }
#
# Documentation:
# @raycast.description Translate + summarize + extract vocabulary, locally.
# @raycast.author yomi
#
# Setup: Raycast → Extensions → Script Commands → add this folder.
# Then bind a hotkey to "Yomi Quick Action". Leave the argument blank to use
# the current clipboard, or pass text directly.

set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${1:-}" ]]; then
  "$DIR/quick_action.sh" "$1"
else
  # No argument → operate on the current clipboard.
  "$DIR/quick_action.sh"
fi
