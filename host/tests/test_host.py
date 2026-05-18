import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional

import pytest

HOST_SCRIPT: Path = Path(__file__).resolve().parent.parent / "bookmarkhub_host.py"

sys.path.insert(0, str(HOST_SCRIPT.parent))
from bookmarkhub_host import (
    atomic_write_json,
    build_error_response,
    build_success_response,
    create_new_manifest,
    detect_profile_name_mismatch,
    find_profile_index,
    is_obsidian_auto_sync_enabled,
    process_payload,
    read_native_message,
    resolve_obsidian_sync_command,
    update_manifest,
    validate_payload,
    write_native_message,
)


def encode_native_message(data: dict) -> bytes:
    encoded: bytes = json.dumps(data).encode("utf-8")
    return struct.pack("<I", len(encoded)) + encoded


def decode_native_message(raw: bytes) -> dict:
    length: int = struct.unpack("<I", raw[:4])[0]
    return json.loads(raw[4 : 4 + length].decode("utf-8"))


def make_valid_payload(
    profile_id: str = "profile-1",
    profile_name: str = "Default",
    exported_at: str = "2026-03-29T12:00:00Z",
) -> dict:
    return {
        "version": 1,
        "profileId": profile_id,
        "profileName": profile_name,
        "exportedAt": exported_at,
        "tree": [{"title": "Folder", "children": [{"title": "Example", "url": "https://example.com"}]}],
    }


def run_host_process(input_data: bytes, data_dir: str, extra_env: Optional[dict[str, str]] = None) -> bytes:
    env: dict[str, str] = {
        **os.environ,
        "BOOKMARKHUB_DATA": data_dir,
        "BOOKMARKHUB_DISABLE_AUTO_SYNC": "1",
    }
    if extra_env:
        env.update(extra_env)
    result: subprocess.CompletedProcess = subprocess.run(
        [sys.executable, str(HOST_SCRIPT)],
        input=input_data,
        capture_output=True,
        env=env,
        timeout=10,
    )
    return result.stdout


class TestNativeMessageProtocol:
    def test_read_native_message(self) -> None:
        payload: dict = {"key": "value"}
        raw: bytes = encode_native_message(payload)

        import io

        stream: io.BytesIO = io.BytesIO(raw)
        result: dict = read_native_message(stream)
        assert result == payload

    def test_read_native_message_empty_input_raises(self) -> None:
        import io

        stream: io.BytesIO = io.BytesIO(b"")
        with pytest.raises(EOFError):
            read_native_message(stream)

    def test_read_native_message_truncated_body_raises(self) -> None:
        import io

        raw: bytes = struct.pack("<I", 100) + b'{"a":'
        stream: io.BytesIO = io.BytesIO(raw)
        with pytest.raises(EOFError):
            read_native_message(stream)

    def test_write_native_message(self) -> None:
        import io

        stream: io.BytesIO = io.BytesIO()
        message: dict = {"status": "ok"}
        write_native_message(stream, message)

        stream.seek(0)
        result: dict = decode_native_message(stream.read())
        assert result == message


class TestValidation:
    def test_valid_payload_passes(self) -> None:
        validate_payload(make_valid_payload())

    def test_missing_fields_raises(self) -> None:
        with pytest.raises(ValueError, match="Missing required fields"):
            validate_payload({"version": 1})


class TestBookmarksWrite:
    def test_bookmarks_written_correctly(self, tmp_path: Path) -> None:
        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)
        data_dir: str = str(tmp_path)

        output: bytes = run_host_process(raw, data_dir)
        response: dict = decode_native_message(output)

        assert response["status"] == "ok"
        assert response["profileId"] == "profile-1"

        bookmarks_path: Path = tmp_path / "profiles" / "profile-1" / "bookmarks.json"
        assert bookmarks_path.exists()

        written_data: dict = json.loads(bookmarks_path.read_text("utf-8"))
        assert written_data["version"] == 1
        assert written_data["profileId"] == "profile-1"
        assert written_data["profileName"] == "Default"
        assert written_data["tree"] == payload["tree"]


class TestManifest:
    def test_first_export_creates_manifest(self, tmp_path: Path) -> None:
        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)

        output: bytes = run_host_process(raw, str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "ok"

        manifest_path: Path = tmp_path / "manifest.json"
        assert manifest_path.exists()

        manifest: dict = json.loads(manifest_path.read_text("utf-8"))
        assert manifest["version"] == 1
        assert len(manifest["profiles"]) == 1
        assert manifest["profiles"][0]["profileId"] == "profile-1"
        assert manifest["profiles"][0]["profileName"] == "Default"

    def test_second_export_updates_manifest(self, tmp_path: Path) -> None:
        first_payload: dict = make_valid_payload(exported_at="2026-03-29T10:00:00Z")
        run_host_process(encode_native_message(first_payload), str(tmp_path))

        second_payload: dict = make_valid_payload(exported_at="2026-03-29T12:00:00Z")
        output: bytes = run_host_process(encode_native_message(second_payload), str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "ok"

        manifest: dict = json.loads((tmp_path / "manifest.json").read_text("utf-8"))
        assert len(manifest["profiles"]) == 1
        assert manifest["profiles"][0]["lastExportedAt"] == "2026-03-29T12:00:00Z"

    def test_multiple_profiles_in_manifest(self, tmp_path: Path) -> None:
        first: dict = make_valid_payload(profile_id="p1", profile_name="Work")
        run_host_process(encode_native_message(first), str(tmp_path))

        second: dict = make_valid_payload(profile_id="p2", profile_name="Personal")
        run_host_process(encode_native_message(second), str(tmp_path))

        manifest: dict = json.loads((tmp_path / "manifest.json").read_text("utf-8"))
        assert len(manifest["profiles"]) == 2

        profile_ids: list[str] = [p["profileId"] for p in manifest["profiles"]]
        assert "p1" in profile_ids
        assert "p2" in profile_ids

    def test_profile_name_collision_returns_warning(self, tmp_path: Path) -> None:
        first: dict = make_valid_payload(profile_id="p1", profile_name="Original Name")
        run_host_process(encode_native_message(first), str(tmp_path))

        second: dict = make_valid_payload(profile_id="p1", profile_name="Different Name")
        output: bytes = run_host_process(encode_native_message(second), str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "ok"
        assert "warning" in response
        assert "Original Name" in response["warning"]
        assert "Different Name" in response["warning"]


class TestErrorHandling:
    def test_invalid_json_returns_error(self, tmp_path: Path) -> None:
        invalid_body: bytes = b"not valid json at all"
        raw: bytes = struct.pack("<I", len(invalid_body)) + invalid_body

        output: bytes = run_host_process(raw, str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "error"
        assert "Invalid JSON" in response["message"]

    def test_missing_required_fields_returns_error(self, tmp_path: Path) -> None:
        incomplete: dict = {"version": 1}
        raw: bytes = encode_native_message(incomplete)

        output: bytes = run_host_process(raw, str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "error"
        assert "Missing required fields" in response["message"]

    def test_permission_error_handling(self, tmp_path: Path) -> None:
        readonly_dir: Path = tmp_path / "readonly"
        readonly_dir.mkdir()
        os.chmod(str(readonly_dir), 0o444)

        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)

        output: bytes = run_host_process(raw, str(readonly_dir))
        response: dict = decode_native_message(output)

        assert response["status"] == "error"

        os.chmod(str(readonly_dir), 0o755)


class TestAtomicWrite:
    def test_atomic_write_creates_file(self, tmp_path: Path) -> None:
        target: Path = tmp_path / "output.json"
        data: dict = {"key": "value"}

        atomic_write_json(target, data)

        assert target.exists()
        assert json.loads(target.read_text("utf-8")) == data

    def test_atomic_write_no_leftover_temp_files(self, tmp_path: Path) -> None:
        target: Path = tmp_path / "output.json"

        atomic_write_json(target, {"key": "value"})

        temp_files: list[Path] = list(tmp_path.glob(".tmp_*"))
        assert len(temp_files) == 0

    def test_atomic_write_overwrites_existing(self, tmp_path: Path) -> None:
        target: Path = tmp_path / "output.json"
        target.write_text('{"old": true}', encoding="utf-8")

        atomic_write_json(target, {"new": True})

        result: dict = json.loads(target.read_text("utf-8"))
        assert result == {"new": True}


class TestUnitFunctions:
    def test_build_success_response_without_warning(self) -> None:
        response: dict = build_success_response("p1")
        assert response == {"status": "ok", "profileId": "p1"}
        assert "warning" not in response

    def test_build_success_response_with_warning(self) -> None:
        response: dict = build_success_response("p1", warning="name mismatch")
        assert response["warning"] == "name mismatch"

    def test_build_error_response(self) -> None:
        response: dict = build_error_response("something broke")
        assert response == {"status": "error", "message": "something broke"}

    def test_create_new_manifest(self) -> None:
        manifest: dict = create_new_manifest("p1", "Default", "2026-01-01T00:00:00Z")
        assert manifest["version"] == 1
        assert len(manifest["profiles"]) == 1
        assert manifest["profiles"][0]["profileId"] == "p1"

    def test_find_profile_index_found(self) -> None:
        profiles: list[dict] = [{"profileId": "a"}, {"profileId": "b"}]
        assert find_profile_index(profiles, "b") == 1

    def test_find_profile_index_not_found(self) -> None:
        profiles: list[dict] = [{"profileId": "a"}]
        assert find_profile_index(profiles, "z") is None

    def test_detect_name_mismatch_when_different(self) -> None:
        result: Optional[str] = detect_profile_name_mismatch("Old", "New", "p1")
        assert result is not None
        assert "Old" in result
        assert "New" in result

    def test_detect_name_mismatch_when_same(self) -> None:
        result: Optional[str] = detect_profile_name_mismatch("Same", "Same", "p1")
        assert result is None

    def test_update_manifest_creates_new(self, tmp_path: Path) -> None:
        os.environ["BOOKMARKHUB_DATA"] = str(tmp_path)
        warning: Optional[str] = update_manifest(tmp_path, "p1", "Default", "2026-01-01T00:00:00Z")
        assert warning is None
        assert (tmp_path / "manifest.json").exists()

    def test_update_manifest_detects_name_collision(self, tmp_path: Path) -> None:
        update_manifest(tmp_path, "p1", "Original", "2026-01-01T00:00:00Z")
        warning: Optional[str] = update_manifest(tmp_path, "p1", "Changed", "2026-01-02T00:00:00Z")
        assert warning is not None
        assert "Original" in warning


class TestObsidianAutoSync:
    def test_default_config_enables_auto_sync(self) -> None:
        os.environ.pop("BOOKMARKHUB_DISABLE_AUTO_SYNC", None)
        assert is_obsidian_auto_sync_enabled({}) is True

    def test_config_flag_disables_auto_sync(self) -> None:
        os.environ.pop("BOOKMARKHUB_DISABLE_AUTO_SYNC", None)
        assert is_obsidian_auto_sync_enabled({"obsidian_auto_sync": "false"}) is False
        assert is_obsidian_auto_sync_enabled({"obsidian_auto_sync": "0"}) is False
        assert is_obsidian_auto_sync_enabled({"obsidian_auto_sync": "no"}) is False

    def test_config_flag_true_keeps_auto_sync(self) -> None:
        os.environ.pop("BOOKMARKHUB_DISABLE_AUTO_SYNC", None)
        assert is_obsidian_auto_sync_enabled({"obsidian_auto_sync": "true"}) is True

    def test_env_override_disables_auto_sync_when_config_enables(self) -> None:
        os.environ["BOOKMARKHUB_DISABLE_AUTO_SYNC"] = "1"
        try:
            assert is_obsidian_auto_sync_enabled({"obsidian_auto_sync": "true"}) is False
        finally:
            os.environ.pop("BOOKMARKHUB_DISABLE_AUTO_SYNC", None)

    def test_resolve_obsidian_sync_command_uses_env_override(self) -> None:
        os.environ["BOOKMARKHUB_OBSIDIAN_SYNC_CMD"] = "/bin/true"
        try:
            command: Optional[list[str]] = resolve_obsidian_sync_command()
            assert command == ["/bin/true"]
        finally:
            os.environ.pop("BOOKMARKHUB_OBSIDIAN_SYNC_CMD", None)

    def test_host_triggers_obsidian_sync_subprocess(self, tmp_path: Path) -> None:
        marker: Path = tmp_path / "sync-fired.marker"
        fake_script: Path = tmp_path / "fake-sync.sh"
        fake_script.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
        os.chmod(str(fake_script), 0o755)

        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)

        env: dict[str, str] = {
            **os.environ,
            "BOOKMARKHUB_DATA": str(tmp_path),
            "BOOKMARKHUB_OBSIDIAN_SYNC_CMD": str(fake_script),
        }
        env.pop("BOOKMARKHUB_DISABLE_AUTO_SYNC", None)
        subprocess.run(
            [sys.executable, str(HOST_SCRIPT)],
            input=raw,
            capture_output=True,
            env=env,
            timeout=10,
        )

        import time
        deadline: float = time.time() + 3
        while time.time() < deadline and not marker.exists():
            time.sleep(0.05)

        assert marker.exists(), "obsidian sync subprocess did not fire"

    def test_host_skips_sync_when_disabled(self, tmp_path: Path) -> None:
        marker: Path = tmp_path / "sync-fired.marker"
        fake_script: Path = tmp_path / "fake-sync.sh"
        fake_script.write_text(f"#!/bin/sh\ntouch '{marker}'\n", encoding="utf-8")
        os.chmod(str(fake_script), 0o755)

        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)

        env: dict[str, str] = {
            **os.environ,
            "BOOKMARKHUB_DATA": str(tmp_path),
            "BOOKMARKHUB_OBSIDIAN_SYNC_CMD": str(fake_script),
            "BOOKMARKHUB_DISABLE_AUTO_SYNC": "1",
        }
        subprocess.run(
            [sys.executable, str(HOST_SCRIPT)],
            input=raw,
            capture_output=True,
            env=env,
            timeout=10,
        )

        import time
        time.sleep(0.3)
        assert not marker.exists()


class TestEndToEnd:
    def test_full_flow_via_subprocess(self, tmp_path: Path) -> None:
        payload: dict = make_valid_payload()
        raw: bytes = encode_native_message(payload)

        output: bytes = run_host_process(raw, str(tmp_path))
        response: dict = decode_native_message(output)

        assert response["status"] == "ok"
        assert response["profileId"] == "profile-1"

        bookmarks_path: Path = tmp_path / "profiles" / "profile-1" / "bookmarks.json"
        manifest_path: Path = tmp_path / "manifest.json"

        assert bookmarks_path.exists()
        assert manifest_path.exists()

        bookmarks_data: dict = json.loads(bookmarks_path.read_text("utf-8"))
        assert bookmarks_data["tree"][0]["title"] == "Folder"

        manifest: dict = json.loads(manifest_path.read_text("utf-8"))
        assert manifest["version"] == 1
        assert manifest["profiles"][0]["profileId"] == "profile-1"
