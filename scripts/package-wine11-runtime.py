#!/usr/bin/env python3
"""Create the external Wine 11 import package; this package is not embedded in the APK."""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

EXPECTED_COMMIT = "db11d0fe6a169c457e23d007e20404643d067aa8"
ARCHIVE_NAME = "wine11-runtime.tzst"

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
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if not args.manifest.is_file() or not args.archive.is_file():
        fail("Manifest or runtime archive is missing")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    archive_size = args.archive.stat().st_size
    archive_hash = sha256_file(args.archive)

    if manifest.get("bundle_state") != "ready":
        fail("Wine 11 manifest is not marked ready")
    if manifest.get("runtime_version") != "11.0" or manifest.get("source_commit") != EXPECTED_COMMIT:
        fail("Runtime manifest does not match pinned Wine 11.0 source")
    if manifest.get("archive") != ARCHIVE_NAME:
        fail(f"Manifest archive must be {ARCHIVE_NAME}")
    if manifest.get("archive_size_bytes") != archive_size:
        fail("Manifest archive_size_bytes does not match the runtime archive")
    if manifest.get("sha256", "").lower() != archive_hash:
        fail("Runtime archive SHA-256 does not match the manifest")
    if manifest.get("host_abi") != "x86_64-linux-gnu" or manifest.get("device_abi") != "arm64-v8a":
        fail("Unexpected runtime ABI metadata")
    if manifest.get("execution_layer") != "box64" or manifest.get("compression") != "zstd":
        fail("Unexpected runtime execution or compression metadata")
    guests = set(manifest.get("guest_architectures", []))
    if not {"x86_64", "i386"}.issubset(guests) or "arm64ec" in guests:
        fail("Runtime guest architecture metadata is invalid")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.unlink(missing_ok=True)
    # The inner .tzst file is already compressed. ZIP_STORED avoids trying to
    # recompress it and keeps the package close to the runtime archive size.
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as package:
        package.write(args.manifest, "manifest.json", compress_type=zipfile.ZIP_STORED)
        package.write(args.archive, ARCHIVE_NAME, compress_type=zipfile.ZIP_STORED)

    with zipfile.ZipFile(args.output, "r") as package:
        names = package.namelist()
        if names != ["manifest.json", ARCHIVE_NAME]:
            fail(f"Unexpected import package entries: {names}")
        if package.testzip() is not None:
            fail("Import package ZIP integrity check failed")

    print(f"Created manual Wine 11 import package: {args.output}")
    print(f"Runtime SHA-256: {archive_hash}")
    print(f"Runtime archive bytes: {archive_size}")
    print(f"Package bytes: {args.output.stat().st_size}")

if __name__ == "__main__":
    main()
