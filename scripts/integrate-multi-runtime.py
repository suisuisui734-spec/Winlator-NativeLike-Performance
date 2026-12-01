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
print("Manual XZ/Zstandard Wine archives are supported by the built-in manager.")
print("All installed compatible Wine runtimes remain selectable when creating containers.")
print("Container creation and startup keep using the selected runtime's prefix pattern and Wine path.")
