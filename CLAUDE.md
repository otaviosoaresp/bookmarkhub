# BookmarkHub

Self-hosted multi-profile bookmark sync for Chromium.

## Architecture

Three independent components, zero shared state except the `data/` directory:

```
extension/          Chrome extension (Manifest V3)
  background.js     Service worker: bookmark events -> alarm debounce -> native message
  popup.html/js     Setup (profile ID/name/color) + status display
  manifest.json     Permissions: bookmarks, alarms, nativeMessaging, storage

host/               Native messaging host (Python 3)
  bookmarkhub_host.py   Reads Chrome native messaging protocol (4-byte LE length + JSON)
                        Writes bookmarks.json + manifest.json atomically (write-then-rename)
  bookmarkhub_host.json Host manifest template (path + allowed_origins placeholders)
  install.sh            Detects Flatpak/Snap/standard Chromium, registers host

hub/                Static HTML viewer
  index.html        Vanilla HTML/CSS/JS, reads manifest.json + per-profile bookmarks.json
                    Supports both fetch (http server) and inline data (window.__BOOKMARKHUB_DATA__)
  build.py          Inlines JSON data into HTML for file:// or static VPS hosting

data/               Runtime data (gitignored)
  manifest.json     Profile registry (id, name, color, lastExport)
  profiles/{id}/    Per-profile bookmark exports
    bookmarks.json  Full envelope: version, profileId, profileName, exportedAt, tree
```

## Key Design Decisions

- Export via Native Messaging, not File System Access API (FSAA does not work in MV3 service workers)
- chrome.alarms with 30s debounce, not setTimeout (MV3 service workers can be terminated anytime)
- Alarms do not persist across browser restarts. Service worker re-registers listeners at top-level and triggers catch-up export on startup
- Native messaging limit: 64 MB extension->host (bookmarks), 1 MB host->extension (status). Not a concern.
- Python for native host: struct.pack/unpack handles the 4-byte binary protocol natively, json is built-in
- Atomic file writes via tempfile + os.rename for both bookmarks.json and manifest.json
- Snap Chromium does NOT support native messaging (sandbox blocks external process execution). Use Flatpak or .deb.

## Testing

Run host tests:
```sh
python3 -m pytest host/tests/ -v
```

Test expectations:
- When writing new functions, write a corresponding test
- When fixing a bug, write a regression test
- When adding error handling, write a test that triggers the error
- When adding a conditional, write tests for both paths

## Conventions

- No comments in code. Refactor into smaller functions with explicit names instead.
- Python: type hints on all function signatures
- JavaScript: const/let only, never var
- No external dependencies in the hub (vanilla HTML/CSS/JS)
- No external dependencies in the native host (stdlib only)

## Common Tasks

Run the hub locally:
```sh
python3 -m http.server 8080
# open http://localhost:8080/hub/
```

Build standalone hub for VPS:
```sh
cd hub && python3 build.py
```

Re-register native host after moving repo:
```sh
bash host/install.sh
```

Run all tests:
```sh
python3 -m pytest host/tests/ -v
```
