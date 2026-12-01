#!/usr/bin/env python3
"""Download, verify, and stage Bionic runtime archives as Android APK assets.

The archives are generated build inputs, not Git-tracked source files. The
resulting APK contains all three payloads under assets/bionic-runtime/.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ASSETS = ROOT / "upstream/winlator/app/app/src/main/assets/bionic-runtime"
MANIFEST_NAME = "manifest.json"
BUFFER_SIZE = 1024 * 1024
MAX_IMAGEFS_BYTES = 2 * 1024 * 1024 * 1024

PACKAGES = [
    {
        "id": "bionic-imagefs",
        "file": "imagefs_bionic.txz",
        "urls": [
            "https://downloads.gamenative.app/imagefs_bionic.txz",
            "https://pub-9fcd5294bd0d4b85a9d73615bf98f3b5.r2.dev/imagefs_bionic.txz",
        ],
        "expected_size": None,
        "expected_sha256": None,
        "magic": bytes.fromhex("fd377a585a00"),
        "max_size": MAX_IMAGEFS_BYTES,
    },
    {
        "id": "proton-arm64ec",
        "file": "DroidDeck-proton-11.0-14.1-arm64ec.wcp",
        "urls": [
            "https://github.com/The412Banner/winlator-contents/releases/download/"
            "bionic-layers-20261129-v19/DroidDeck-proton-11.0-14.1-arm64ec.wcp",
        ],
        "expected_size": 119463787,
        "expected_sha256": "c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5",
        "magic": bytes.fromhex("28b52ffd"),
        "max_size": 119463787,
    },
    {
        "id": "fexcore-2611",
        "file": "FEXCore-2611-ae495b971.wcp",
        "urls": [
            "https://github.com/merkezekre2026/fexcore-wcp/releases/download/"
            "fex-nightly-2611-ae495b971/FEXCore-2611-ae495b971.wcp",
        ],
        "expected_size": 1105496,
        "expected_sha256": "fecfa1e86341185a91d6830371fcbc9f512a40b0fff7f3d8ed1ff0d4d55485e1",
        "magic": bytes.fromhex("fd377a585a00"),
        "max_size": 1105496,
    },
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(BUFFER_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def download_one(package: dict) -> dict:
    APP_ASSETS.mkdir(parents=True, exist_ok=True)
    destination = APP_ASSETS / package["file"]
    temporary = destination.with_suffix(destination.suffix + ".part")

    if destination.is_file():
        current_size = destination.stat().st_size
        current_hash = sha256_file(destination)
        size_ok = package["expected_size"] is None or current_size == package["expected_size"]
        hash_ok = package["expected_sha256"] is None or current_hash == package["expected_sha256"]
        with destination.open("rb") as existing_stream:
            magic_ok = existing_stream.read(len(package["magic"])) == package["magic"]
        if size_ok and hash_ok and magic_ok:
            return {
                "id": package["id"],
                "file": package["file"],
                "size_bytes": current_size,
                "sha256": current_hash,
                "verified_by": "pinned-size-and-sha256" if package["expected_sha256"] else "build-generated-sha256-and-xz-layout-check",
            }
        destination.unlink()

    errors = []
    for url in package["urls"]:
        temporary.unlink(missing_ok=True)
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Winlator-NativeLike-Performance-APK-Build/1.0",
                    "Accept": "application/octet-stream",
                },
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                final_url = response.geturl()
                if not final_url.lower().startswith("https://"):
                    raise RuntimeError("download redirected away from HTTPS")
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > package["max_size"]:
                    raise RuntimeError("download exceeds configured package size limit")
                if package["expected_size"] is not None and content_length:
                    if int(content_length) != package["expected_size"]:
                        raise RuntimeError("published file size differs from pinned size")

                received = 0
                with temporary.open("wb") as output:
                    while True:
                        chunk = response.read(BUFFER_SIZE)
                        if not chunk:
                            break
                        received += len(chunk)
                        if received > package["max_size"]:
                            raise RuntimeError("download exceeds configured package size limit")
                        output.write(chunk)
                    output.flush()
                    os.fsync(output.fileno())

            if received == 0:
                raise RuntimeError("download was empty")
            if package["expected_size"] is not None and received != package["expected_size"]:
                raise RuntimeError("download size differs from pinned size")

            with temporary.open("rb") as stream:
                if stream.read(len(package["magic"])) != package["magic"]:
                    raise RuntimeError("archive compression signature is invalid")

            digest = sha256_file(temporary)
            if package["expected_sha256"] and digest != package["expected_sha256"]:
                raise RuntimeError("SHA-256 does not match pinned package digest")

            temporary.replace(destination)
            return {
                "id": package["id"],
                "file": package["file"],
                "size_bytes": received,
                "sha256": digest,
                "verified_by": "pinned-size-and-sha256" if package["expected_sha256"] else "build-generated-sha256-and-xz-layout-check",
                "source_url": url,
            }
        except Exception as error:  # try the next official/mirror endpoint
            errors.append(f"{url}: {error}")
            temporary.unlink(missing_ok=True)

    raise RuntimeError(
        f"Unable to obtain {package['file']}: " + " | ".join(errors)
    )


def main() -> int:
    if not (ROOT / "upstream/winlator/app/app/build.gradle").is_file():
        print("ERROR: pinned Winlator app is not checked out", file=sys.stderr)
        return 2

    manifest = {
        "schema_version": 1,
        "bundle_id": "winlator-bionic-arm64ec",
        "description": "Bionic ImageFS + Proton ARM64EC 11.0-14.1 + FEXCore 2611",
        "assets": [],
    }
    try:
        for package in PACKAGES:
            entry = download_one(package)
            manifest["assets"].append(entry)
            print(
                f"STAGED {entry['file']} ({entry['size_bytes']:,} bytes) "
                f"sha256={entry['sha256']}"
            )

        total = sum(item["size_bytes"] for item in manifest["assets"])
        manifest["total_payload_bytes"] = total
        output = APP_ASSETS / MANIFEST_NAME
        output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"Embedded Bionic payload total: {total:,} bytes ({total / (1024 ** 2):.1f} MiB)")
        print(f"Manifest: {output}")
        return 0
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
