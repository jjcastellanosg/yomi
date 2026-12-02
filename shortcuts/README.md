# System-wide hotkey (Step 5)

Three ways to trigger Yomi on highlighted text from **anywhere** in
macOS. All of them call the local `quick_action.sh`, which POSTs to
`http://localhost:8000/api/quick-action`, copies a clean result to the clipboard,
and shows a notification + floating overlay.

> **Prerequisite:** the backend must be running (`uvicorn app.main:app --port 8000`)
> and Ollama up. Make the script executable once:
> ```bash
> chmod +x shortcuts/quick_action.sh shortcuts/raycast-yomi.sh
> ```

---

## Option A — Apple Shortcut (recommended)

1. Open **Shortcuts.app** → **+** (new shortcut).
2. Add action **Receive** → set it to receive **Text** from **Quick Actions**.
3. Add action **Run Shell Script**:
   - Shell: `/bin/bash`
   - Pass input: **to stdin**
   - Script:
     ```bash
     /Users/YOU/path/to/yomi/shortcuts/quick_action.sh
     ```
     (stdin receives the selected text automatically).
4. Name it **Yomi Quick Action**.
5. Assign a hotkey: in Shortcuts, click the shortcut's **ⓘ** → **Add Keyboard
   Shortcut** (e.g. `⌃⌥L`). It now runs on any highlighted text, system-wide.

> First run will prompt for Accessibility/Automation permission — allow it.

---

## Option B — Automator Quick Action (Services menu)

1. **Automator.app** → **New** → **Quick Action**.
2. "Workflow receives current" → **text** in **any application**.
3. Add **Run Shell Script**; Pass input: **to stdin**; script:
   ```bash
   /Users/YOU/path/to/yomi/shortcuts/quick_action.sh
   ```
4. Save as **Yomi Quick Action**.
5. Bind a key: **System Settings → Keyboard → Keyboard Shortcuts → Services**,
   find *Yomi Quick Action*, and add a shortcut.

---

## Option C — Raycast

1. Copy this folder somewhere stable.
2. **Raycast → Settings → Extensions → Script Commands → Add Script Directory**
   → pick this `shortcuts/` folder.
3. Run **Yomi Quick Action** once, then bind a **Hotkey** to it in Raycast.
   - Leave the argument blank to use the clipboard, or type text inline.

---

## Option D — raw hotkey from any app (`--grab`)

If you use a key-remapper (skhd, Karabiner, BetterTouchTool), bind a key to:

```bash
/Users/YOU/path/to/yomi/shortcuts/quick_action.sh --grab
```

`--grab` sends **⌘C** to copy the current selection, then processes it — no
Shortcut wrapper needed. Requires Accessibility permission for the remapper.

Example **skhd** binding (`~/.config/skhd/skhdrc`):
```
ctrl + alt - l : ~/path/to/yomi/shortcuts/quick_action.sh --grab
```

---

## What you get

- **Clipboard**: a clean, formatted block (translation EN/ES, 2-line summary,
  grammar note, vocabulary list) ready to paste.
- **Notification**: the 2-line summary.
- **Overlay**: a native dialog with the full breakdown.

Override the backend URL with `LW_API_URL` (e.g. `LW_API_URL=http://localhost:9000`).
