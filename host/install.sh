#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
MANIFEST_NAME="bookmarkhub_host.json"
detect_native_messaging_dir() {
    local flatpak_dir="$HOME/.var/app/org.chromium.Chromium/config/chromium/NativeMessagingHosts"
    local snap_dir="$HOME/snap/chromium/common/chromium/NativeMessagingHosts"
    local standard_dir="$HOME/.config/chromium/NativeMessagingHosts"

    if [ -d "$HOME/.var/app/org.chromium.Chromium" ]; then
        echo "$flatpak_dir"
    elif [ -d "$HOME/snap/chromium" ]; then
        echo "$snap_dir"
    else
        echo "$standard_dir"
    fi
}

NATIVE_MESSAGING_DIR="$(detect_native_messaging_dir)"

create_native_messaging_directory() {
    mkdir -p "$NATIVE_MESSAGING_DIR"
    echo "Using $NATIVE_MESSAGING_DIR"
}

copy_and_patch_manifest() {
    local extension_id="$1"
    local dest="$NATIVE_MESSAGING_DIR/$MANIFEST_NAME"

    cp "$SCRIPT_DIR/$MANIFEST_NAME" "$dest"
    sed -i "s|/PLACEHOLDER|$REPO_DIR|g" "$dest"
    sed -i "s|EXTENSION_ID|$extension_id|g" "$dest"
    echo "Installed manifest to $dest"
}

make_host_executable() {
    chmod +x "$SCRIPT_DIR/bookmarkhub_host.py"
    echo "Made bookmarkhub_host.py executable"
}

create_data_directory() {
    mkdir -p "$REPO_DIR/data/profiles"
    echo "Created data directory at $REPO_DIR/data/profiles"
}

prompt_extension_id() {
    read -rp "Enter your Chrome extension ID (from chrome://extensions): " extension_id
    if [ -z "$extension_id" ]; then
        echo "Error: Extension ID cannot be empty"
        exit 1
    fi
    echo "$extension_id"
}

main() {
    echo "Installing BookmarkHub native messaging host..."
    echo ""

    create_native_messaging_directory
    make_host_executable
    create_data_directory

    local extension_id
    extension_id="$(prompt_extension_id)"

    copy_and_patch_manifest "$extension_id"

    echo ""
    echo "Installation complete."
    echo "Native messaging host is ready for extension: $extension_id"
}

main
