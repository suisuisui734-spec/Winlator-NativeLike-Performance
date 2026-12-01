#!/usr/bin/env python3
"""Validate the Wine 11 archive layout and activate its external import manifest."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

WINE_VERSION = "11.0"
WINE_COMMIT = "db11d0fe6a169c457e23d007e20404643d067aa8"
REQUIRED_FILES = ("bin/wine", "lib/wine/x86_64-unix/ntdll.so")
REQUIRED_DIRS = (
    "lib/wine/x86_64-windows",
    "lib/wine/i386-windows",
    "lib/wine/x86_64-unix",
)

def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()

    if not args.archive.is_file() or args.archive.stat().st_size == 0:
        fail(f"Runtime archive is missing or empty: {args.archive}")

    try:
        listing = subprocess.run(
            ["tar", "--zstd", "-tf", str(args.archive)],
            check=True, capture_output=True, text=True
        ).stdout.splitlines()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        fail(f"Cannot read Zstandard tar archive: {exc}")

    names = {item.removeprefix("./").rstrip("/") for item in listing}
    for name in REQUIRED_FILES:
        if name not in names:
            fail(f"Required archive file is missing: {name}")
    for directory in REQUIRED_DIRS:
        if not any(name == directory or name.startswith(directory + "/") for name in names):
            fail(f"Required Wine architecture directory is missing: {directory}")

    digest_builder = hashlib.sha256()
    with args.archive.open("rb") as archive_stream:
        for chunk in iter(lambda: archive_stream.read(1024 * 1024), b""):
            digest_builder.update(chunk)
    digest = digest_builder.hexdigest()

    data = json.loads(args.manifest.read_text(encoding="utf-8"))
    if data.get("compression") != "zstd":
        fail("Manifest compression must be zstd")
    if data.get("host_abi") != "x86_64-linux-gnu":
        fail("Wine host ABI must be x86_64-linux-gnu for Box64")
    if data.get("device_abi") != "arm64-v8a":
        fail("Target Android device ABI must be arm64-v8a")
    if data.get("execution_layer") != "box64":
        fail("execution_layer must be box64")
    if data.get("runtime_version") != WINE_VERSION:
        fail("Manifest runtime_version must match the pinned Wine source")
    if data.get("source_commit") != WINE_COMMIT:
        fail("Manifest source_commit does not match the pinned Wine source")
    guests = set(data.get("guest_architectures", []))
    if not {"x86_64", "i386"}.issubset(guests):
        fail("Manifest must declare x86_64 and i386 Windows guest support")
    if "arm64ec" in guests:
        fail("ARM64EC must not be included in this Box64 runtime")

    data["archive"] = args.archive.name
    data["archive_size_bytes"] = args.archive.stat().st_size
    data["sha256"] = digest
    data["bundle_state"] = "ready"
    args.manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Wine {WINE_VERSION} bundle validated; SHA-256: {digest}")
    print(f"Archive: {args.archive} ({args.archive.stat().st_size} bytes)")

if __name__ == "__main__":
    main()
