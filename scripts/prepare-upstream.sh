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
rootfs_installer_import = 'import com.winlator.xenvironment.RootFSInstaller;' + chr(10)
if rootfs_installer_import not in source:
    rootfs_import = 'import com.winlator.xenvironment.RootFS;' + chr(10)
    if source.count(rootfs_import) != 1:
        raise SystemExit("ContainersFragment RootFS import anchor mismatch")
    source = source.replace(rootfs_import, rootfs_import + rootfs_installer_import, 1)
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

# Add actionable failure reasons to the official container creation path.
manager = app / "container/ContainerManager.java"
source = manager.read_text(encoding="utf-8")
if "private volatile String lastCreateError" not in source:
    source = source.replace(
        "    private final Context context;\\n",
        "    private final Context context;\\n    private volatile String lastCreateError = \\\"\\\";\\n",
        1)
if "public String getLastCreateError()" not in source:
    getter = """    public ArrayList<Container> getContainers() {
        return containers;
    }
"""
    if source.count(getter) != 1:
        raise SystemExit("ContainerManager getContainers anchor mismatch")
    source = source.replace(getter, getter + """
    public String getLastCreateError() { return lastCreateError; }
""", 1)

source = source.replace(
    """    private Container createContainer(JSONObject data) {
        try {
            int id = maxContainerId + 1;""",
    """    private Container createContainer(JSONObject data) {
        lastCreateError = "";
        try {
            if (!RootFS.find(context).isValid()) {
                lastCreateError = "RootFS is not installed or is incomplete.";
                return null;
            }
            int id = maxContainerId + 1;""",
    1)
source = source.replace(
    "            if (!containerDir.mkdirs()) return null;\\n",
    """            if (!containerDir.mkdirs()) {
                lastCreateError = "Unable to create the xuser-" + id + " directory. Check free storage.";
                return null;
            }
""",
    1)
source = source.replace(
    """            if (!extractContainerPatternFile(container.getWineVersion(), containerDir)) {
                FileUtils.delete(containerDir);
                return null;
            }

            container.saveData();
            maxContainerId++;""",
    """            if (!extractContainerPatternFile(container.getWineVersion(), containerDir)) {
                lastCreateError = "The selected Wine container pattern could not be extracted. Repair or reinstall the selected Wine runtime.";
                FileUtils.delete(containerDir);
                return null;
            }

            container.saveData();
            if (!container.getConfigFile().isFile() || container.getConfigFile().length() == 0L) {
                lastCreateError = "The container configuration file could not be saved.";
                FileUtils.delete(containerDir);
                return null;
            }
            maxContainerId++;""",
    1)
source = source.replace(
    "        catch (JSONException e) {}\\n        return null;\\n    }",
    """        catch (JSONException e) {
            lastCreateError = "Invalid container settings: " + e.getMessage();
            android.util.Log.e("ContainerManager", "Container creation failed", e);
        }
        return null;
    }""",
    1)
if "The selected Wine container pattern could not be extracted." not in source:
    raise SystemExit("ContainerManager creation diagnostics were not applied")
manager.write_text(source, encoding="utf-8")

# Display the actual failure instead of closing the editor after a null result.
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
                            String reason = manager.getLastCreateError();
                            if (reason == null || reason.trim().isEmpty())
                                reason = "Container creation failed for an unknown reason.";
                            Toast.makeText(context, reason, Toast.LENGTH_LONG).show();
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
detail.write_text(source, encoding="utf-8")

# Deduplicate concurrent first-run RootFS installs.
rootfs_installer = app / "xenvironment/RootFSInstaller.java"
source = rootfs_installer.read_text(encoding="utf-8")
if "private static volatile boolean installInProgress" not in source:
    old_field = '    public static final String FILENAME = "rootfs.tzst";' + chr(10)
    new_field = old_field + '    private static volatile boolean installInProgress = false;' + chr(10)
    if source.count(old_field) != 1:
        raise SystemExit("RootFSInstaller install-state field anchor mismatch")
    source = source.replace(old_field, new_field, 1)

old_start = '    public static void install(final MainActivity activity) {' + chr(10)
new_start = old_start + """        synchronized (RootFSInstaller.class) {
            if (installInProgress) return;
            installInProgress = true;
        }
"""
if "if (installInProgress) return;" not in source:
    if source.count(old_start) != 1:
        raise SystemExit("RootFSInstaller install method anchor mismatch")
    source = source.replace(old_start, new_start, 1)

old_finish = """            if (success) {
                rootFS.createRFSVersionFile(LATEST_VERSION);
                resetContainerRFSVersions(activity);
            }
            else AppUtils.showToast(activity, R.string.unable_to_install_system_files);

            dialog.closeOnUiThread();"""
new_finish = """            try {
                if (success) {
                    rootFS.createRFSVersionFile(LATEST_VERSION);
                    resetContainerRFSVersions(activity);
                }
                else AppUtils.showToast(activity, R.string.unable_to_install_system_files);
            } finally {
                synchronized (RootFSInstaller.class) {
                    installInProgress = false;
                }
                dialog.closeOnUiThread();
            }"""
if new_finish not in source:
    if source.count(old_finish) != 1:
        raise SystemExit("RootFSInstaller install completion anchor mismatch")
    source = source.replace(old_finish, new_finish, 1)
rootfs_installer.write_text(source, encoding="utf-8")
rootfs_installer.write_text(source, encoding="utf-8")
PY
python3 "$ROOT_DIR/scripts/validate-upstream-containers.py"
echo "Pinned official Winlator prepared with the stock container lifecycle."
