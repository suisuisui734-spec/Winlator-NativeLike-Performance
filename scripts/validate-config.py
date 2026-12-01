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

print(f"Validated {len(files)} JSON configuration files")
