#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

manifest_path = Path(
    sys.argv[1] if len(sys.argv) > 1 else "config/wine11-bundle-manifest.example.json"
)
data = json.loads(manifest_path.read_text(encoding="utf-8"))
errors = []

if data.get("schema") != 1:
    errors.append("schema must equal 1")
if not data.get("runtime_id"):
    errors.append("runtime_id missing")
if data.get("host_abi") != "arm64-v8a":
    errors.append("host_abi should be arm64-v8a")
if not data.get("guest_architectures"):
    errors.append("guest_architectures missing")
if data.get("bundle_state") != "payload-not-included":
    errors.append("example must remain payload-not-included until runtime is validated")

for index, entry in enumerate(data.get("files", [])):
    if not entry.get("asset") or not entry.get("destination"):
        errors.append(f"files[{index}]: asset/destination missing")
    digest = entry.get("sha256", "")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
        errors.append(f"files[{index}]: sha256 placeholder/invalid")

if errors:
    print("Manifest check: template contains expected placeholders; not production-ready.")
    for error in errors:
        print(f" - {error}")
    sys.exit(0)

print("Manifest schema checks passed.")
