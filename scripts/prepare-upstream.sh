#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
UPSTREAM_DIR="$ROOT_DIR/upstream/winlator"
APP_DIR="$UPSTREAM_DIR/app"
EXPECTED_UPSTREAM_COMMIT="30aafbdb9eea47b92669201621e03cd2cf04540d"
EXPECTED_APP_COMMIT="a030f552f452158a2db64fdb32b490fa19c0b48d"

fail() { echo "ERROR: $*" >&2; exit 1; }
[ -d "$UPSTREAM_DIR/.git" ] || [ -f "$UPSTREAM_DIR/.git" ] || fail "upstream submodule missing"
[ -d "$APP_DIR" ] || fail "app submodule missing"
[ "$(git -C "$UPSTREAM_DIR" rev-parse HEAD)" = "$EXPECTED_UPSTREAM_COMMIT" ] || fail "wrong upstream Winlator pin"
[ "$(git -C "$APP_DIR" rev-parse HEAD)" = "$EXPECTED_APP_COMMIT" ] || fail "wrong upstream app pin"

python3 - <<'PY'
from pathlib import Path

APP = Path("upstream/winlator/app/app/src/main/java/com/winlator")

def replace_once(path: Path, old: str, new: str, label: str) -> str:
    source = path.read_text(encoding="utf-8")
    count = source.count(old)
    if count == 0:
        if new in source:
            return source
        raise SystemExit(f"ERROR: {label}: source anchor missing")
    if count != 1:
        raise SystemExit(f"ERROR: {label}: expected one anchor, found {count}")
    source = source.replace(old, new, 1)
    path.write_text(source, encoding="utf-8")
    return source

# Keep the stock Winlator lifecycle. Only repair the plus-button feedback/retry
# and the cached list refresh, not container creation/prefix/launch internals.
fragment = APP / "ContainersFragment.java"
replace_once(fragment,
    "import android.widget.PopupMenu;\n",
    "import android.widget.PopupMenu;\nimport android.widget.Toast;\n",
    "ContainersFragment Toast import")
replace_once(fragment,
    "import com.winlator.xenvironment.RootFS;\n",
    "import com.winlator.xenvironment.RootFS;\nimport com.winlator.xenvironment.RootFSInstaller;\n",
    "ContainersFragment stock RootFS installer import")
replace_once(fragment,
    "            if (!RootFS.find(getContext()).isValid()) return false;\n",
    """            RootFS rootFS = RootFS.find(getContext());
            if (!rootFS.isValid() || rootFS.getVersion() < RootFSInstaller.LATEST_VERSION) {
                MainActivity activity = (MainActivity)getActivity();
                if (activity != null) {
                    Toast.makeText(activity, "System files are missing or incomplete. Setup will retry.", Toast.LENGTH_LONG).show();
                    RootFSInstaller.installIfNeeded(activity);
                }
                return true;
            }
""",
    "ContainersFragment plus RootFS recovery")
replace_once(fragment,
    """    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();
        recyclerView.setAdapter(new ContainersAdapter(containers));
        if (containers.isEmpty()) emptyTextView.setVisibility(View.VISIBLE);
    }""",
    """    @Override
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
    }""",
    "ContainersFragment refresh and empty-state")

# Keep stock ContainerManager and prefix extraction. Report null failure to user
# instead of silently exiting the detail screen.
detail = APP / "ContainerDetailFragment.java"
replace_once(detail,
    "import android.widget.TextView;\n",
    "import android.widget.TextView;\nimport android.widget.Toast;\n",
    "ContainerDetailFragment Toast import")
replace_once(detail,
    """                    manager.createContainerAsync(data, (container) -> {
                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();
                    });""",
    """                    manager.createContainerAsync(data, (container) -> {
                        preloaderDialog.close();
                        if (container == null) {
                            Toast.makeText(context,
                                    "Container creation failed. Check system files, free storage, and Wine pattern.",
                                    Toast.LENGTH_LONG).show();
                            return;
                        }
                        this.container = container;
                        saveWineRegistryKeys(view);
                        getActivity().onBackPressed();
                    });""",
    "ContainerDetailFragment stock create result feedback")

# Protect first-run RootFS extraction from duplicate requests. Installation
# behavior remains the upstream extraction routine; no runtime payload changes.
installer = APP / "xenvironment/RootFSInstaller.java"
replace_once(installer,
    '    public static final String FILENAME = "rootfs.tzst";\n',
    '    public static final String FILENAME = "rootfs.tzst";\n    private static volatile boolean installInProgress = false;\n',
    "RootFSInstaller in-progress state")
replace_once(installer,
    "    public static void install(final MainActivity activity) {\n",
    """    public static void install(final MainActivity activity) {
        synchronized (RootFSInstaller.class) {
            if (installInProgress) return;
            installInProgress = true;
        }
""",
    "RootFSInstaller single-flight start")
replace_once(installer,
    """        Executors.newSingleThreadExecutor().execute(() -> {
            clearRootDir(rootDir);""",
    """        Executors.newSingleThreadExecutor().execute(() -> {
            try {
                clearRootDir(rootDir);""",
    "RootFSInstaller guarded worker start")
replace_once(installer,
    """            if (success) {
                rootFS.createRFSVersionFile(LATEST_VERSION);
                resetContainerRFSVersions(activity);
            }
            else AppUtils.showToast(activity, R.string.unable_to_install_system_files);

            dialog.closeOnUiThread();
        });""",
    """                if (success) {
                    rootFS.createRFSVersionFile(LATEST_VERSION);
                    resetContainerRFSVersions(activity);
                }
                else AppUtils.showToast(activity, R.string.unable_to_install_system_files);
            } catch (Throwable error) {
                android.util.Log.e("RootFSInstaller", "RootFS extraction failed", error);
                AppUtils.showToast(activity, R.string.unable_to_install_system_files);
            } finally {
                synchronized (RootFSInstaller.class) {
                    installInProgress = false;
                }
                dialog.closeOnUiThread();
            }
        });""",
    "RootFSInstaller worker cleanup and failure handling")
PY

python3 "$ROOT_DIR/scripts/validate-upstream-containers.py"
echo "Prepared pinned official Winlator with minimal container recovery patches."
