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
# Refresh container data when returning from the detail screen. The detail
# fragment creates its own ContainerManager instance, so the original list's
# cached manager is otherwise stale. Also make empty-state visibility reversible.
python3 - <<'PY'
from pathlib import Path
app = Path("upstream/winlator/app/app/src/main/java/com/winlator")
fragment = app / "ContainersFragment.java"
source = fragment.read_text(encoding="utf-8")
old_import = "import android.widget.PopupMenu;\n"
new_import = "import android.widget.PopupMenu;\nimport android.widget.Toast;\n"
if new_import not in source:
    if source.count(old_import) != 1:
        raise SystemExit("ContainersFragment Toast import anchor mismatch")
    source = source.replace(old_import, new_import, 1)
old_guard = "            if (!RootFS.find(getContext()).isValid()) return false;\n"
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
old_list = """    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();
        recyclerView.setAdapter(new ContainersAdapter(containers));
        if (containers.isEmpty()) emptyTextView.setVisibility(View.VISIBLE);
    }"""
new_list = """    @Override
    public void onResume() {
        super.onResume();
        if (getContext() != null && recyclerView != null && emptyTextView != null) {
            manager = new ContainerManager(getContext());
            loadContainersList();
        }
    }

    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();
        recyclerView.setAdapter(new ContainersAdapter(containers));
        emptyTextView.setVisibility(containers.isEmpty() ? View.VISIBLE : View.GONE);
    }"""
if new_list not in source:
    if source.count(old_list) != 1:
        raise SystemExit("ContainersFragment cached list refresh anchor mismatch")
    source = source.replace(old_list, new_list, 1)
fragment.write_text(source, encoding="utf-8")

# Do not close the detail page on a null create result: report failure clearly.
detail = app / "ContainerDetailFragment.java"
source = detail.read_text(encoding="utf-8")
old_callback = """                    manager.createContainerAsync(data, (container) -> {
                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();
                    });"""
new_callback = """                    manager.createContainerAsync(data, (container) -> {
                        preloaderDialog.close();
                        if (container == null) {
                            Toast.makeText(context, "Container creation failed. Check RootFS setup and available storage.", Toast.LENGTH_LONG).show();
                            return;
                        }
                        this.container = container;
                        saveWineRegistryKeys(view);
                        getActivity().onBackPressed();
                    });"""
if new_callback not in source:
    if source.count(old_callback) != 1:
        raise SystemExit("ContainerDetailFragment create callback anchor mismatch")
    source = source.replace(old_callback, new_callback, 1)
if "import android.widget.Toast;\n" not in source:
    old_import = "import android.widget.TextView;\n"
    if source.count(old_import) != 1:
        raise SystemExit("ContainerDetailFragment Toast import anchor mismatch")
    source = source.replace(old_import, old_import + "import android.widget.Toast;\n", 1)
detail.write_text(source, encoding="utf-8")
PY
python3 "$ROOT_DIR/scripts/validate-upstream-containers.py"
echo "Pinned official Winlator prepared with the stock container lifecycle."
