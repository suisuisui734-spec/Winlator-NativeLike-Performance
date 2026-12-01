#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
WINE_VERSION="11.0"
WINE_TAG="wine-11.0"
WINE_COMMIT="db11d0fe6a169c457e23d007e20404643d067aa8"
WINE_REPOSITORY="https://github.com/wine-mirror/wine.git"

WORK_DIR="${WINE11_WORK_DIR:-${RUNNER_TEMP:-${TMPDIR:-/tmp}}/winlator-wine11-build}"
SOURCE_DIR="$WORK_DIR/source"
BUILD_DIR="$WORK_DIR/build"
STAGE_DIR="$WORK_DIR/stage"
WINE_ROOT="$STAGE_DIR/opt/wine"
BUNDLE_DIR="$ROOT_DIR/runtime-bundle/assets/runtime/wine11"
ARCHIVE="$BUNDLE_DIR/wine11-runtime.tzst"
MANIFEST="$BUNDLE_DIR/manifest.json"
JOBS="${WINE11_JOBS:-2}"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

[[ "$(uname -m)" == "x86_64" ]] || fail "Wine host must be x86_64 Linux for the Box64 runtime."
for command_name in git make gcc g++ x86_64-w64-mingw32-gcc i686-w64-mingw32-gcc \
  zstd tar file readelf ldd python3; do
  command -v "$command_name" >/dev/null 2>&1 || fail "Missing build tool: $command_name"
done

mkdir -p "$WORK_DIR" "$BUNDLE_DIR"
rm -rf "$SOURCE_DIR" "$BUILD_DIR" "$STAGE_DIR"
rm -f "$ARCHIVE"

echo "Fetching Wine release tag $WINE_TAG..."
git clone --quiet --depth 1 --branch "$WINE_TAG" "$WINE_REPOSITORY" "$SOURCE_DIR"
actual_commit="$(git -C "$SOURCE_DIR" rev-parse HEAD)"
[[ "$actual_commit" == "$WINE_COMMIT" ]] || fail "Wine source commit mismatch: $actual_commit"
grep -Fxq "Wine version $WINE_VERSION" "$SOURCE_DIR/VERSION" || fail "Wine source VERSION mismatch"

mkdir -p "$BUILD_DIR" "$WINE_ROOT"
cd "$BUILD_DIR"

# Winlator runs Linux x86-64 Wine through Box64 on ARM64 Android.
# Build x86-64 Unix host components and x86-64/i386 Windows PE components.
# ARM64EC is intentionally not part of this configuration.
export CFLAGS="${WINE11_CFLAGS:--O2 -g0}"
export CXXFLAGS="${WINE11_CXXFLAGS:--O2 -g0}"
"$SOURCE_DIR/configure" \
  --prefix=/opt/wine \
  --enable-archs=x86_64,i386 \
  --disable-tests \
  --without-wayland

make -j"$JOBS"
make install DESTDIR="$STAGE_DIR"

[[ -x "$WINE_ROOT/bin/wine" ]] || fail "Installed Wine loader not found at bin/wine"
[[ -d "$WINE_ROOT/lib/wine/x86_64-windows" ]] || fail "x86-64 Windows PE libraries are missing"
[[ -d "$WINE_ROOT/lib/wine/i386-windows" ]] || fail "i386 Windows PE libraries are missing"
[[ -d "$WINE_ROOT/lib/wine/x86_64-unix" ]] || fail "x86-64 Unix libraries are missing"
[[ -s "$WINE_ROOT/lib/wine/x86_64-unix/ntdll.so" ]] || fail "Required Wine Unix loader library ntdll.so is missing"

file "$WINE_ROOT/bin/wine" | grep -Eq 'ELF 64-bit.*x86-64' \
  || fail "bin/wine is not an x86-64 Linux ELF executable"
readelf -h "$WINE_ROOT/bin/wine" | grep -q 'Machine:.*Advanced Micro Devices X86-64' \
  || fail "Unexpected Wine loader ELF machine type"

runtime_ld_path="$WINE_ROOT/lib:$WINE_ROOT/lib/wine/x86_64-unix"
missing_libs="$(LD_LIBRARY_PATH="$runtime_ld_path" ldd "$WINE_ROOT/bin/wine" 2>&1 | grep 'not found' || true)"
[[ -z "$missing_libs" ]] || fail "Unresolved Wine loader dependencies:\n$missing_libs"

# ntdll.so is loaded dynamically by Wine after the ELF loader has started.
# Checking only bin/wine with ldd misses the exact class of failure reported
# by Box64 during manual import.
ntdll_missing_libs="$(LD_LIBRARY_PATH="$runtime_ld_path" ldd "$WINE_ROOT/lib/wine/x86_64-unix/ntdll.so" 2>&1 | grep 'not found' || true)"
[[ -z "$ntdll_missing_libs" ]] || fail "Unresolved ntdll.so dependencies:\n$ntdll_missing_libs"

version_output="$(LD_LIBRARY_PATH="$runtime_ld_path" "$WINE_ROOT/bin/wine" --version 2>&1)"
echo "Wine loader reported: $version_output"
[[ "$version_output" == *"wine-11.0"* ]] || fail "Built loader did not report Wine 11.0"

tar --sort=name --mtime='@0' --owner=0 --group=0 --numeric-owner \
  -I 'zstd -T0 -15' -cf "$ARCHIVE" -C "$WINE_ROOT" .
[[ -s "$ARCHIVE" ]] || fail "Runtime archive was not created"

python3 "$ROOT_DIR/scripts/prepare-wine11-manifest.py" \
  --manifest "$MANIFEST" \
  --archive "$ARCHIVE"

echo "Wine $WINE_VERSION runtime bundle created:"
du -h "$ARCHIVE"
sha256sum "$ARCHIVE"
