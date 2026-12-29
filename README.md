# VRCRewind

Local-first VRChat log analyzer, activity dashboard, and interactive Rewind generator for Windows.

VRCRewind parses local VRChat log files to build a private history of avatars, worlds, players met (including rename history), and moderation interactions. It provides a local desktop dashboard and a slide-by-slide **Rewind** summary in English and French. All parsing, storage, and report generation run locally with no account or mandatory background process.

## Screenshots

| Dashboard | Interactive Rewind |
| --- | --- |
| ![VRCRewind Dashboard](assets/dashboard.png) | ![VRCRewind Interactive Rewind](assets/rewind.png) |

## Features

- **100% Manual Mode (`Scan logs`)** — Open `VRCRewind_UI.exe` after VRChat sessions without running a background tracker. Recent local logs are caught up automatically on startup, and the toolbar **Scan logs** (`Analyser les logs`) button triggers incremental parsing on demand.
- **Optional Real-Time Tracker (`VRCRewind_Tracker.exe`)** — Runs silently without a console window (`console=False`) with a Windows **System Tray** icon (`tray_tracker.py`, `vrcrewind.ico`). Starts automatic continuous log monitoring immediately on launch, idles when `VRChat.exe` is closed, and shares the same deduplicated JSON history (with inter-process locking) as manual scans. Left/double-click restores or opens the UI; right-click opens a localized FR/EN menu (**Show** / **Afficher**, **Catch up logs** / **Rattraper les logs** for on-demand catch-up with live feedback, **Quit** / **Quitter**).
- **Dashboard & Interactive Rewind (EN / FR)** — Displays KPI cards, Top-N rankings, estimated duration per avatar/world/player, player rename history (`prev: ...`), period filters, an optional annual unlock window (`12-26` to `01-02` by default), and a 5-tier finale verdict (`storm` / 3 calm tiers with `mode="none"` and no animation / `fireworks`).
- **PNG Export & Portable Snapshot Sharing (100% Local)** — Renders summary cards or active slides via zero-dependency Canvas 2D with optional player name masking, short filenames (`recap_vrcrewind_{period}.png`, `{slide}_vrcrewind_{period}.png`), default save to the user's **Downloads** folder (controlled fallback to `exports/`), **Choose path…** (`showSaveFilePicker`), and **Open folder**. Also exports sanitized `vrcrewind.snapshot.v1` JSON files readable offline in the local viewer (`rewind_viewer.html`).
- **Friends Filtering (3 Sources)** — Filter player statistics to friends (`Friends only`) using:
  1. Manual favorites toggled directly on player rows (`noms_amis.json`).
  2. Read-only VRCX SQLite import from `%AppData%\VRCX\VRCX.sqlite3` or a user-selected `.sqlite3` file.
  3. Optional on-demand VRChat API sync (supports TOTP, Email OTP, and backup OTP) kept strictly in memory and logged out immediately after completion.
- **SteamVR Auto-Launch** — Toolbar toggle to register or unregister `VRCRewind_Tracker.exe` in SteamVR via `vrcrewind.vrmanifest`.
- **Passive Update Check** — Single non-blocking `GET` request to GitHub Releases on UI startup (3-second timeout, silent offline failure, opt-out via `"check_updates": false`).

## Quick Start (Windows)

### 1. Installation

1. Download `VRCRewind-v1.0.2-win64.zip` (or the latest release archive) from the [GitHub Releases](https://github.com/Zenod-Off/VRCRewind/releases) page.
2. Extract all files into a dedicated directory (e.g. `C:\Apps\VRCRewind`).
   Do not run the executables directly from inside the ZIP archive: VRCRewind stores its JSON history, configuration, and generated reports next to the binaries.

### 2. Usage

- **Manual Mode (no background process)**
  1. Run `VRCRewind_UI.exe` after your VRChat sessions. Recent logs are imported on launch.
  2. Click **Scan logs** in the toolbar at any time to parse new log entries.
  3. Scan periodically so sessions are captured before VRChat rotates older `output_log_*.txt` files.
- **Real-Time Mode (optional)**
  1. Run `VRCRewind_Tracker.exe` alongside VRChat, or enable **SteamVR Auto-launch** in the dashboard toolbar.
  2. Open `VRCRewind_UI.exe` whenever you want to inspect the dashboard or Rewind.

### Runtime Notes

- `VRCRewind_UI.exe` binds an HTTP server strictly to `127.0.0.1:8765` and opens a native window via `pywebview` (falling back to the default browser if WebView is unavailable).
- Because the release binaries are unsigned, Windows SmartScreen may display a prompt on first launch (**More info -> Run anyway**). You can also compile the executables from source below.

## Privacy Model (Local-First)

- **Log source:** Reads `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\output_log_*.txt` locally.
- **Local storage:** History (`historique_*.json`), labels/friends (`noms_*.json`), configuration (`config.json`), and reports (`rewind_rapport.html`, `rewind_interactif.html`, `rewind_viewer.html`, `rewind_rapport.txt`) are written solely to the local application directory. PNG exports default to your Downloads folder (with fallback to `exports/`).
- **No telemetry:** No analytics, crash reporting, or user data uploads.
- **Read-only VRCX import:** Opens SQLite with `mode=ro` and `PRAGMA query_only = ON` (copying to a temporary read-only file if the database is locked by VRCX).
- **Network activity (limited to two optional requests):**
  1. **GitHub Releases version check (enabled by default, opt-out):** Single `GET` to `https://api.github.com/repos/Zenod-Off/VRCRewind/releases/latest` at UI startup. Set `"check_updates": false` in `config.json` to disable.
  2. **VRChat API friends sync (opt-in, manual trigger only):** Queries `api.vrchat.cloud` only when submitted from the friends sync modal. Credentials, 2FA codes, and auth cookies remain strictly in RAM, are never written to disk or logged, and the session is logged out immediately after fetching the friends list.

## Configuration (`config.json`)

Created automatically next to the executables on first run. Most fields can be edited from the dashboard toolbar or directly in JSON:

```json
{
  "langue": "en",
  "periode": null,
  "top_n": 5,
  "amis_uniquement": false,
  "ouvrir_navigateur": true,
  "check_updates": true,
  "rewind_force_unlock": false,
  "intervalle_scan_sec": 1.0,
  "suivre_processus_vrchat": true,
  "modules": {
    "avatars": true,
    "mondes": true,
    "joueurs": true,
    "interactions": true
  },
  "export": {
    "txt": true,
    "html": true
  },
  "rewind_interactif": {
    "date_declenchement": "2026-12-31",
    "debloquer_manuellement": false,
    "fenetre_active": true,
    "fenetre_debut": "12-26",
    "fenetre_fin": "01-02"
  }
}
```

| Key | Description |
| --- | --- |
| `langue` | UI language (`"en"` or `"fr"`). |
| `periode` | Period prefix filter (e.g. `"2026"`, `"2026-12"`, or `null` for full history). |
| `top_n` | Maximum number of rows per ranking (default `5`). |
| `amis_uniquement` | Restricts Players and Interactions sections to entries present in `noms_amis.json`. |
| `check_updates` | Enables (`true`) or disables (`false`) the passive GitHub Releases check on UI startup. |
| `rewind_force_unlock` | Forces Rewind access outside the calendar window for testing (default `false`). |
| `intervalle_scan_sec` | Log polling interval in seconds for `VRCRewind_Tracker.exe` (default `1.0`). |
| `suivre_processus_vrchat` | Puts `VRCRewind_Tracker.exe` into low-frequency wait mode while `VRChat.exe` is not running. |
| `modules` | Enables or disables `avatars`, `mondes`, `joueurs`, and `interactions`. |
| `export` | Controls generation of `rewind_rapport.txt` (`txt`) and HTML files (`html`). |
| `rewind_interactif` | Configures the annual Rewind calendar window (`fenetre_active`, `fenetre_debut` `"12-26"`, `fenetre_fin` `"01-02"`). |

## Building from Source

### Prerequisites

- Windows 10 / 11 (64-bit)
- Python 3.10+ (tested on Python 3.13)
- Required packages for the native desktop window and PyInstaller packaging:

```powershell
py -m pip install pywebview pyinstaller
```

### Run from Source

```powershell
# Local dashboard and HTTP server (includes on-demand Scan logs)
py serveur_ui.py

# Optional real-time log tracker
py vrc_tracker.py

# Regenerate static reports from existing JSON history
py rewind.py

# Regenerate vrcrewind.ico (standard library only)
py generer_icone.py
```

### Build Executables (PyInstaller + `.spec`)

```powershell
py -m PyInstaller --clean --noconfirm VRCRewind_UI.spec
py -m PyInstaller --clean --noconfirm VRCRewind_Tracker.spec
```

Outputs:

- `dist\VRCRewind_UI.exe`
- `dist\VRCRewind_Tracker.exe`

## Disclaimer

VRCRewind is an independent open-source project and is not affiliated with, endorsed by, sponsored by, or officially connected to VRChat Inc. VRChat and related trademarks belong to VRChat Inc.

The optional VRChat API friends synchronization uses VRChat's undocumented web API solely to read your own friends list at your explicit request. If you prefer not to use the API, manual favorites and read-only VRCX import require no VRChat credentials.
