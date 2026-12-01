#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
APP_DIR="$UPSTREAM_DIR/app"
EXPECTED_UPSTREAM_COMMIT="30aafbdb9eea47b92669201621e03cd2cf04540d"
EXPECTED_APP_COMMIT="a030f552f452158a2db64fdb32b490fa19c0b48d"

fail() { echo "ERROR: $*" >&2; exit 1; }

command -v git >/dev/null 2>&1 || fail "git is required"
[ -d "$UPSTREAM_DIR/.git" ] || [ -f "$UPSTREAM_DIR/.git" ] || fail "upstream submodule missing; clone with --recurse-submodules"
[ -d "$APP_DIR" ] || fail "app submodule missing; run git submodule update --init --recursive"

actual_upstream="$(git -C "$UPSTREAM_DIR" rev-parse HEAD)"
actual_app="$(git -C "$APP_DIR" rev-parse HEAD)"
[ "$actual_upstream" = "$EXPECTED_UPSTREAM_COMMIT" ] || fail "unexpected upstream Winlator revision: $actual_upstream"
[ "$actual_app" = "$EXPECTED_APP_COMMIT" ] || fail "unexpected upstream app revision: $actual_app"

# Do not patch container creation or runtime selection. The official lifecycle
# is retained intact: RootFS installation -> prefix pattern -> config save ->
# xuser activation -> Wine/Box64 launch.
# Apply one small MOD-style guard fix: when the + action is pressed before
# RootFS has finished installing, restart the stock installer and show feedback.
python3 - <<'PY'
from pathlib import Path
app = Path("upstream/winlator/app/app/src/main/java/com/winlator")
fragment = app / "ContainersFragment.java"
source = fragment.read_text(encoding="utf-8")
old_import = "import android.widget.TextView;\\n"
new_import = "import android.widget.TextView;\\nimport android.widget.Toast;\\n"
if new_import not in source:
    if source.count(old_import) != 1:
        raise SystemExit("ContainersFragment Toast import anchor mismatch")
    source = source.replace(old_import, new_import, 1)
old_guard = "            if (!RootFS.find(getContext()).isValid()) return false;\\n"
new_guard = """            if (!RootFS.find(getContext()).isValid()) {
                MainActivity activity = (MainActivity)getActivity();
                if (activity != null) {
                    Toast.makeText(activity, "System files are not ready. Starting setup again.", Toast.LENGTH_LONG).show();
                    RootFSInstaller.installIfNeeded(activity);
                }
                return true;
            }
"""
if new_guard not in source:
    if source.count(old_guard) != 1:
        raise SystemExit("ContainersFragment + button RootFS gate anchor mismatch")
    source = source.replace(old_guard, new_guard, 1)
fragment.write_text(source, encoding="utf-8")
PY
python3 "$ROOT_DIR/scripts/validate-upstream-containers.py"
echo "Pinned official Winlator prepared with the stock container lifecycle."
