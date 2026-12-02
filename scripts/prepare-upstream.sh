#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator-bionic"
EXPECTED_UPSTREAM_COMMIT="0411a4b602ed00d71bef52e6a7ccb82a8e709b1a"

fail() { echo "ERROR: $*" >&2; exit 1; }

command -v git >/dev/null 2>&1 || fail "git is required"
rm -rf "$UPSTREAM_DIR"
git clone --filter=blob:none https://github.com/GunaCharanTeja/WinlatorMali.git "$UPSTREAM_DIR"
git -C "$UPSTREAM_DIR" checkout --detach "$EXPECTED_UPSTREAM_COMMIT"
git -C "$UPSTREAM_DIR" submodule sync --recursive
git -C "$UPSTREAM_DIR" submodule update --init --recursive

actual="$(git -C "$UPSTREAM_DIR" rev-parse HEAD)"
[ "$actual" = "$EXPECTED_UPSTREAM_COMMIT" ] || fail "unexpected Bionic base revision: $actual"

python3 "$ROOT_DIR/scripts/patch-bionic-runtime.py" "$UPSTREAM_DIR"
python3 "$ROOT_DIR/scripts/validate-bionic-arm64ec.py" "$UPSTREAM_DIR"
echo "Prepared pinned Winlator Mali Bionic with online Proton ARM64EC and FEXCore launch integration."
