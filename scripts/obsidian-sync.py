#!/usr/bin/env python3

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


def find_config_file() -> Optional[Path]:
    script_dir: Path = Path(__file__).resolve().parent
    repo_root: Path = script_dir.parent
    config_path: Path = repo_root / "config.yaml"
    if config_path.exists():
        return config_path
    return None


def load_config() -> dict[str, str]:
    config_path: Optional[Path] = find_config_file()
    if config_path is None:
        return {}
    content: str = config_path.read_text("utf-8")
    config: dict[str, str] = {}
    for line in content.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        config[key.strip()] = value.strip()
    return config


def expand_path(raw: str) -> Path:
    return Path(os.path.expanduser(raw)).resolve()


def resolve_data_dir(config: dict[str, str]) -> Path:
    env_path: Optional[str] = os.environ.get("BOOKMARKHUB_DATA")
    if env_path:
        return expand_path(env_path)
    if "data_dir" in config:
        config_path: Path = find_config_file()
        base: Path = config_path.parent if config_path else Path.cwd()
        raw: str = config["data_dir"]
        if raw.startswith("~"):
            return expand_path(raw)
        return (base / raw).resolve()
    return Path(__file__).resolve().parent.parent / "data"


def resolve_obsidian_dir(config: dict[str, str]) -> Path:
    env_path: Optional[str] = os.environ.get("BOOKMARKHUB_OBSIDIAN")
    if env_path:
        return expand_path(env_path)
    if "obsidian_vault" in config:
        return expand_path(config["obsidian_vault"])
    return Path.home() / "Documents" / "Obsidian" / "Pessoal" / "BookmarkHub"


def load_manifest(data_dir: Path) -> dict:
    manifest_path: Path = data_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"No manifest.json found in {data_dir}", file=sys.stderr)
        sys.exit(1)
    return json.loads(manifest_path.read_text("utf-8"))


def load_profile_bookmarks(data_dir: Path, profile_id: str) -> Optional[dict]:
    bookmarks_path: Path = data_dir / "profiles" / profile_id / "bookmarks.json"
    if not bookmarks_path.exists():
        return None
    return json.loads(bookmarks_path.read_text("utf-8"))


def extract_domain(url: str) -> str:
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        return parsed.netloc or url
    except Exception:
        return url


def resolve_title(title: str, url: str) -> str:
    if title.strip():
        return title.strip()
    return extract_domain(url)


def extract_bookmarks_flat(nodes: list, folder_path: str = "") -> list[dict]:
    bookmarks: list[dict] = []
    for node in nodes:
        current_path: str = f"{folder_path}/{node.get('title', '')}" if folder_path else node.get("title", "")
        if "url" in node:
            bookmarks.append({
                "title": resolve_title(node.get("title", ""), node["url"]),
                "url": node["url"],
                "folder": folder_path or "Root",
                "dateAdded": node.get("dateAdded", ""),
            })
        if "children" in node:
            bookmarks.extend(extract_bookmarks_flat(node["children"], current_path))
    return bookmarks


def format_export_time(iso_string: str) -> str:
    try:
        dt: datetime = datetime.fromisoformat(iso_string.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return iso_string


def generate_profile_note(profile: dict, bookmarks_data: Optional[dict]) -> str:
    profile_id: str = profile["profileId"]
    profile_name: str = profile["profileName"]
    color: str = profile.get("color", "#6b7280")
    last_export: str = format_export_time(profile.get("lastExportedAt", ""))

    lines: list[str] = [
        "---",
        f"profile_id: {profile_id}",
        f"profile_name: {profile_name}",
        f"color: \"{color}\"",
        f"last_export: {last_export}",
        "tags: [bookmarkhub]",
        "---",
        "",
    ]

    if bookmarks_data is None:
        lines.append("No bookmarks exported yet.")
        return "\n".join(lines)

    tree: list = bookmarks_data.get("tree", [])
    all_bookmarks: list[dict] = extract_bookmarks_flat(tree)

    lines.append(f"Total: {len(all_bookmarks)} bookmarks")
    lines.append("")

    bookmarks_by_folder: dict[str, list[dict]] = {}
    for bm in all_bookmarks:
        folder: str = bm["folder"]
        if folder not in bookmarks_by_folder:
            bookmarks_by_folder[folder] = []
        bookmarks_by_folder[folder].append(bm)

    for folder, folder_bookmarks in sorted(bookmarks_by_folder.items()):
        lines.append(f"## {folder}")
        lines.append("")
        for bm in folder_bookmarks:
            lines.append(f"- [{bm['title']}]({bm['url']})")
        lines.append("")

    return "\n".join(lines)


def generate_index_note(manifest: dict, profile_counts: dict[str, int]) -> str:
    lines: list[str] = [
        "---",
        "tags: [bookmarkhub, MOC]",
        "---",
        "",
        "Profiles sincronizados via [[https://github.com/otaviosoaresp/bookmarkhub|BookmarkHub]].",
        "",
        "| Profile | Bookmarks | Last Export |",
        "|---------|-----------|-------------|",
    ]

    for profile in manifest.get("profiles", []):
        name: str = profile["profileName"]
        profile_id: str = profile["profileId"]
        count: int = profile_counts.get(profile_id, 0)
        last_export: str = format_export_time(profile.get("lastExportedAt", ""))
        lines.append(f"| [[{name}]] | {count} | {last_export} |")

    lines.append("")
    return "\n".join(lines)


def write_note(obsidian_dir: Path, filename: str, content: str) -> bool:
    filepath: Path = obsidian_dir / filename
    existing: str = filepath.read_text("utf-8") if filepath.exists() else ""
    if existing == content:
        return False
    filepath.write_text(content, "utf-8")
    return True


def main() -> None:
    config: dict[str, str] = load_config()
    data_dir: Path = resolve_data_dir(config)
    obsidian_dir: Path = resolve_obsidian_dir(config)
    obsidian_dir.mkdir(parents=True, exist_ok=True)

    manifest: dict = load_manifest(data_dir)
    profiles: list[dict] = manifest.get("profiles", [])

    if not profiles:
        print("No profiles in manifest.", file=sys.stderr)
        sys.exit(1)

    profile_counts: dict[str, int] = {}
    updated: int = 0

    for profile in profiles:
        profile_id: str = profile["profileId"]
        profile_name: str = profile["profileName"]
        bookmarks_data: Optional[dict] = load_profile_bookmarks(data_dir, profile_id)

        if bookmarks_data:
            tree: list = bookmarks_data.get("tree", [])
            profile_counts[profile_id] = len(extract_bookmarks_flat(tree))
        else:
            profile_counts[profile_id] = 0

        note_content: str = generate_profile_note(profile, bookmarks_data)
        if write_note(obsidian_dir, f"{profile_name}.md", note_content):
            updated += 1
            print(f"  Updated: {profile_name}.md ({profile_counts[profile_id]} bookmarks)")

    index_content: str = generate_index_note(manifest, profile_counts)
    if write_note(obsidian_dir, "BookmarkHub.md", index_content):
        updated += 1
        print("  Updated: BookmarkHub.md (index)")

    total_bookmarks: int = sum(profile_counts.values())
    print(f"Synced {len(profiles)} profiles, {total_bookmarks} bookmarks to {obsidian_dir}")
    if updated == 0:
        print("  (no changes)")


if __name__ == "__main__":
    main()
