#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
APP_DIR="$UPSTREAM_DIR/app"
EXPECTED_UPSTREAM_COMMIT="30aafbdb9eea47b92669201621e03cd2cf04540d"
EXPECTED_APP_COMMIT="a030f552f452158a2db64fdb32b490fa19c0b48d"
PATCH_FILE="$ROOT_DIR/patches/0001-box64-balanced-default.patch"
WINE11_INTEGRATION="$ROOT_DIR/scripts/integrate-bundled-wine11.py"
NLEE_INTEGRATION="$ROOT_DIR/scripts/integrate-nlee.py"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

command -v git >/dev/null 2>&1 || fail "git is required"
[ -d "$UPSTREAM_DIR/.git" ] || [ -f "$UPSTREAM_DIR/.git" ] || fail "upstream submodule missing; clone with --recurse-submodules"
[ -d "$APP_DIR" ] || fail "app submodule missing; run git submodule update --init --recursive"

actual_upstream="$(git -C "$UPSTREAM_DIR" rev-parse HEAD)"
actual_app="$(git -C "$APP_DIR" rev-parse HEAD)"

[ "$actual_upstream" = "$EXPECTED_UPSTREAM_COMMIT" ] || fail "unexpected upstream Winlator revision: $actual_upstream"
[ "$actual_app" = "$EXPECTED_APP_COMMIT" ] || fail "unexpected upstream app revision: $actual_app"

if git -C "$APP_DIR" apply --reverse --check "$PATCH_FILE" >/dev/null 2>&1; then
  echo "Upstream patch already applied."
elif git -C "$APP_DIR" apply --check "$PATCH_FILE"; then
  git -C "$APP_DIR" apply "$PATCH_FILE"
  echo "Applied Box64 balanced-default patch."
else
  fail "patch does not apply cleanly; review upstream source before updating the pinned commits"
fi

python3 "$WINE11_INTEGRATION"
python3 "$NLEE_INTEGRATION"

# The Wine runtime is already Zstandard-compressed. Prevent AGP from trying
# to recompress the large .tzst asset into the APK (which previously exhausted
# the Gradle daemon heap during :app:compressDebugAssets).
APP_BUILD_FILE="$APP_DIR/app/build.gradle"
python3 - "$APP_BUILD_FILE" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
block = """    androidResources {
        noCompress += ['tzst']
    }

"""
if "noCompress += ['tzst']" not in text:
    anchor = "android {\n"
    if text.count(anchor) != 1:
        raise SystemExit("ERROR: Android build.gradle android block anchor changed")
    text = text.replace(anchor, anchor + block, 1)
    path.write_text(text, encoding="utf-8")
print("Configured .tzst as an uncompressed APK asset.")
PY

grep -q 'public static final String DEFAULT = INTERMEDIATE;' \
  "$APP_DIR/app/src/main/java/com/winlator/box64/Box64Preset.java" \
  || fail "Box64 default patch verification failed"

grep -q 'BundledWineRuntimeInstaller.installIfAvailable(activity);' \
  "$APP_DIR/app/src/main/java/com/winlator/xenvironment/RootFSInstaller.java" \
  || fail "bundled Wine 11 startup integration verification failed"
[ -f "$APP_DIR/app/src/main/java/com/winlator/core/BundledWineRuntimeInstaller.java" ] \
  || fail "bundled Wine 11 installer source was not copied into app module"
[ -f "$APP_DIR/app/src/main/java/com/winlator/nlee/NleeNativeBridge.java" ] \
  || fail "NLEE Java bridge was not copied into app module"
grep -q 'applyNleeBox64Profile(envVars);' \
  "$APP_DIR/app/src/main/java/com/winlator/xenvironment/components/GuestProgramLauncherComponent.java" \
  || fail "NLEE Box64 launch integration was not applied"

echo "Prepared pinned upstream Winlator source with Wine 11 and NLEE integrations."
