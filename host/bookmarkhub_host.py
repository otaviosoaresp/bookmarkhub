#!/usr/bin/env python3

import json
import os
import struct
import sys
import tempfile
from pathlib import Path
from typing import Optional


def get_data_directory() -> Path:
    env_path: Optional[str] = os.environ.get("BOOKMARKHUB_DATA")
    if env_path:
        return Path(env_path)
    script_dir: Path = Path(__file__).resolve().parent
    repo_root: Path = script_dir.parent
    return repo_root / "data"


def read_native_message(input_stream: "sys.stdin.buffer") -> dict:
    raw_length: bytes = input_stream.read(4)
    if len(raw_length) < 4:
        raise EOFError("Failed to read message length")
    message_length: int = struct.unpack("<I", raw_length)[0]
    raw_message: bytes = input_stream.read(message_length)
    if len(raw_message) < message_length:
        raise EOFError("Failed to read complete message")
    return json.loads(raw_message.decode("utf-8"))


def write_native_message(output_stream: "sys.stdout.buffer", message: dict) -> None:
    encoded: bytes = json.dumps(message).encode("utf-8")
    output_stream.write(struct.pack("<I", len(encoded)))
    output_stream.write(encoded)
    output_stream.flush()


def build_success_response(profile_id: str, warning: Optional[str] = None) -> dict:
    response: dict = {"status": "ok", "profileId": profile_id}
    if warning is not None:
        response["warning"] = warning
    return response


def build_error_response(message: str) -> dict:
    return {"status": "error", "message": message}


def validate_payload(payload: dict) -> None:
    required_fields: list[str] = ["version", "profileId", "profileName", "exportedAt", "tree"]
    missing: list[str] = [field for field in required_fields if field not in payload]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")


def ensure_profile_directory(data_dir: Path, profile_id: str) -> Path:
    profile_dir: Path = data_dir / "profiles" / profile_id
    profile_dir.mkdir(parents=True, exist_ok=True)
    return profile_dir


def atomic_write_json(file_path: Path, data: dict) -> None:
    parent_dir: Path = file_path.parent
    fd, temp_path_str = tempfile.mkstemp(
        dir=str(parent_dir),
        prefix=".tmp_",
        suffix=".json",
    )
    temp_path: str = temp_path_str
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as temp_file:
            json.dump(data, temp_file, indent=2, ensure_ascii=False)
        os.rename(temp_path, str(file_path))
    except Exception:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
        raise


def build_bookmarks_envelope(payload: dict) -> dict:
    return {
        "version": payload.get("version", 1),
        "profileId": payload["profileId"],
        "profileName": payload["profileName"],
        "exportedAt": payload["exportedAt"],
        "tree": payload["tree"],
    }


def write_bookmarks(profile_dir: Path, payload: dict) -> None:
    bookmarks_path: Path = profile_dir / "bookmarks.json"
    envelope: dict = build_bookmarks_envelope(payload)
    atomic_write_json(bookmarks_path, envelope)


def read_manifest(manifest_path: Path) -> Optional[dict]:
    if not manifest_path.exists():
        return None
    with open(manifest_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_profile_entry(profile_id: str, profile_name: str, exported_at: str, color: Optional[str] = None) -> dict:
    entry: dict = {
        "profileId": profile_id,
        "profileName": profile_name,
        "lastExportedAt": exported_at,
    }
    if color is not None:
        entry["color"] = color
    return entry


def create_new_manifest(profile_id: str, profile_name: str, exported_at: str, color: Optional[str] = None) -> dict:
    return {
        "version": 1,
        "profiles": [build_profile_entry(profile_id, profile_name, exported_at, color)],
    }


def find_profile_index(profiles: list[dict], profile_id: str) -> Optional[int]:
    for index, profile in enumerate(profiles):
        if profile.get("profileId") == profile_id:
            return index
    return None


def detect_profile_name_mismatch(
    existing_name: str, incoming_name: str, profile_id: str
) -> Optional[str]:
    if existing_name != incoming_name:
        return (
            f"Profile ID '{profile_id}' already exists with name '{existing_name}'. "
            f"Received name '{incoming_name}'. Keeping existing name."
        )
    return None


def update_manifest(
    data_dir: Path, profile_id: str, profile_name: str, exported_at: str, color: Optional[str] = None
) -> Optional[str]:
    manifest_path: Path = data_dir / "manifest.json"
    existing_manifest: Optional[dict] = read_manifest(manifest_path)

    if existing_manifest is None:
        new_manifest: dict = create_new_manifest(profile_id, profile_name, exported_at, color)
        atomic_write_json(manifest_path, new_manifest)
        return None

    profiles: list[dict] = existing_manifest.get("profiles", [])
    profile_index: Optional[int] = find_profile_index(profiles, profile_id)
    warning: Optional[str] = None

    if profile_index is not None:
        existing_entry: dict = profiles[profile_index]
        warning = detect_profile_name_mismatch(
            existing_entry.get("profileName", ""), profile_name, profile_id
        )
        existing_entry["lastExportedAt"] = exported_at
        if color is not None:
            existing_entry["color"] = color
    else:
        profiles.append(build_profile_entry(profile_id, profile_name, exported_at, color))

    existing_manifest["profiles"] = profiles
    atomic_write_json(manifest_path, existing_manifest)
    return warning


def process_payload(payload: dict) -> dict:
    validate_payload(payload)

    profile_id: str = payload["profileId"]
    profile_name: str = payload["profileName"]
    exported_at: str = payload["exportedAt"]
    color: Optional[str] = payload.get("profileColor")

    data_dir: Path = get_data_directory()
    profile_dir: Path = ensure_profile_directory(data_dir, profile_id)

    write_bookmarks(profile_dir, payload)
    warning: Optional[str] = update_manifest(data_dir, profile_id, profile_name, exported_at, color)

    return build_success_response(profile_id, warning)


def main() -> None:
    try:
        payload: dict = read_native_message(sys.stdin.buffer)
        response: dict = process_payload(payload)
    except json.JSONDecodeError as exc:
        response = build_error_response(f"Invalid JSON: {exc}")
    except ValueError as exc:
        response = build_error_response(str(exc))
    except EOFError as exc:
        response = build_error_response(str(exc))
    except PermissionError as exc:
        response = build_error_response(f"Permission denied: {exc}")
    except Exception as exc:
        response = build_error_response(f"Unexpected error: {exc}")

    write_native_message(sys.stdout.buffer, response)


if __name__ == "__main__":
    main()
