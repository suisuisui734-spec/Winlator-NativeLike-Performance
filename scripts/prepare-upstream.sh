#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
EXPECTED_UPSTREAM_COMMIT="0411a4b602ed00d71bef52e6a7ccb82a8e709b1a"

fail() { echo "ERROR: $*" >&2; exit 1; }

[ -d "$UPSTREAM_DIR/.git" ] || [ -f "$UPSTREAM_DIR/.git" ] || fail "Bionic Winlator submodule is missing; checkout must use recursive submodules"
actual="$(git -C "$UPSTREAM_DIR" rev-parse HEAD)"
[ "$actual" = "$EXPECTED_UPSTREAM_COMMIT" ] || fail "unexpected Bionic Winlator revision: $actual"

git -C "$UPSTREAM_DIR" submodule sync --recursive
git -C "$UPSTREAM_DIR" submodule update --init --recursive
python3 "$ROOT_DIR/scripts/patch-bionic-runtime.py" "$UPSTREAM_DIR"
python3 "$ROOT_DIR/scripts/validate-bionic-arm64ec.py" "$UPSTREAM_DIR"

echo "Prepared the pinned Bionic Winlator source with online Proton ARM64EC integration."
