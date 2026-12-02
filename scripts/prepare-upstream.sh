#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
APP_DIR="$UPSTREAM_DIR/app"
EXPECTED_UPSTREAM_COMMIT="30aafbdb9eea47b92669201621e03cd2cf04540d"
EXPECTED_APP_COMMIT="a030f552f452158a2db64fdb32b490fa19c0b48d"
PATCH_FILE="$ROOT_DIR/patches/0001-box64-balanced-default.patch"
MULTI_RUNTIME_INTEGRATION="$ROOT_DIR/scripts/integrate-multi-runtime.py"
NATIVELIKE_INTEGRATION="$ROOT_DIR/scripts/integrate-nativelike-performance.py"
ADAPTIVE_RUNTIME_INTEGRATION="$ROOT_DIR/scripts/integrate-adaptive-runtime.py"
CONTAINER_LIFECYCLE_INTEGRATION="$ROOT_DIR/scripts/integrate-container-lifecycle.py"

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

python3 "$MULTI_RUNTIME_INTEGRATION"
python3 "$NATIVELIKE_INTEGRATION"
python3 "$ADAPTIVE_RUNTIME_INTEGRATION"
python3 "$CONTAINER_LIFECYCLE_INTEGRATION"

APP_JAVA="$APP_DIR/app/src/main/java/com/winlator"
grep -q 'detectWineArchiveType' "$APP_JAVA/core/WineInstaller.java" \
  || fail "generic XZ/Zstandard Wine importer was not integrated"
grep -q 'BTWineRuntimeManager' "$APP_JAVA/SettingsFragment.java" \
  || fail "optional Wine runtime manager toggle was not integrated"
grep -q 'BTBrowseOnlineWineRuntime' "$APP_JAVA/SettingsFragment.java" \
  || fail "online Wine/Proton catalogue button was not integrated"
[ -f "$APP_JAVA/core/OnlineWineRuntimeManager.java" ] \
  || fail "online Wine/Proton runtime manager was not copied into the app"
grep -q 'runtimeKey' "$APP_JAVA/core/WineInfo.java" \
  || fail "unique online runtime identifiers were not integrated"
grep -q 'wineInfo.containerPatternFileName()' "$APP_JAVA/container/ContainerManager.java" \
  || fail "per-runtime container pattern selection was not integrated"
grep -q 'dstContainer.setWineVersion(srcContainer.getWineVersion())' "$APP_JAVA/container/ContainerManager.java" \
  || fail "duplicated containers do not preserve their selected Wine runtime"
grep -q 'wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier()' "$APP_JAVA/ContainerDetailFragment.java" \
  || fail "container runtime selection was not integrated"
[ ! -f "$APP_JAVA/core/Wine11RuntimeImporter.java" ] \
  || fail "Wine 11-only importer must be removed"

grep -q 'public static final String DEFAULT = NATIVELIKE;' \
  "$APP_DIR/app/src/main/java/com/winlator/box64/Box64Preset.java" \
  || fail "NativeLike Balanced Box64 default verification failed"

grep -q "applicationId 'com.winlator.nativelikeperformance'" "$APP_DIR/app/build.gradle" \
  || fail "NativeLike application ID was not integrated"
grep -q '<string name="app_name">Winlator NativeLike Performance</string>' "$APP_DIR/app/src/main/res/values/strings.xml" \
  || fail "NativeLike launcher label was not integrated"
grep -q 'com.winlator.nativelikeperformance.FileProvider' "$APP_DIR/app/src/main/java/com/winlator/core/FileUtils.java" \
  || fail "NativeLike FileProvider Java authority was not integrated"
echo "Prepared pinned official Winlator with NativeLike identity, Box64 tuning and optional multi-runtime Wine management."
echo "Stock Stability, Intermediate and Performance presets remain selectable."
echo "Official container create/save/reopen/launch lifecycle guards are integrated."
