#!/usr/bin/env python3
"""Integrate optional multi-version Wine management into the pinned Winlator app."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
WINE_INSTALLER = APP / "app/src/main/java/com/winlator/core/WineInstaller.java"
SETTINGS = APP / "app/src/main/java/com/winlator/SettingsFragment.java"
SETTINGS_LAYOUT = APP / "app/src/main/res/layout/settings_fragment.xml"
STRINGS = APP / "app/src/main/res/values/strings.xml"
CONTAINER_DETAIL = APP / "app/src/main/java/com/winlator/ContainerDetailFragment.java"
CONTAINER_MANAGER = APP / "app/src/main/java/com/winlator/container/ContainerManager.java"
XSERVER_ACTIVITY = APP / "app/src/main/java/com/winlator/XServerDisplayActivity.java"


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label} anchor expected exactly once, found {count}; refusing an unsafe edit")
    return source.replace(old, new, 1)


for required in (WINE_INSTALLER, SETTINGS, SETTINGS_LAYOUT, STRINGS,
                 CONTAINER_DETAIL, CONTAINER_MANAGER, XSERVER_ACTIVITY):
    if not required.is_file():
        fail(f"required upstream source is missing: {required}")

# Keep Winlator's native Wine manager and per-container Wine version selector.
# Only improve the installer so both common tar compression formats are accepted
# and Box64 resolves libraries from the runtime being tested.
wine = WINE_INSTALLER.read_text(encoding="utf-8")
wine = replace_once(
    wine,
    "import java.io.File;\n",
    "import java.io.File;\nimport java.io.InputStream;\n",
    "WineInstaller input stream import",
)

old_extract = """    public static void extractWineFileForInstallAsync(Context context, Uri uri, Callback<File> callback) {
        Executors.newSingleThreadExecutor().execute(() -> {
            File destination = new File(RootFS.find(context).getInstalledWineDir(), "/preinstall/wine");
            FileUtils.delete(destination);
            destination.mkdirs();
            boolean success = TarCompressorUtils.extract(TarCompressorUtils.Type.XZ, context, uri, destination);
            if (!success) FileUtils.delete(destination);
            if (callback != null) callback.call(success ? destination : null);
        });
    }"""
new_extract = """    private static TarCompressorUtils.Type detectWineArchiveType(Context context, Uri uri) {
        try (InputStream input = context.getContentResolver().openInputStream(uri)) {
            if (input == null) return null;
            byte[] magic = new byte[6];
            int offset = 0;
            while (offset < magic.length) {
                int count = input.read(magic, offset, magic.length - offset);
                if (count < 0) break;
                offset += count;
            }

            // XZ: FD 37 7A 58 5A 00; Zstandard: 28 B5 2F FD.
            if (offset >= 6 && (magic[0] & 0xff) == 0xfd && magic[1] == 0x37
                    && magic[2] == 0x7a && magic[3] == 0x58 && magic[4] == 0x5a
                    && magic[5] == 0x00) {
                return TarCompressorUtils.Type.XZ;
            }
            if (offset >= 4 && magic[0] == 0x28 && (magic[1] & 0xff) == 0xb5
                    && (magic[2] & 0xff) == 0x2f && (magic[3] & 0xff) == 0xfd) {
                return TarCompressorUtils.Type.ZSTD;
            }
        }
        catch (Exception ignored) {}
        return null;
    }

    public static void extractWineFileForInstallAsync(Context context, Uri uri, Callback<File> callback) {
        Executors.newSingleThreadExecutor().execute(() -> {
            File destination = new File(RootFS.find(context).getInstalledWineDir(), "/preinstall/wine");
            FileUtils.delete(destination);
            destination.mkdirs();
            TarCompressorUtils.Type archiveType = detectWineArchiveType(context, uri);
            boolean success = archiveType != null
                    && TarCompressorUtils.extract(archiveType, context, uri, destination);
            if (!success) FileUtils.delete(destination);
            if (callback != null) callback.call(success ? destination : null);
        });
    }"""
wine = replace_once(wine, old_extract, new_extract, "generic XZ/ZSTD Wine archive import")

old_probe = """        RootFS rootFS = RootFS.find(context);
        File rootDir = rootFS.getRootDir();
        String wineBinPath = wineBin64.isFile() ? wineBin64.getPath() : wineBin.getPath();
        final String winePath = wineDir.getPath();"""
new_probe = """        RootFS rootFS = RootFS.find(context);
        File rootDir = rootFS.getRootDir();
        // Use the candidate runtime's bin directory and private Unix libraries
        // while checking its version. Do not accidentally probe the base Wine.
        rootFS.setWinePath(wineDir.getPath());
        String wineBinPath = wineBin64.isFile() ? wineBin64.getPath() : wineBin.getPath();
        final String winePath = wineDir.getPath();"""
wine = replace_once(wine, old_probe, new_probe, "candidate runtime PATH")

old_launcher = """        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();
        guestProgramLauncherComponent.setGuestExecutable(wineBinPath+" --version");
        guestProgramLauncherComponent.setTerminationCallback((status) -> {
            callback.call(wineInfoRef.get());
            ProcessHelper.removeDebugCallback(debugCallback);
        });"""
new_launcher = """        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();
        guestProgramLauncherComponent.setGuestExecutable(wineBinPath+" --version");

        // Box64 searches its own ELF libraries via BOX64_LD_LIBRARY_PATH.
        // Include candidate Wine libraries first, then common x86-64 RootFS
        // library directories. This keeps custom Wine/Proton-derived builds
        // from failing when ntdll.so is loaded from a non-default location.
        EnvVars probeEnvVars = new EnvVars();
        File[] libraryDirectories = new File[] {
                new File(wineDir, "lib/wine/x86_64-unix"),
                new File(wineDir, "lib"),
                new File(rootDir, "lib/x86_64-linux-gnu"),
                new File(rootDir, "usr/lib/x86_64-linux-gnu"),
                new File(rootDir, "usr/lib"),
                new File(rootDir, "lib"),
                new File(rootDir, "lib64")
        };
        StringBuilder box64LibraryPath = new StringBuilder();
        for (File directory : libraryDirectories) {
            if (!directory.isDirectory()) continue;
            if (box64LibraryPath.length() > 0) box64LibraryPath.append(File.pathSeparator);
            box64LibraryPath.append(directory.getAbsolutePath());
        }
        if (box64LibraryPath.length() > 0) {
            probeEnvVars.put("BOX64_LD_LIBRARY_PATH", box64LibraryPath.toString());
            guestProgramLauncherComponent.setEnvVars(probeEnvVars);
        }

        guestProgramLauncherComponent.setTerminationCallback((status) -> {
            callback.call(wineInfoRef.get());
            ProcessHelper.removeDebugCallback(debugCallback);
        });"""
wine = replace_once(wine, old_launcher, new_launcher, "candidate runtime Box64 library search path")
WINE_INSTALLER.write_text(wine, encoding="utf-8")

# Make the stock Wine manager available in release builds but keep it optional:
# the user expands it from Settings only when they want to install/remove a
# custom runtime. Runtime management is not forced on first launch.
settings = SETTINGS.read_text(encoding="utf-8")
old_debug = """        if (MainActivity.DEBUG_MODE) {
            view.findViewById(R.id.LLWineInstallation).setVisibility(View.VISIBLE);
        }"""
new_optional_manager = """        final View wineManagerPanel = view.findViewById(R.id.LLWineInstallation);
        final TextView wineManagerToggle = view.findViewById(R.id.BTWineRuntimeManager);
        boolean showWineManager = preferences.getBoolean("show_wine_runtime_manager", false);
        wineManagerPanel.setVisibility(showWineManager ? View.VISIBLE : View.GONE);
        wineManagerToggle.setText(showWineManager ? R.string.hide_wine_runtime_manager : R.string.show_wine_runtime_manager);
        wineManagerToggle.setOnClickListener((v) -> {
            boolean show = wineManagerPanel.getVisibility() != View.VISIBLE;
            wineManagerPanel.setVisibility(show ? View.VISIBLE : View.GONE);
            wineManagerToggle.setText(show ? R.string.hide_wine_runtime_manager : R.string.show_wine_runtime_manager);
            preferences.edit().putBoolean("show_wine_runtime_manager", show).apply();
        });"""
settings = replace_once(settings, old_debug, new_optional_manager, "optional Wine manager visibility")
SETTINGS.write_text(settings, encoding="utf-8")

layout = SETTINGS_LAYOUT.read_text(encoding="utf-8")
layout_anchor = """                    <LinearLayout
                        android:id="@+id/LLWineInstallation"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="vertical"
                        android:visibility="gone">"""
layout_replacement = """                    <Button
                        style="@style/ButtonNeutral"
                        android:id="@+id/BTWineRuntimeManager"
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:layout_marginTop="8dp"
                        android:text="@string/show_wine_runtime_manager" />

                    <LinearLayout
                        android:id="@+id/LLWineInstallation"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="vertical"
                        android:visibility="gone">"""
layout = replace_once(layout, layout_anchor, layout_replacement, "optional Wine manager button")
SETTINGS_LAYOUT.write_text(layout, encoding="utf-8")

strings = STRINGS.read_text(encoding="utf-8")
added_strings = """    <string name="show_wine_runtime_manager">Show optional Wine Runtime Manager</string>
    <string name="hide_wine_runtime_manager">Hide Wine Runtime Manager</string>
"""
strings = replace_once(strings, "</resources>", added_strings + "</resources>", "optional Wine manager strings")
STRINGS.write_text(strings, encoding="utf-8")

# Assert the upstream selector, persistence, prefix selection and launch wiring
# are intact: the manager's installed runtimes must be visible to containers.
detail = CONTAINER_DETAIL.read_text(encoding="utf-8")
if "WineInstaller.getInstalledWineInfos(context)" not in detail:
    fail("Container settings no longer load all installed Wine runtimes")
if 'data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier())' not in detail:
    fail("Container creation no longer saves the selected Wine runtime")
manager = CONTAINER_MANAGER.read_text(encoding="utf-8")
if "extractContainerPatternFile(container.getWineVersion(), containerDir)" not in manager:
    fail("Container creation no longer extracts the selected runtime's prefix pattern")
xserver = XSERVER_ACTIVITY.read_text(encoding="utf-8")
if "WineInfo.fromIdentifier(this, wineVersion)" not in xserver or "rootFS.setWinePath(wineInfo.path)" not in xserver:
    fail("Container startup no longer launches the runtime saved in its configuration")

# Clean up any remnants from the abandoned Wine-11-only importer integration.
old_importer = APP / "app/src/main/java/com/winlator/core/Wine11RuntimeImporter.java"
if old_importer.exists():
    old_importer.unlink()
old_bundled = APP / "app/src/main/java/com/winlator/core/BundledWineRuntimeInstaller.java"
if old_bundled.exists():
    old_bundled.unlink()
old_assets = APP / "app/src/main/assets/runtime/wine11"
if old_assets.exists():
    shutil.rmtree(old_assets)

print("Integrated optional multi-runtime Wine management.")


# Integrate the online Wine/Proton catalogue. Every downloaded catalogue item
# receives a stable unique runtime identifier, even when two packages report
# the same Wine version number.
WINE_INFO = APP / "app/src/main/java/com/winlator/core/WineInfo.java"
TAR_UTILS = APP / "app/src/main/java/com/winlator/core/TarCompressorUtils.java"
ONLINE_MANAGER_SOURCE = ROOT / "runtime-manager/src/com/winlator/core/OnlineWineRuntimeManager.java"

for required in (WINE_INFO, TAR_UTILS, ONLINE_MANAGER_SOURCE):
    if not required.is_file():
        fail(f"required online-runtime integration input is missing: {required}")

wine_info = WINE_INFO.read_text(encoding="utf-8")
wine_info = replace_once(
    wine_info,
    'private static final Pattern pattern = Pattern.compile("^wine\\\\-([0-9\\\\.]+)\\\\-?([0-9\\\\.]+)?\\\\-?(x86|x86_64)?$");',
    'private static final Pattern pattern = Pattern.compile("^wine\\\\-([0-9\\\\.]+)\\\\-?([0-9\\\\.]+)?\\\\-?(x86|x86_64)?(?:\\\\-variant\\\\-([a-z0-9][a-z0-9._-]*))?$");',
    "WineInfo runtime identifier pattern",
)
wine_info = replace_once(
    wine_info,
    "    public final String path;\n",
    "    public final String path;\n    public final String runtimeKey;\n    public final String runtimeLabel;\n",
    "WineInfo runtime metadata fields",
)
old_constructors = """    public WineInfo(String version) {
        this.version = version;
        this.subversion = null;
        this.path = null;
    }

    public WineInfo(String version, String subversion, String path) {
        this.version = version;
        this.subversion = subversion != null && !subversion.isEmpty() ? subversion : null;
        this.path = path;
    }"""
new_constructors = """    public WineInfo(String version) {
        this(version, null, null, null, null);
    }

    public WineInfo(String version, String subversion, String path) {
        this(version, subversion, path, null, null);
    }

    public WineInfo(String version, String subversion, String path, String runtimeKey, String runtimeLabel) {
        this.version = version;
        this.subversion = subversion != null && !subversion.isEmpty() ? subversion : null;
        this.path = path;
        this.runtimeKey = runtimeKey != null && !runtimeKey.isEmpty() ? runtimeKey : null;
        this.runtimeLabel = runtimeLabel != null && !runtimeLabel.isEmpty() ? runtimeLabel : null;
    }"""
wine_info = replace_once(wine_info, old_constructors, new_constructors, "WineInfo runtime-aware constructors")
wine_info = replace_once(
    wine_info,
    """        path = in.readString();
    }

    public String identifier() {
        return "wine-"+fullVersion()+(this == MAIN_WINE_INFO ? "-custom" : "");
    }""",
    """        path = in.readString();
        runtimeKey = in.readString();
        runtimeLabel = in.readString();
    }

    public String identifier() {
        return "wine-"+fullVersion()+(runtimeKey != null ? "-variant-"+runtimeKey : (this == MAIN_WINE_INFO ? "-custom" : ""));
    }

    public String containerPatternFileName() {
        String identity = runtimeKey != null ? identifier() : fullVersion();
        return "container-pattern-"+identity+".tzst";
    }""",
    "WineInfo unique identifier and prefix-pattern identity",
)
wine_info = replace_once(
    wine_info,
    'return "Wine "+fullVersion()+(this == MAIN_WINE_INFO ? " (Custom)" : "");',
    'return "Wine "+fullVersion()+(runtimeLabel != null ? " ("+runtimeLabel+")" : (runtimeKey != null ? " ("+runtimeKey+")" : (this == MAIN_WINE_INFO ? " (Custom)" : "")));',
    "WineInfo display online runtime variant",
)
wine_info = replace_once(
    wine_info,
    """        dest.writeString(path);
    }""",
    """        dest.writeString(path);
        dest.writeString(runtimeKey);
        dest.writeString(runtimeLabel);
    }""",
    "WineInfo parcel runtime metadata",
)
wine_info = replace_once(
    wine_info,
    """            String path = (new File(installedWineDir, identifier)).getPath();
            return new WineInfo(matcher.group(1), matcher.group(2), path);""",
    """            String path = (new File(installedWineDir, identifier)).getPath();
            String runtimeKey = matcher.group(4);
            String runtimeLabel = runtimeKey != null ? runtimeKey.replace('-', ' ') : null;
            return new WineInfo(matcher.group(1), matcher.group(2), path, runtimeKey, runtimeLabel);""",
    "WineInfo resolve online variant from container identifier",
)
WINE_INFO.write_text(wine_info, encoding="utf-8")

# Build a different prefix archive filename for every online package.
wine = WINE_INSTALLER.read_text(encoding="utf-8")
wine = replace_once(
    wine,
    'new File(installedWineDir, "/preinstall/container-pattern-"+wineInfo.fullVersion()+".tzst")',
    'new File(installedWineDir, "/preinstall/"+wineInfo.containerPatternFileName())',
    "unique runtime container-pattern filename",
)
WINE_INSTALLER.write_text(wine, encoding="utf-8")

# Container creation and runtime removal must address the exact selected
# package's pattern, not merely another build with the same Wine version.
manager = CONTAINER_MANAGER.read_text(encoding="utf-8")
manager = replace_once(
    manager,
    'File file = new File(installedWineDir, "container-pattern-"+wineInfo.fullVersion()+".tzst");',
    'File file = new File(installedWineDir, wineInfo.containerPatternFileName());',
    "container manager exact runtime pattern",
)
CONTAINER_MANAGER.write_text(manager, encoding="utf-8")

settings = SETTINGS.read_text(encoding="utf-8")
settings = replace_once(
    settings,
    'File containerPatternFile = new File(installedWineDir, "container-pattern-"+wineInfo.fullVersion()+".tzst");',
    'File containerPatternFile = new File(installedWineDir, wineInfo.containerPatternFileName());',
    "remove unique runtime prefix-pattern file",
)
settings = replace_once(
    settings,
    'etVersion.setText("Wine "+wineInfo.version+(wineInfo.subversion != null ? " ("+wineInfo.subversion+")" : ""));',
    'etVersion.setText(wineInfo.toString());',
    "show runtime variant label during install",
)
settings = replace_once(
    settings,
    "import com.winlator.core.WineInstaller;\n",
    "import com.winlator.core.WineInstaller;\nimport com.winlator.core.OnlineWineRuntimeManager;\n",
    "online runtime manager import",
)
settings = replace_once(
    settings,
    "        loadWineVersionSpinner(view, sWineVersion);",
    """        loadWineVersionSpinner(view, sWineVersion);
        view.findViewById(R.id.BTBrowseOnlineWineRuntime).setOnClickListener((v) ->
                OnlineWineRuntimeManager.show(getActivity(), wineInfo -> {
                    Activity activity = getActivity();
                    if (activity != null && wineInfo != null) {
                        activity.runOnUiThread(() -> showWineInstallDialog(wineInfo));
                    }
                }));""",
    "online runtime browse button click",
)
SETTINGS.write_text(settings, encoding="utf-8")

layout = SETTINGS_LAYOUT.read_text(encoding="utf-8")
layout = replace_once(
    layout,
    """                        <TextView
                            android:layout_width="wrap_content"
                            android:layout_height="wrap_content"
                            android:text="@string/wine_version" />""",
    """                        <Button
                            style="@style/ButtonNeutral"
                            android:id="@+id/BTBrowseOnlineWineRuntime"
                            android:layout_width="match_parent"
                            android:layout_height="wrap_content"
                            android:layout_marginBottom="8dp"
                            android:text="@string/browse_online_wine_runtimes" />

                        <TextView
                            android:layout_width="wrap_content"
                            android:layout_height="wrap_content"
                            android:text="@string/wine_version" />""",
    "online Wine runtime catalogue button",
)
SETTINGS_LAYOUT.write_text(layout, encoding="utf-8")

strings = STRINGS.read_text(encoding="utf-8")
strings = replace_once(
    strings,
    "</resources>",
    """    <string name="browse_online_wine_runtimes">Browse online Wine / Proton runtimes</string>
</resources>""",
    "online Wine runtime string",
)
STRINGS.write_text(strings, encoding="utf-8")

# WCP files are downloaded from a third-party catalogue. Reject absolute paths,
# traversal entries, escaping symlinks, and special tar entries during extraction.
tar_utils = TAR_UTILS.read_text(encoding="utf-8")
old_extract_method = """    private static boolean extract(Type type, InputStream source, File destination, OnExtractFileListener onExtractFileListener) {
        if (source == null) return false;
        try (InputStream inStream = getCompressorInputStream(type, source);
             ArchiveInputStream tar = new TarArchiveInputStream(inStream)) {
            TarArchiveEntry entry;
            while ((entry = (TarArchiveEntry)tar.getNextEntry()) != null) {
                if (!tar.canReadEntryData(entry)) continue;
                File file = new File(destination, entry.getName());

                if (onExtractFileListener != null) {
                    file = onExtractFileListener.onExtractFile(file, entry.getSize());
                    if (file == null) continue;
                }

                if (entry.isDirectory()) {
                    if (!file.isDirectory()) file.mkdirs();
                }
                else {
                    if (entry.isSymbolicLink()) {
                        FileUtils.symlink(entry.getLinkName(), file.getAbsolutePath());
                    }
                    else {
                        try (BufferedOutputStream outStream = new BufferedOutputStream(new FileOutputStream(file), StreamUtils.BUFFER_SIZE)) {
                            if (!StreamUtils.copy(tar, outStream)) return false;
                        }
                    }
                }

                FileUtils.chmod(file, 0771);
            }
            return true;
        }
        catch (IOException e) {
            return false;
        }
    }"""
new_extract_method = """    private static boolean isInsideExtractionRoot(String rootPath, String candidatePath) {
        return candidatePath.equals(rootPath) || candidatePath.startsWith(rootPath + File.separator);
    }

    private static boolean extract(Type type, InputStream source, File destination, OnExtractFileListener onExtractFileListener) {
        if (source == null) return false;
        try {
            if (!destination.isDirectory() && !destination.mkdirs()) return false;
            final String rootPath = destination.getCanonicalPath();
            try (InputStream inStream = getCompressorInputStream(type, source);
                 ArchiveInputStream tar = new TarArchiveInputStream(inStream)) {
                TarArchiveEntry entry;
                while ((entry = (TarArchiveEntry)tar.getNextEntry()) != null) {
                    if (!tar.canReadEntryData(entry)) return false;

                    String entryName = entry.getName();
                    if (entryName == null || entryName.isEmpty()
                            || entryName.startsWith("/") || entryName.indexOf('\\\\') >= 0) return false;

                    File file = new File(destination, entryName);
                    if (!isInsideExtractionRoot(rootPath, file.getCanonicalPath())) return false;

                    if (onExtractFileListener != null) {
                        file = onExtractFileListener.onExtractFile(file, entry.getSize());
                        if (file == null) continue;
                        if (!isInsideExtractionRoot(rootPath, file.getCanonicalPath())) return false;
                    }

                    File parent = file.getParentFile();
                    if (parent != null && !parent.isDirectory() && !parent.mkdirs()) return false;

                    if (entry.isDirectory()) {
                        if (!file.isDirectory() && !file.mkdirs()) return false;
                    }
                    else if (entry.isSymbolicLink()) {
                        String linkName = entry.getLinkName();
                        if (linkName == null || linkName.isEmpty() || linkName.startsWith("/")
                                || linkName.indexOf('\\\\') >= 0) return false;
                        String linkTarget = new File(parent != null ? parent : destination, linkName).getCanonicalPath();
                        if (!isInsideExtractionRoot(rootPath, linkTarget)) return false;
                        if (file.exists() || FileUtils.isSymlink(file)) file.delete();
                        FileUtils.symlink(linkName, file.getAbsolutePath());
                        if (!FileUtils.isSymlink(file)) return false;
                    }
                    else if (entry.isFile()) {
                        try (BufferedOutputStream outStream = new BufferedOutputStream(new FileOutputStream(file), StreamUtils.BUFFER_SIZE)) {
                            if (!StreamUtils.copy(tar, outStream)) return false;
                        }
                    }
                    else {
                        // Do not create devices, FIFOs, hard links or other special files.
                        return false;
                    }

                    FileUtils.chmod(file, 0771);
                }
            }
            return true;
        }
        catch (IOException e) {
            return false;
        }
    }"""
tar_utils = replace_once(tar_utils, old_extract_method, new_extract_method, "safe Wine runtime archive extraction")
TAR_UTILS.write_text(tar_utils, encoding="utf-8")

online_destination = APP / "app/src/main/java/com/winlator/core/OnlineWineRuntimeManager.java"
online_destination.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(ONLINE_MANAGER_SOURCE, online_destination)

# Assert the complete relationship: catalogue install -> unique Wine ID ->
# selected container -> package-specific pattern -> matching Wine launch path.
detail = CONTAINER_DETAIL.read_text(encoding="utf-8")
if "WineInstaller.getInstalledWineInfos(context)" not in detail:
    fail("Container settings no longer load all installed Wine runtimes")
if 'data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier())' not in detail:
    fail("Container creation no longer saves the selected Wine runtime")
manager = CONTAINER_MANAGER.read_text(encoding="utf-8")
if "wineInfo.containerPatternFileName()" not in manager:
    fail("Container creation no longer extracts the selected runtime's own prefix pattern")
xserver = XSERVER_ACTIVITY.read_text(encoding="utf-8")
if "WineInfo.fromIdentifier(this, wineVersion)" not in xserver or "rootFS.setWinePath(wineInfo.path)" not in xserver:
    fail("Container startup no longer launches the runtime saved in its configuration")

print("Integrated the online Wine/Proton runtime catalogue.")
print("GitHub release SHA-256 is checked before a package is extracted.")
print("Each online package receives a unique Wine ID and container-pattern file.")

print("Manual XZ/Zstandard Wine archives are supported by the built-in manager.")
print("All installed compatible Wine runtimes remain selectable when creating containers.")
print("Container creation and startup keep using the selected runtime's prefix pattern and Wine path.")

# Duplicated containers must retain their selected runtime as well. The upstream
# duplicate flow copies the prefix files but otherwise falls back to Main Wine.
manager = CONTAINER_MANAGER.read_text(encoding="utf-8")
manager = replace_once(
    manager,
    '        dstContainer.setName(srcContainer.getName()+" ("+context.getString(R.string.copy)+")");',
    '        dstContainer.setName(srcContainer.getName()+" ("+context.getString(R.string.copy)+")");\n        dstContainer.setWineVersion(srcContainer.getWineVersion());',
    "preserve runtime when duplicating a container",
)
CONTAINER_MANAGER.write_text(manager, encoding="utf-8")
if "dstContainer.setWineVersion(srcContainer.getWineVersion())" not in manager:
    fail("Duplicated containers do not preserve the selected Wine runtime")

