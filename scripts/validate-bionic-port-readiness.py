#!/usr/bin/env python3
"""Audit Official Winlator integration points before the Bionic/FEXCore port.

This is intentionally a readiness audit, not a claim that Bionic/FEXCore works.
It verifies the pinned Official source and reports the integration points that
still need implementation. It never reads or imports the Pipetto source tree.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "upstream" / "winlator"
APP = UPSTREAM / "app"
JAVA = APP / "app/src/main/java/com/winlator"
STATUS = ROOT / "porting/bionic-fexcore-status.json"


def fail(message: str) -> None:
    raise SystemExit("ERROR: " + message)


def read(path: Path) -> str:
    if not path.is_file():
        fail(f"required Official source file is missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


status = json.loads(read(STATUS))
candidate_inventory = json.loads(read(ROOT / "porting/component-candidates.json"))
gitmodules = read(ROOT / ".gitmodules")
prepare = read(ROOT / "scripts/prepare-upstream.sh")

if "https://github.com/brunodev85/winlator.git" not in gitmodules:
    fail("primary upstream is not brunodev85/winlator")
if "Pipetto-crypto" in gitmodules or "winlator-mali" in gitmodules.lower():
    fail("a fork has been configured as the primary Winlator submodule")
if status["source_base"]["commit"] not in prepare:
    fail("prepare-upstream pin and port status source commit do not match")

# Confirm the pinned Official submodule was checked out and is the intended revision.
actual_upstream = __import__("subprocess").check_output(
    ["git", "-C", str(UPSTREAM), "rev-parse", "HEAD"], text=True
).strip()
if actual_upstream != status["source_base"]["commit"]:
    fail(f"unexpected Official Winlator source revision: {actual_upstream}")

required = {
    "MainActivity.java": "RootFSInstaller.installIfNeeded(this)",
    "xenvironment/RootFS.java": "new File(context.getFilesDir(), \"rootfs\")",
    "xenvironment/RootFSInstaller.java": 'FILENAME = "rootfs.tzst"',
    "core/WineInfo.java": 'x86_64',
    "container/ContainerManager.java": "extractContainerPatternFile",
    "xenvironment/components/GuestProgramLauncherComponent.java": "/usr/local/bin/box64",
    "XServerDisplayActivity.java": "WineInfo.fromIdentifier(this, wineVersion)",
}
contents = {}
for relative, marker in required.items():
    source = read(JAVA / relative)
    contents[relative] = source
    if marker not in source:
        fail(f"Official integration anchor changed; review {relative}: {marker}")

wine_info = contents["core/WineInfo.java"]
if re.search(r'arm64ec|isArm64EC', wine_info, re.IGNORECASE):
    fail("ARM64EC support appeared in the Official WineInfo; update the status gate and ABI tests deliberately")

launcher = contents["xenvironment/components/GuestProgramLauncherComponent.java"]
if re.search(r'FEXCore|libwow64fex|HODLL', launcher, re.IGNORECASE):
    fail("FEXCore/ARM64EC launcher code appeared; update integration and verification coverage")

if status["port_status"]["official_source_preserved"] != "implemented":
    fail("Official source preservation must remain implemented")

unfinished = [
    key for key, value in status["port_status"].items()
    if key not in ("official_source_preserved",) and value not in ("implemented", "not_required")
]

print("PASS: Official Winlator submodule and pinned commits are intact.")
print("PASS: Official RootFS, runtime identity, container and Box64 launcher surfaces are present.")
print("PASS: no incomplete ARM64EC/FEXCore launcher code is being mistaken for support.")
print("Bionic/FEXCore port status:")
for item in unfinished:
    print(f"  BLOCKED / {item}: {status['port_status'][item]}")
for candidate in candidate_inventory.get("components", []):
    if candidate.get("type") not in ("FEXCore", "WOWBox64"):
        fail("candidate inventory contains an unsupported emulator component")
    if not candidate.get("download_url", "").startswith("https://github.com/"):
        fail("candidate package URL is not a GitHub HTTPS release URL")
    if not re.fullmatch(r"[0-9a-f]{64}", candidate.get("sha256", "")):
        fail("candidate package is missing a 64-character SHA-256 digest")
    if int(candidate.get("size_bytes", 0)) <= 0:
        fail("candidate package size must be positive")
    if candidate.get("status") != "archive_sha256_and_structure_verified_device_abi_untested_not_integrated":
        fail("candidate status must accurately distinguish release metadata from archive/device verification")

if candidate_inventory.get("filesystem_payload", {}).get("status") != "blocked_no_trusted_standalone_bionic_imagefs_payload_verified":
    fail("Bionic filesystem payload blocker must remain explicit")

print(f"Readiness audit completed; {len(unfinished)} port gates remain open.")
print(f"PASS: {len(candidate_inventory.get('components', []))} FEXCore/WOWBox64 candidate archives passed CI SHA-256 and structure validation.")
print("BLOCKED: no independently published standalone Bionic ImageFS payload with complete provenance has been approved.")
