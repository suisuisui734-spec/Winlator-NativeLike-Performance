#!/usr/bin/env python3
"""Add a real opt-in EXTREME Box64 preset to the pinned upstream app.

The preset uses documented Box64 dynarec controls. It is separate from FEXCore's
EXTREME preset and is only available in the existing glibc/Box64 execution path.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
PRESET_FILE = APP / "app/src/main/java/com/winlator/box64/Box64Preset.java"
MANAGER_FILE = APP / "app/src/main/java/com/winlator/box64/Box64PresetManager.java"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"ERROR: {label}: expected one insertion anchor, found {count}")
    return source.replace(old, new, 1)


for path in (PRESET_FILE, MANAGER_FILE):
    if not path.is_file():
        raise SystemExit(f"ERROR: missing upstream Box64 source: {path}")

preset = PRESET_FILE.read_text(encoding="utf-8")
preset = replace_once(
    preset,
    '    public static final String PERFORMANCE = "PERFORMANCE";\n',
    '    public static final String PERFORMANCE = "PERFORMANCE";\n'
    '    public static final String EXTREME = "EXTREME";\n',
    "Box64 EXTREME identifier",
)
PRESET_FILE.write_text(preset, encoding="utf-8")

manager = MANAGER_FILE.read_text(encoding="utf-8")
extreme_branch = """        else if (id.equals(Box64Preset.EXTREME)) {
            // Experimental profile based on supported upstream Box64 controls.
            // BIGBLOCK=3 is the Wine-oriented full-memory mode; FORWARD=1024 is
            // a supported maximum. PAUSE=1 maps x86 PAUSE to ARM YIELD.
            envVars.put("BOX64_DYNAREC_SAFEFLAGS", "1");
            envVars.put("BOX64_DYNAREC_FASTNAN", "1");
            envVars.put("BOX64_DYNAREC_FASTROUND", "1");
            envVars.put("BOX64_DYNAREC_X87DOUBLE", "0");
            envVars.put("BOX64_DYNAREC_BIGBLOCK", "3");
            envVars.put("BOX64_DYNAREC_STRONGMEM", "0");
            envVars.put("BOX64_DYNAREC_FORWARD", "1024");
            envVars.put("BOX64_DYNAREC_CALLRET", "1");
            envVars.put("BOX64_DYNAREC_WAIT", "1");
            envVars.put("BOX64_DYNAREC_NATIVEFLAGS", "1");
            envVars.put("BOX64_DYNAREC_WEAKBARRIER", "2");
            envVars.put("BOX64_DYNAREC_PAUSE", "1");
        }
"""
manager = replace_once(
    manager,
    '        else if (id.startsWith(Box64Preset.CUSTOM)) {\n',
    extreme_branch + '        else if (id.startsWith(Box64Preset.CUSTOM)) {\n',
    "Box64 EXTREME runtime settings",
)
manager = replace_once(
    manager,
    '        presets.add(new Box64Preset(Box64Preset.PERFORMANCE, context.getString(R.string.performance)));\n',
    '        presets.add(new Box64Preset(Box64Preset.PERFORMANCE, context.getString(R.string.performance)));\n'
    '        presets.add(new Box64Preset(Box64Preset.EXTREME, "Extreme (Experimental)"));\n',
    "Box64 EXTREME selector entry",
)
MANAGER_FILE.write_text(manager, encoding="utf-8")

# Fail closed if either the UI entry or its settings are missing.
preset_check = PRESET_FILE.read_text(encoding="utf-8")
manager_check = MANAGER_FILE.read_text(encoding="utf-8")
required = (
    'public static final String EXTREME = "EXTREME";',
    'id.equals(Box64Preset.EXTREME)',
    'BOX64_DYNAREC_FORWARD", "1024"',
    'BOX64_DYNAREC_PAUSE", "1"',
    'new Box64Preset(Box64Preset.EXTREME, "Extreme (Experimental)")',
)
if required[0] not in preset_check:
    raise SystemExit("ERROR: Box64 EXTREME ID was not integrated")
for marker in required[1:]:
    if marker not in manager_check:
        raise SystemExit(f"ERROR: Box64 EXTREME implementation missing: {marker}")

print("Integrated a real opt-in Box64 EXTREME preset using supported dynarec controls.")
