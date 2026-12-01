#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
APP_DIR="$UPSTREAM_DIR/app"
EXPECTED_UPSTREAM_COMMIT="30aafbdb9eea47b92669201621e03cd2cf04540d"
EXPECTED_APP_COMMIT="a030f552f452158a2db64fdb32b490fa19c0b48d"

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

# Keep the official Winlator application as the base. This ARM64EC build does not
# integrate the separate Box64/online multi-Wine feature set.
python3 "$ROOT_DIR/scripts/integrate-bionic-runtime.py"
python3 "$ROOT_DIR/scripts/prepare-bionic-apk-assets.py"

APP_JAVA="$APP_DIR/app/src/main/java/com/winlator"
grep -q 'new File(context.getFilesDir(), "bionic-imagefs")' "$APP_JAVA/xenvironment/RootFS.java" \
  || fail "single Bionic ImageFS RootFS was not integrated"
grep -q 'setupEmbeddedBionicRuntime' "$APP_JAVA/MainActivity.java" \
  || fail "bundled runtime first-run setup was not integrated"
grep -q 'homeDir = new File(RootFS.find(context).getRootDir(), "home")' "$APP_JAVA/container/ContainerManager.java" \
  || fail "single home directory was not integrated into ContainerManager"
grep -q 'container_pattern.tzst' "$APP_JAVA/container/ContainerManager.java" \
  || fail "standard Winlator container pattern is not used"
grep -q 'extractPrefixPack' "$APP_JAVA/container/ContainerManager.java" \
  || fail "Proton ARM64EC prefix pack is not applied"
grep -q 'BionicProgramLauncherComponent' "$APP_JAVA/XServerDisplayActivity.java" \
  || fail "native Bionic ARM64EC launcher was not integrated"
grep -q 'getLastCreateError' "$APP_JAVA/container/ContainerManager.java" \
  || fail "container creation failure reporting is missing"

if grep -q 'RootFSInstaller.installIfNeeded' "$APP_JAVA/MainActivity.java"; then
  fail "the GLIBC RootFS installer must not replace the bundled Bionic ImageFS"
fi
if grep -qE 'BTBrowseOnlineWineRuntime|BTWineRuntimeManager|SContainerVariant|BTImportBionicImageFs|BTImportArm64EcProton|BTImportFexCore2611' "$APP_JAVA/SettingsFragment.java" "$APP_JAVA/ContainerDetailFragment.java"; then
  fail "unused online runtime selector or manual import UI remains enabled"
fi
if [ -f "$APP_JAVA/core/OnlineWineRuntimeManager.java" ]; then
  fail "unused online Wine runtime manager must not be packaged"
fi

echo "Prepared pinned official Winlator with one Bionic ImageFS and MOD-style xuser-N containers."
echo "Proton ARM64EC 11.0-14.1 and FEXCore 2611 are bundled in the APK; runtime setup is offline."
