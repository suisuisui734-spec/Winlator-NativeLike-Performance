#!/usr/bin/env python3
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
files = list((root / "profiles").glob("*.json")) + list((root / "config").glob("*.json"))

for path in files:
    data = json.loads(path.read_text(encoding="utf-8"))
    if path.parent.name == "profiles":
        required = {
            "name",
            "description",
            "box64_preset",
            "prefer_supported_graphics_path",
            "allow_fallback",
            "experimental_features",
        }
        missing = required - data.keys()
        if missing:
            raise SystemExit(f"{path.name}: missing {sorted(missing)}")

gitmodules = (root / ".gitmodules").read_text(encoding="utf-8")
if "https://github.com/brunodev85/winlator.git" not in gitmodules:
    raise SystemExit("upstream source must remain the official brunodev85/winlator repository")
if "Pipetto-crypto" in gitmodules or "winlator-mali" in gitmodules.lower():
    raise SystemExit("forked Winlator source is not allowed as the primary upstream")

integration = root / "scripts/integrate-nativelike-performance.py"
if not integration.is_file():
    raise SystemExit("NativeLike performance integration script is missing")

box64_patch = (root / "patches/0001-box64-balanced-default.patch").read_text(encoding="utf-8")
if "DEFAULT = NATIVELIKE;" not in box64_patch:
    raise SystemExit("NativeLike Balanced must be the default Box64 profile")

print(f"Validated {len(files)} JSON configuration files")
