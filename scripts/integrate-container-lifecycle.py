#!/usr/bin/env python3
"""Harden the Official Winlator container lifecycle without enabling an unverified Bionic backend."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
MODULE = APP / "app"
JAVA = MODULE / "src/main/java/com/winlator"
RES = MODULE / "src/main/res/values/strings.xml"


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def read(path: Path) -> str:
    if not path.is_file():
        fail(f"required upstream source is missing: {path}")
    return path.read_text(encoding="utf-8")


def write(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)


def replace_region(source: str, start: str, end: str, replacement: str, label: str) -> str:
    if replacement in source:
        return source
    first = source.find(start)
    last = source.find(end, first + len(start)) if first >= 0 else -1
    if first < 0 or last < 0:
        fail(f"{label}: source region not found")
    return source[:first] + replacement + source[last:]


# RootFS must not silently adopt an unrelated Bionic ImageFS just because it is
# stored under the legacy "imagefs" directory name.
rootfs_file = JAVA / "xenvironment/RootFS.java"
value = read(rootfs_file)
value = replace_once(
    value,
    '''        File legacyDir = new File(context.getFilesDir(), "imagefs");
        File rootDir = new File(context.getFilesDir(), "rootfs");
        if (legacyDir.isDirectory()) legacyDir.renameTo(rootDir);
        return new RootFS(rootDir);''',
    '''        File legacyDir = new File(context.getFilesDir(), "imagefs");
        File rootDir = new File(context.getFilesDir(), "rootfs");
        File legacyVersion = new File(legacyDir, ".winlator/.rfs_version");
        File legacyWine = new File(legacyDir, "opt/wine/bin/wine");
        // Migrate only a recognizable Official RootFS. Do not rename a Bionic
        // ImageFS into the glibc RootFS slot or let the glibc launcher consume it.
        if (!rootDir.exists() && legacyDir.isDirectory() && legacyVersion.isFile() && legacyWine.isFile()) {
            legacyDir.renameTo(rootDir);
        }
        return new RootFS(rootDir);''',
    "RootFS legacy imagefs migration guard",
)
value = replace_once(
    value,
    '''    public boolean isValid() {
        return rootDir.isDirectory() && getRFSVersionFile().exists();
    }''',
    '''    public boolean isValid() {
        if (!rootDir.isDirectory() || !getRFSVersionFile().isFile()) return false;
        try {
            if (getVersion() < 1) return false;
        }
        catch (RuntimeException e) {
            return false;
        }

        String relativeWinePath = winePath.startsWith("/") ? winePath.substring(1) : winePath;
        File wineDir = new File(rootDir, relativeWinePath);
        return new File(wineDir, "bin/wine").isFile()
            && new File(wineDir, "lib/wine/x86_64-windows").isDirectory()
            && new File(wineDir, "lib/wine/i386-windows").isDirectory()
            && new File(rootDir, "usr/lib").isDirectory()
            && new File(rootDir, "home").isDirectory();
    }''',
    "RootFS structural readiness validation",
)
write(rootfs_file, value)

# Container creation must be atomic: incomplete prefixes are staged under a
# hidden temporary name and only become visible after the pattern and config exist.
manager_file = JAVA / "container/ContainerManager.java"
value = read(manager_file)
create_method = '''    private synchronized Container createContainer(JSONObject data) {
        RootFS rootFS = RootFS.find(context);
        if (!rootFS.isValid()) return null;

        try {
            String selectedWineVersion = data.has("wineVersion")
                ? data.getString("wineVersion")
                : WineInfo.MAIN_WINE_INFO.identifier();
            boolean isMainWineVersion = WineInfo.isMainWineVersion(selectedWineVersion);

            if (isMainWineVersion) {
                if (!new File(rootFS.getRootDir(), "opt/wine/bin/wine").isFile()) return null;
            }
            else {
                WineInfo selectedWineInfo = WineInfo.fromIdentifier(context, selectedWineVersion);
                if (selectedWineInfo.path == null || !new File(selectedWineInfo.path, "bin/wine").isFile()) return null;
            }

            if (!homeDir.isDirectory() && !homeDir.mkdirs()) return null;

            int id = maxContainerId + 1;
            File containerDir = new File(homeDir, RootFS.USER+"-"+id);
            while (containerDir.exists()) {
                id++;
                containerDir = new File(homeDir, RootFS.USER+"-"+id);
            }

            File stagingDir = new File(homeDir, ".creating-"+RootFS.USER+"-"+id);
            if (stagingDir.exists()) FileUtils.delete(stagingDir);
            if (!stagingDir.mkdirs()) return null;

            data.put("id", id);
            Container container = new Container(id);
            container.setRootDir(stagingDir);
            container.loadData(data);
            if (!isMainWineVersion) container.setWineVersion(selectedWineVersion);

            if (!extractContainerPatternFile(container.getWineVersion(), stagingDir)) {
                FileUtils.delete(stagingDir);
                return null;
            }

            container.saveData();
            File configFile = new File(stagingDir, ".container");
            if (!configFile.isFile() || configFile.length() == 0) {
                FileUtils.delete(stagingDir);
                return null;
            }

            if (!stagingDir.renameTo(containerDir)) {
                FileUtils.delete(stagingDir);
                return null;
            }

            container.setRootDir(containerDir);
            maxContainerId = id;
            containers.add(container);
            return container;
        }
        catch (JSONException e) {
            return null;
        }
    }

'''
value = replace_region(value, "    private Container createContainer(JSONObject data) {", "    private void duplicateContainer(Container srcContainer) {", create_method, "atomic container creation")
write(manager_file, value)

# Never silently ignore Add while RootFS is missing or still being installed.
containers_file = JAVA / "ContainersFragment.java"
value = read(containers_file)
value = replace_once(
    value,
    '''        if (menuItem.getItemId() == R.id.menu_item_add) {
            if (!RootFS.find(getContext()).isValid()) return false;''',
    '''        if (menuItem.getItemId() == R.id.menu_item_add) {
            if (!RootFS.find(getContext()).isValid()) {
                AppUtils.showToast(getContext(), R.string.container_system_files_not_ready);
                return true;
            }''',
    "container Add readiness feedback",
)
if "import com.winlator.core.AppUtils;" not in value:
    value = replace_once(value, "import com.winlator.contentdialog.StorageInfoDialog;", "import com.winlator.contentdialog.StorageInfoDialog;\\nimport com.winlator.core.AppUtils;", "ContainersFragment AppUtils import")
write(containers_file, value)

# A failed container pattern extraction must leave the editor open and explain
# the failure instead of navigating away as though creation had succeeded.
detail_file = JAVA / "ContainerDetailFragment.java"
value = read(detail_file)
value = replace_once(
    value,
    '''                    manager.createContainerAsync(data, (container) -> {
                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();
                    });''',
    '''                    manager.createContainerAsync(data, (container) -> {
                        preloaderDialog.close();
                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                            getActivity().onBackPressed();
                        }
                        else {
                            AppUtils.showToast(context, R.string.container_creation_failed);
                        }
                    });''',
    "container creation failure feedback",
)
write(detail_file, value)

# Guard the launch path against stale/deleted IDs, invalid filesystems, and
# removed custom Wine runtimes instead of dereferencing a null Container.
display_file = JAVA / "XServerDisplayActivity.java"
value = read(display_file)
value = replace_once(
    value,
    '''        rootFS = RootFS.find(this);

        if (!isGenerateWineprefix()) {
            ContainerManager containerManager = new ContainerManager(this);
            container = containerManager.getContainerById(getIntent().getIntExtra("container_id", 0));
            containerManager.activateContainer(container);''',
    '''        rootFS = RootFS.find(this);

        if (!isGenerateWineprefix()) {
            if (!rootFS.isValid()) {
                AppUtils.showToast(this, R.string.container_system_files_not_ready);
                finish();
                return;
            }

            ContainerManager containerManager = new ContainerManager(this);
            container = containerManager.getContainerById(getIntent().getIntExtra("container_id", 0));
            if (container == null || !container.getRootDir().isDirectory() || !container.getConfigFile().isFile()) {
                AppUtils.showToast(this, R.string.container_not_found);
                finish();
                return;
            }
            containerManager.activateContainer(container);''',
    "container launch filesystem and ID guard",
)
value = replace_once(
    value,
    '''            if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);

            String shortcutPath''',
    '''            if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);
            String activeWinePath = rootFS.getWinePath().startsWith("/")
                ? rootFS.getWinePath().substring(1)
                : rootFS.getWinePath();
            if (!new File(rootFS.getRootDir(), activeWinePath+"/bin/wine").isFile()) {
                AppUtils.showToast(this, R.string.container_wine_runtime_missing);
                finish();
                return;
            }

            String shortcutPath''',
    "container selected Wine runtime launch guard",
)
write(display_file, value)

# Add clear, localised base strings without changing the Official app namespace.
strings = read(RES)
for name, text in [
    ("container_system_files_not_ready", "System files are not ready. Wait for installation to finish, then try again."),
    ("container_creation_failed", "Container creation failed. Check the system files and selected Wine runtime, then try again."),
    ("container_not_found", "This container could not be found. Return to the container list and try again."),
    ("container_wine_runtime_missing", "The Wine runtime selected for this container is missing or incomplete."),
]:
    marker = f'<string name="{name}">'
    if marker not in strings:
        anchor = '    <string name="unable_to_install_system_files">Unable to install system files</string>'
        strings = replace_once(strings, anchor, anchor + f'\\n    <string name="{name}">{text}</string>', f"string resource {name}")
write(RES, strings)

# Verify that all guards are present in the exact sources that Gradle compiles.
checks = {
    "Bionic ImageFS is not blindly renamed to RootFS": "legacyVersion.isFile() && legacyWine.isFile()" in read(rootfs_file),
    "RootFS structural validation": 'new File(wineDir, "bin/wine").isFile()' in read(rootfs_file),
    "container prefix staging": '".creating-"+RootFS.USER+"-"+id' in read(manager_file),
    "container config persisted before promotion": 'configFile.length() == 0' in read(manager_file) and 'stagingDir.renameTo(containerDir)' in read(manager_file),
    "container creation failure is visible": "R.string.container_creation_failed" in read(detail_file),
    "invalid container IDs are guarded on launch": "R.string.container_not_found" in read(display_file),
    "missing custom Wine runtime is guarded": "R.string.container_wine_runtime_missing" in read(display_file),
    "Add action explains unready filesystem": "R.string.container_system_files_not_ready" in read(containers_file),
}
for label, passed in checks.items():
    if not passed:
        fail(f"container lifecycle verification failed: {label}")

print("Integrated Official Winlator container lifecycle guards.")
print("Verified: RootFS readiness, atomic container creation, persisted config, visible errors, guarded launch, and Bionic ImageFS migration isolation.")
