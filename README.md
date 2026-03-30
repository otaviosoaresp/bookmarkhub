# BookmarkHub

Self-hosted multi-profile bookmark sync for Chromium.

## Architecture

```
+-----------+     +-------------+     +--------+     +----------+
| Chromium  | --> | Native Host | --> | data/  | <-- | Hub HTML |
| Extension |     | (Python)    |     | folder |     | (viewer) |
+-----------+     +-------------+     +--------+     +----------+

Extension exports bookmarks via native messaging.
Native host writes JSON to data/profiles/{id}/.
Hub reads the data directory and renders all profiles.
```

## Prerequisites

- Python 3
- Chromium-based browser (Chrome, Chromium, Brave, Edge, etc.)

## Installation

1. Clone the repository:

```sh
git clone <repo-url> bookmarkhub
cd bookmarkhub
```

2. Load the extension in each Chromium profile you want to sync:

   - Open `chrome://extensions`
   - Enable "Developer mode"
   - Click "Load unpacked" and select the `extension/` directory

3. Register the native messaging host:

```sh
./host/install.sh
```

4. Configure each profile in the extension popup:

   - Click the BookmarkHub extension icon
   - Set a unique profile ID (e.g., `work`, `personal`)
   - Set a display name
   - Choose a color

5. Bookmarks auto-export on any change to `data/profiles/{id}/bookmarks.json`.

## Viewing the Hub

### Local (HTTP server)

```sh
cd bookmarkhub
python3 -m http.server 8080
```

Open `http://localhost:8080/hub/` in your browser.

### Local (file://)

Build a self-contained HTML file with inline data:

```sh
python3 hub/build.py
```

Open `hub/index-built.html` directly in your browser.

### VPS deployment

Build and deploy the self-contained file:

```sh
python3 hub/build.py
scp hub/index-built.html yourserver:/var/www/html/bookmarks.html
```

## Removing a Profile

1. Uninstall the BookmarkHub extension from that Chromium profile.
2. Delete the profile data directory:

```sh
rm -rf data/profiles/{id}
```

3. Edit `data/manifest.json` and remove the profile entry from the `profiles` array.

## Replication to VPS

### rsync (one-shot sync)

```sh
rsync -avz data/ yourserver:/path/to/bookmarkhub/data/
```

### syncthing (continuous sync)

Share the `data/` directory between your local machine and VPS using Syncthing. Point both instances at the same folder ID. The hub on the VPS will pick up changes automatically when served via HTTP.
