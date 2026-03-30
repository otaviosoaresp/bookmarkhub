#!/usr/bin/env python3

import json
import os
import sys
from pathlib import Path


def load_config() -> dict[str, str]:
    repo_root: Path = Path(__file__).resolve().parent.parent
    config_path: Path = repo_root / "config.yaml"
    if not config_path.exists():
        return {}
    config: dict[str, str] = {}
    for line in config_path.read_text("utf-8").strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        config[key.strip()] = value.strip()
    return config


def resolve_data_directory() -> Path:
    env_path: str | None = os.environ.get("BOOKMARKHUB_DATA")
    if env_path:
        return Path(os.path.expanduser(env_path)).resolve()
    config: dict[str, str] = load_config()
    if "data_dir" in config:
        raw: str = config["data_dir"]
        if raw.startswith("~"):
            return Path(os.path.expanduser(raw)).resolve()
        repo_root: Path = Path(__file__).resolve().parent.parent
        return (repo_root / raw).resolve()
    return Path(__file__).resolve().parent.parent / "data"


def read_manifest(data_dir: Path) -> dict:
    manifest_path: Path = data_dir / "manifest.json"
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)


def read_profile_bookmarks(data_dir: Path, profile_id: str) -> dict | None:
    bookmarks_path: Path = data_dir / "profiles" / profile_id / "bookmarks.json"
    if not bookmarks_path.exists():
        print(f"Warning: bookmarks.json not found for profile '{profile_id}'", file=sys.stderr)
        return None
    with open(bookmarks_path, "r", encoding="utf-8") as f:
        return json.load(f)


def count_bookmarks_in_tree(nodes: list) -> int:
    count: int = 0
    for node in nodes:
        if isinstance(node, dict):
            if node.get("url"):
                count += 1
            if node.get("children"):
                count += count_bookmarks_in_tree(node["children"])
    return count


def count_profile_bookmarks(bookmarks_data: dict | list) -> int:
    if isinstance(bookmarks_data, list):
        return count_bookmarks_in_tree(bookmarks_data)
    if isinstance(bookmarks_data, dict) and "tree" in bookmarks_data:
        return count_bookmarks_in_tree(bookmarks_data["tree"])
    if isinstance(bookmarks_data, dict):
        return count_bookmarks_in_tree([bookmarks_data])
    return 0


def build_inline_data(manifest: dict, data_dir: Path) -> tuple[str, int, int]:
    profile_bookmarks: dict = {}
    loaded_count: int = 0
    total_bookmarks: int = 0

    for profile in manifest.get("profiles", []):
        profile_id: str = profile["profileId"]
        bookmarks: dict | None = read_profile_bookmarks(data_dir, profile_id)
        if bookmarks is None:
            continue
        profile_bookmarks[profile_id] = bookmarks
        loaded_count += 1
        total_bookmarks += count_profile_bookmarks(bookmarks)

    inline_data: dict = {
        "manifest": manifest,
        "profileBookmarks": profile_bookmarks,
    }

    json_str: str = json.dumps(inline_data, ensure_ascii=False)
    script_tag: str = f"<script>window.__BOOKMARKHUB_DATA__ = {json_str};</script>"
    return script_tag, loaded_count, total_bookmarks


def read_template() -> str:
    template_path: Path = Path(__file__).resolve().parent / "index.html"
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def inject_inline_data(template: str, script_tag: str) -> str:
    return template.replace("<!-- __INLINE_DATA__ -->", script_tag)


def write_output(content: str) -> Path:
    output_path: Path = Path(__file__).resolve().parent / "index-built.html"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    return output_path


def main() -> None:
    data_dir: Path = resolve_data_directory()
    manifest: dict = read_manifest(data_dir)
    script_tag, profile_count, bookmark_count = build_inline_data(manifest, data_dir)
    template: str = read_template()
    output: str = inject_inline_data(template, script_tag)
    output_path: Path = write_output(output)
    print(f"Built {output_path.name} with {profile_count} profiles, {bookmark_count} total bookmarks")


if __name__ == "__main__":
    main()
