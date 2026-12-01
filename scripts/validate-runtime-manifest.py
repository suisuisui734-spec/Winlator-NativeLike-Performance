#!/usr/bin/env python3
"""Validate the disabled example manifest or a complete external Wine 11 bundle."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "config" / "wine11-bundle-manifest.example.json"
REQUIRED_GUESTS = {"x86_64", "i386"}
REQUIRED_FILES = {"bin/wine"}
REQUIRED_DIRS = {
    "lib/wine/x86_64-unix",
    "lib/wine/x86_64-windows",
    "lib/wine/i386-windows",
}

def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--require-ready", action="store_true",
        help="require an actual archive, verified SHA-256, and expected Wine directory layout"
    )
    args = parser.parse_args()

    manifest_path = args.manifest.resolve()
    if not manifest_path.is_file():
        fail(f"Manifest not found: {manifest_path}")

    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"Unable to read manifest: {exc}")

    errors = []
    if data.get("schema") != 1:
        errors.append("schema must equal 1")
    if not data.get("runtime_id"):
        errors.append("runtime_id missing")
    if data.get("runtime_version") != "11.0":
        errors.append("runtime_version must be 11.0")
    if data.get("host_abi") != "x86_64-linux-gnu":
        errors.append("host_abi must be x86_64-linux-gnu (Wine host is run by Box64)")
    if data.get("device_abi") != "arm64-v8a":
        errors.append("device_abi must be arm64-v8a")
    if data.get("execution_layer") != "box64":
        errors.append("execution_layer must be box64")
    guests = set(data.get("guest_architectures", []))
    if not REQUIRED_GUESTS.issubset(guests):
        errors.append("guest_architectures must include x86_64 and i386")
    if "arm64ec" in guests:
        errors.append("ARM64EC must not be part of this Box64 runtime")
    if data.get("compression") not in (None, "zstd"):
        errors.append("compression must be zstd")
    if data.get("bundle_state") not in ("payload-not-included", "ready"):
        errors.append("bundle_state must be payload-not-included or ready")

    if errors:
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        raise SystemExit(1)

    if data.get("bundle_state") == "payload-not-included":
        if args.require_ready:
            fail("Manifest is disabled: Wine 11 payload has not been built")
        print("Manifest template checks passed; runtime payload remains external.")
        return

    if not args.require_ready:
        print("Manifest metadata checks passed. Use --require-ready to verify the payload.")
        return

    archive_name = data.get("archive", "")
    if archive_name != "wine11-runtime.tzst":
        fail(f"Unexpected archive name in manifest: {archive_name}")
    archive_path = manifest_path.parent / archive_name
    if not archive_path.is_file() or archive_path.stat().st_size == 0:
        fail(f"Ready manifest has no runtime archive: {archive_path}")

    expected_size = data.get("archive_size_bytes")
    if expected_size != archive_path.stat().st_size:
        fail("Runtime archive size does not match manifest")
    expected_hash = str(data.get("sha256", "")).lower()
    if len(expected_hash) != 64 or any(c not in "0123456789abcdef" for c in expected_hash):
        fail("Ready manifest SHA-256 is missing or invalid")
    actual_hash = sha256_file(archive_path)
    if actual_hash != expected_hash:
        fail(f"Runtime SHA-256 mismatch: expected {expected_hash}, got {actual_hash}")

    try:
        listing = subprocess.run(
            ["tar", "--zstd", "-tf", str(archive_path)],
            check=True, capture_output=True, text=True
        ).stdout.splitlines()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        fail(f"Runtime archive is not a readable Zstandard tar: {exc}")

    entries = {entry.removeprefix("./").rstrip("/") for entry in listing}
    for required in REQUIRED_FILES:
        if required not in entries:
            fail(f"Runtime archive is missing {required}")
    for directory in REQUIRED_DIRS:
        if not any(entry == directory or entry.startswith(directory + "/") for entry in entries):
            fail(f"Runtime archive is missing {directory}")

    print(f"Wine 11 runtime is ready. SHA-256 verified: {actual_hash}")
    print(f"Verified external archive: {archive_path} ({archive_path.stat().st_size} bytes)")

if __name__ == "__main__":
    main()
