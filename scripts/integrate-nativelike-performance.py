#!/usr/bin/env python3
"""Apply the NativeLike performance layer to the pinned official Winlator app."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
MODULE = APP / "app"
JAVA = MODULE / "src/main/java/com/winlator"
RES = MODULE / "src/main/res"


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def read(path: Path) -> str:
    if not path.is_file():
        fail(f"required upstream source is missing: {path}")
    return path.read_text(encoding="utf-8")


def write(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)


# Keep the Java namespace intact while giving this APK its own install identity.
gradle = MODULE / "build.gradle"
value = read(gradle)
value = replace_once(
    value,
    "applicationId 'com.winlator'",
    "applicationId 'com.winlator.nativelikeperformance'",
    "application ID",
)
write(gradle, value)

manifest = MODULE / "src/main/AndroidManifest.xml"
value = read(manifest)
value = replace_once(
    value,
    'android:authorities="com.winlator.FileProvider"',
    'android:authorities="com.winlator.nativelikeperformance.FileProvider"',
    "FileProvider authority",
)
write(manifest, value)

# Keep FileProvider authorities aligned in both the manifest and the Java call site.
file_utils = JAVA / "core/FileUtils.java"
value = read(file_utils)
value = replace_once(
    value,
    '"com.winlator.FileProvider"',
    '"com.winlator.nativelikeperformance.FileProvider"',
    "FileProvider authority in Java",
)
write(file_utils, value)

strings = RES / "values/strings.xml"
value = read(strings)
value = replace_once(
    value,
    '<string name="app_name">Winlator</string>',
    '<string name="app_name">Winlator NativeLike Performance</string>',
    "application label",
)
value = replace_once(
    value,
    '<string name="box64_preset">Box64 Preset</string>',
    '<string name="box64_preset">NativeLike Box64 Profile</string>',
    "Box64 profile label",
)
value = replace_once(
    value,
    '<string name="performance">Performance</string>',
    '<string name="performance">Performance</string>\n'
    '    <string name="nativelike_balanced">NativeLike Balanced</string>',
    "NativeLike balanced profile label",
)
write(strings, value)

# Define a low-risk middle ground for ARM64 Android CPUs:
# - retain DynaRec's normal block size (avoid the most aggressive big-block mode),
# - use fast common floating-point/flag paths,
# - keep CALL/RET and memory ordering on conservative/default behaviour.
# The stock Performance preset remains available for per-game experimentation.
preset_file = JAVA / "box64/Box64Preset.java"
value = read(preset_file)
value = replace_once(
    value,
    '    public static final String INTERMEDIATE = "INTERMEDIATE";',
    '    public static final String INTERMEDIATE = "INTERMEDIATE";\n'
    '    public static final String NATIVELIKE = "NATIVELIKE";',
    "NativeLike Box64 preset constant",
)
if 'public static final String DEFAULT = NATIVELIKE;' not in value:
    fail("Box64 default patch must select the NativeLike preset")
write(preset_file, value)

manager_file = JAVA / "box64/Box64PresetManager.java"
value = read(manager_file)
native_branch = """        if (id.equals(Box64Preset.NATIVELIKE)) {
            envVars.put("BOX64_DYNAREC_SAFEFLAGS", "1");
            envVars.put("BOX64_DYNAREC_FASTNAN", "1");
            envVars.put("BOX64_DYNAREC_FASTROUND", "1");
            envVars.put("BOX64_DYNAREC_X87DOUBLE", "0");
            envVars.put("BOX64_DYNAREC_BIGBLOCK", "2");
            envVars.put("BOX64_DYNAREC_STRONGMEM", "0");
            envVars.put("BOX64_DYNAREC_FORWARD", "128");
            envVars.put("BOX64_DYNAREC_CALLRET", "0");
            envVars.put("BOX64_DYNAREC_WAIT", "1");
            envVars.put("BOX64_DYNAREC_NATIVEFLAGS", "1");
            envVars.put("BOX64_DYNAREC_WEAKBARRIER", "1");
        }
        else if (id.equals(Box64Preset.STABILITY)) {"""
value = replace_once(
    value,
    '        if (id.equals(Box64Preset.STABILITY)) {',
    native_branch,
    "NativeLike Box64 environment profile",
)
value = replace_once(
    value,
    '        presets.add(new Box64Preset(Box64Preset.STABILITY, context.getString(R.string.stability)));',
    '        presets.add(new Box64Preset(Box64Preset.NATIVELIKE, context.getString(R.string.nativelike_balanced)));\n'
    '        presets.add(new Box64Preset(Box64Preset.STABILITY, context.getString(R.string.stability)));',
    "NativeLike Box64 profile selector entry",
)
write(manager_file, value)

# Verify app identity and the exact tuning contract after integration.
gradle = read(MODULE / "build.gradle")
manifest = read(manifest)
strings = read(strings)
preset_file = read(preset_file)
manager_file = read(manager_file)

required_pairs = {
    "application ID": "applicationId 'com.winlator.nativelikeperformance'" in gradle,
    "launcher label": '<string name="app_name">Winlator NativeLike Performance</string>' in strings,
    "FileProvider authority": 'android:authorities="com.winlator.nativelikeperformance.FileProvider"' in manifest,
    "FileProvider Java call": '"com.winlator.nativelikeperformance.FileProvider"' in read(JAVA / "core/FileUtils.java"),
    "default Box64 profile": 'public static final String DEFAULT = NATIVELIKE;' in preset_file,
    "NativeLike profile is selectable": 'Box64Preset.NATIVELIKE, context.getString(R.string.nativelike_balanced)' in manager_file,
}
for name, ok in required_pairs.items():
    if not ok:
        fail(f"verification failed: {name}")

for key, expected in {
    "BOX64_DYNAREC_SAFEFLAGS": "1",
    "BOX64_DYNAREC_FASTNAN": "1",
    "BOX64_DYNAREC_FASTROUND": "1",
    "BOX64_DYNAREC_X87DOUBLE": "0",
    "BOX64_DYNAREC_BIGBLOCK": "2",
    "BOX64_DYNAREC_STRONGMEM": "0",
    "BOX64_DYNAREC_FORWARD": "128",
    "BOX64_DYNAREC_CALLRET": "0",
    "BOX64_DYNAREC_WAIT": "1",
    "BOX64_DYNAREC_NATIVEFLAGS": "1",
    "BOX64_DYNAREC_WEAKBARRIER": "1",
}.items():
    if f'envVars.put("{key}", "{expected}");' not in manager_file:
        fail(f"NativeLike profile is missing {key}={expected}")

print("Integrated official-source NativeLike identity and Box64 Balanced tuning.")
print("Default profile: moderate DynaRec settings; stock Stability/Intermediate/Performance remain selectable.")
