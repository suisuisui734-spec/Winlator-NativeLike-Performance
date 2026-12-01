#!/usr/bin/env python3
"""Integrate a manual Wine 11 import flow into the pinned Winlator app source."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
RUNTIME_SOURCE = ROOT / "runtime-bundle" / "src" / "com" / "winlator" / "core" / "Wine11RuntimeImporter.java"

WINE_INSTALLER = APP / "app/src/main/java/com/winlator/core/WineInstaller.java"
CONTAINER_DETAIL = APP / "app/src/main/java/com/winlator/ContainerDetailFragment.java"
SETTINGS = APP / "app/src/main/java/com/winlator/SettingsFragment.java"
SETTINGS_LAYOUT = APP / "app/src/main/res/layout/settings_fragment.xml"
STRINGS = APP / "app/src/main/res/values/strings.xml"

def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")

def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label} anchor expected exactly once, found {count}; refusing an unsafe edit")
    return source.replace(old, new, 1)

for required in (RUNTIME_SOURCE, WINE_INSTALLER, CONTAINER_DETAIL, SETTINGS, SETTINGS_LAYOUT, STRINGS):
    if not required.is_file():
        fail(f"required integration input is missing: {required}")

# Keep the project requirement: only the separately installed Wine 11.0 is
# exposed in the runtime selector. The upstream built-in Wine remains untouched.
wine_text = WINE_INSTALLER.read_text(encoding="utf-8")
installed_method_old = """    public static ArrayList<WineInfo> getInstalledWineInfos(Context context) {
        ArrayList<WineInfo> wineInfos = new ArrayList<>();
        wineInfos.add(WineInfo.MAIN_WINE_INFO);
        File installedWineDir = RootFS.find(context).getInstalledWineDir();

        File[] files = installedWineDir.listFiles();
        if (files != null) {
            for (File file : files) {
                String name = file.getName();
                if (name.startsWith("wine")) wineInfos.add(WineInfo.fromIdentifier(context, name));
            }
        }

        return wineInfos;
    }"""
installed_method_new = """    public static ArrayList<WineInfo> getInstalledWineInfos(Context context) {
        ArrayList<WineInfo> wineInfos = new ArrayList<>();
        File installedWineDir = RootFS.find(context).getInstalledWineDir();
        File[] files = installedWineDir.listFiles();
        if (files != null) {
            for (File file : files) {
                String name = file.getName();
                if (!name.startsWith("wine")) continue;
                WineInfo wineInfo = WineInfo.fromIdentifier(context, name);
                if (wineInfo != null && "11.0".equals(wineInfo.fullVersion())) {
                    wineInfos.add(wineInfo);
                }
            }
        }
        return wineInfos;
    }"""
wine_text = replace_once(wine_text, installed_method_old, installed_method_new, "WineInstaller.getInstalledWineInfos")

# Make the upstream version probe use the candidate runtime PATH and its own
# x86-64 libraries. The stock launcher otherwise keeps PATH on /opt/wine and
# Box64_LD_LIBRARY_PATH on only RootFS system libraries.
probe_fields_old = """public abstract class WineInstaller {
"""
probe_fields_new = """public abstract class WineInstaller {
    private static volatile String lastWineVersionProbeOutput = "";
    private static volatile int lastWineVersionProbeExitCode = -1;

    public static String getLastWineVersionProbeOutput() {
        return lastWineVersionProbeOutput;
    }

    public static int getLastWineVersionProbeExitCode() {
        return lastWineVersionProbeExitCode;
    }
"""
wine_text = replace_once(wine_text, probe_fields_old, probe_fields_new, "WineInstaller probe diagnostics")

probe_root_old = """        RootFS rootFS = RootFS.find(context);
        File rootDir = rootFS.getRootDir();
        String wineBinPath = wineBin64.isFile() ? wineBin64.getPath() : wineBin.getPath();
        final String winePath = wineDir.getPath();

        final AtomicReference<WineInfo> wineInfoRef = new AtomicReference<>();
        Callback<String> debugCallback = (line) -> {
            Pattern pattern = Pattern.compile("^wine\\\\-([0-9\\\\.]+)\\\\-?([0-9\\\\.]+)?", Pattern.CASE_INSENSITIVE);
"""
probe_root_new = """        RootFS rootFS = RootFS.find(context);
        File rootDir = rootFS.getRootDir();

        // Direct the ordinary Winlator launcher to the imported runtime.
        rootFS.setWinePath(wineDir.getPath());
        lastWineVersionProbeOutput = "";
        lastWineVersionProbeExitCode = -1;
        final StringBuilder probeOutput = new StringBuilder();
        String wineBinPath = wineBin64.isFile() ? wineBin64.getPath() : wineBin.getPath();
        final String winePath = wineDir.getPath();

        final AtomicReference<WineInfo> wineInfoRef = new AtomicReference<>();
        Callback<String> debugCallback = (line) -> {
            synchronized (probeOutput) {
                probeOutput.append(line).append('\\n');
                if (probeOutput.length() > 8192) probeOutput.delete(0, probeOutput.length() - 8192);
            }
            Pattern pattern = Pattern.compile("^wine\\\\-([0-9\\\\.]+)\\\\-?([0-9\\\\.]+)?", Pattern.CASE_INSENSITIVE);
"""
wine_text = replace_once(wine_text, probe_root_old, probe_root_new, "WineInstaller candidate PATH and diagnostics")

probe_guest_old = """        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();
        guestProgramLauncherComponent.setGuestExecutable(wineBinPath+" --version");
        guestProgramLauncherComponent.setTerminationCallback((status) -> {
            callback.call(wineInfoRef.get());
            ProcessHelper.removeDebugCallback(debugCallback);
        });
"""
probe_guest_new = """        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();
        guestProgramLauncherComponent.setGuestExecutable(wineBinPath+" --version");

        // Box64 must be able to resolve both Wine's private Unix libraries
        // and the complete multiarch system library set from Winlator's RootFS.
        // The previous probe replaced GuestProgramLauncherComponent's default
        // BOX64_LD_LIBRARY_PATH with only /lib/x86_64-linux-gnu. On RootFS images
        // where libraries such as libunwind/libgnutls live under /usr/lib, this
        // makes dlopen(ntdll.so) fail even though ntdll.so itself was extracted.
        EnvVars probeEnvVars = new EnvVars();
        File[] box64LibraryDirs = new File[] {
                new File(wineDir, "lib/wine/x86_64-unix"),
                new File(wineDir, "lib"),
                new File(rootDir, "lib/x86_64-linux-gnu"),
                new File(rootDir, "usr/lib/x86_64-linux-gnu"),
                new File(rootDir, "usr/lib"),
                new File(rootDir, "lib"),
                new File(rootDir, "lib64")
        };
        StringBuilder box64LibraryPath = new StringBuilder();
        for (File libraryDir : box64LibraryDirs) {
            if (!libraryDir.isDirectory()) continue;
            if (box64LibraryPath.length() > 0) box64LibraryPath.append(File.pathSeparator);
            box64LibraryPath.append(libraryDir.getAbsolutePath());
        }
        if (box64LibraryPath.length() == 0) {
            callback.call(null);
            ProcessHelper.removeDebugCallback(debugCallback);
            return;
        }
        probeEnvVars.put("BOX64_LD_LIBRARY_PATH", box64LibraryPath.toString());
        // Ask Box64 to report unresolved shared objects during this one-time
        // validation so an import failure contains an actionable loader error.
        probeEnvVars.put("BOX64_LOG", "1");
        probeEnvVars.put("BOX64_DLSYM_ERROR", "1");
        guestProgramLauncherComponent.setEnvVars(probeEnvVars);

        guestProgramLauncherComponent.setTerminationCallback((status) -> {
            ProcessHelper.removeDebugCallback(debugCallback);
            synchronized (probeOutput) {
                lastWineVersionProbeOutput = probeOutput.toString();
            }
            lastWineVersionProbeExitCode = status;
            callback.call(wineInfoRef.get());
        });
"""
wine_text = replace_once(wine_text, probe_guest_old, probe_guest_new, "WineInstaller Box64 library search path")
WINE_INSTALLER.write_text(wine_text, encoding="utf-8")

# Show the selector when a single runtime exists and preselect Wine 11 only for
# new containers. Existing container selections remain unchanged.
detail_text = CONTAINER_DETAIL.read_text(encoding="utf-8")
detail_text = replace_once(
    detail_text,
    "if (wineInfos.size() > 1) loadWineVersionSpinner(view, sWineVersion, wineInfos);",
    """boolean containerUsesWine11 = !isEditMode()
                || (container != null && "11.0".equals(WineInfo.fromIdentifier(context, container.getWineVersion()).fullVersion()));
        if (!wineInfos.isEmpty() && containerUsesWine11) loadWineVersionSpinner(view, sWineVersion, wineInfos);""",
    "Wine selector visibility and existing-container preservation",
)
detail_text = replace_once(
    detail_text,
    """                    if (wineInfos.size() > 1) {
                        data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier());
                    }""",
    """                    if (!isEditMode() && !wineInfos.isEmpty()) {
                        data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier());
                    }""",
    "new-container Wine 11 persistence",
)
detail_text = replace_once(
    detail_text,
    """        view.findViewById(R.id.BTConfirm).setOnClickListener((v) -> {
            try {""",
    """        view.findViewById(R.id.BTConfirm).setOnClickListener((v) -> {
            if (!isEditMode() && wineInfos.isEmpty()) {
                AppUtils.showToast(context, R.string.wine11_install_before_container);
                return;
            }
            try {""",
    "require Wine 11 before creating new container",
)
spinner_old = """        sWineVersion.setAdapter(new ArrayAdapter<>(context, android.R.layout.simple_spinner_dropdown_item, wineInfos));
        if (isEditMode()) AppUtils.setSpinnerSelectionFromValue(sWineVersion, WineInfo.fromIdentifier(context, container.getWineVersion()).toString());"""
spinner_new = """        sWineVersion.setAdapter(new ArrayAdapter<>(context, android.R.layout.simple_spinner_dropdown_item, wineInfos));
        if (isEditMode()) {
            AppUtils.setSpinnerSelectionFromValue(sWineVersion, WineInfo.fromIdentifier(context, container.getWineVersion()).toString());
        }
        else {
            for (int i = 0; i < wineInfos.size(); i++) {
                WineInfo wineInfo = wineInfos.get(i);
                if (wineInfo != WineInfo.MAIN_WINE_INFO && "11.0".equals(wineInfo.fullVersion())) {
                    sWineVersion.setSelection(i);
                    break;
                }
            }
        }"""
detail_text = replace_once(detail_text, spinner_old, spinner_new, "new-container Wine 11 default")
CONTAINER_DETAIL.write_text(detail_text, encoding="utf-8")

# Add a regular Settings entry to choose the external manual-import package.
settings_text = SETTINGS.read_text(encoding="utf-8")
settings_text = replace_once(
    settings_text,
    "import com.winlator.core.WineInstaller;\n",
    "import com.winlator.core.WineInstaller;\nimport com.winlator.core.Wine11RuntimeImporter;\n",
    "SettingsFragment importer import",
)
settings_text = replace_once(
    settings_text,
    "    private Callback<Uri> selectWineFileCallback;\n",
    "    private static final int OPEN_WINE11_PACKAGE_REQUEST_CODE = 11;\n    private Callback<Uri> selectWineFileCallback;\n",
    "SettingsFragment request code",
)
settings_text = replace_once(
    settings_text,
    "    public void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {\n        if (requestCode == MainActivity.OPEN_FILE_REQUEST_CODE",
    """    public void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {
        if (requestCode == OPEN_WINE11_PACKAGE_REQUEST_CODE) {
            if (resultCode == Activity.RESULT_OK && data != null && data.getData() != null) {
                importWine11RuntimePackage(data.getData());
            }
            return;
        }
        if (requestCode == MainActivity.OPEN_FILE_REQUEST_CODE""",
    "SettingsFragment manual import result",
)
settings_text = replace_once(
    settings_text,
    "        preferences = PreferenceManager.getDefaultSharedPreferences(context);\n\n        final Spinner sSoundFont",
    """        preferences = PreferenceManager.getDefaultSharedPreferences(context);

        updateWine11RuntimeStatus(view);
        view.findViewById(R.id.BTImportWine11Runtime).setOnClickListener((v) -> selectWine11RuntimePackage());

        final Spinner sSoundFont""",
    "SettingsFragment runtime button initialization",
)
runtime_methods = """    private void updateWine11RuntimeStatus(View view) {
        Context context = getContext();
        if (context == null) return;

        boolean installed = false;
        for (WineInfo wineInfo : WineInstaller.getInstalledWineInfos(context)) {
            if (wineInfo != WineInfo.MAIN_WINE_INFO && "11.0".equals(wineInfo.fullVersion())) {
                installed = true;
                break;
            }
        }
        TextView status = view.findViewById(R.id.TWine11RuntimeStatus);
        status.setText(installed ? R.string.wine11_runtime_installed : R.string.wine11_runtime_not_installed);
        view.findViewById(R.id.BTImportWine11Runtime).setEnabled(!installed);
    }

    private void selectWine11RuntimePackage() {
        Context context = getContext();
        if (context == null || !RootFS.find(context).isValid()) {
            AppUtils.showToast(context, R.string.unable_to_install_wine);
            return;
        }

        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/zip", "application/octet-stream"});
        getActivity().startActivityFromFragment(this, intent, OPEN_WINE11_PACKAGE_REQUEST_CODE);
    }

    private void importWine11RuntimePackage(Uri uri) {
        final Context context = getContext();
        if (context == null) return;

        preloaderDialog.show(R.string.preparing_installation);
        Wine11RuntimeImporter.importPackageAsync(context, uri, wineInfo -> {
            preloaderDialog.closeOnUiThread();
            if (wineInfo == null) {
                String detail = Wine11RuntimeImporter.getLastError();
                AppUtils.showToast(context, "Wine 11 import failed: " + detail);
                return;
            }

            Activity activity = getActivity();
            if (activity != null) {
                activity.runOnUiThread(() -> showWineInstallDialog(wineInfo));
            }
        });
    }

"""
settings_text = replace_once(
    settings_text,
    "    private void loadWineDebugChannels(final View view, final ArrayList<String> debugChannels) {",
    runtime_methods + "    private void loadWineDebugChannels(final View view, final ArrayList<String> debugChannels) {",
    "SettingsFragment manual import methods",
)
SETTINGS.write_text(settings_text, encoding="utf-8")

layout_text = SETTINGS_LAYOUT.read_text(encoding="utf-8")
layout_anchor = """                    <View style="@style/FieldSeparator" />

                    <LinearLayout
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="horizontal"
                        android:gravity="center_horizontal">"""
runtime_layout = """                    <LinearLayout
                        android:id="@+id/LLWine11Runtime"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="vertical">

                        <View style="@style/FieldSeparator" />

                        <TextView
                            android:layout_width="wrap_content"
                            android:layout_height="wrap_content"
                            android:text="@string/wine11_runtime"
                            android:textStyle="bold" />

                        <TextView
                            android:id="@+id/TWine11RuntimeStatus"
                            android:layout_width="match_parent"
                            android:layout_height="wrap_content"
                            android:layout_marginTop="6dp"
                            android:text="@string/wine11_runtime_not_installed" />

                        <TextView
                            android:layout_width="match_parent"
                            android:layout_height="wrap_content"
                            android:layout_marginTop="4dp"
                            android:text="@string/wine11_runtime_import_help" />

                        <Button
                            style="@style/ButtonNeutral"
                            android:id="@+id/BTImportWine11Runtime"
                            android:layout_width="wrap_content"
                            android:layout_height="wrap_content"
                            android:layout_marginTop="8dp"
                            android:text="@string/import_wine11_runtime" />
                    </LinearLayout>

                    <View style="@style/FieldSeparator" />

                    <LinearLayout
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="horizontal"
                        android:gravity="center_horizontal">"""
layout_text = replace_once(layout_text, layout_anchor, runtime_layout, "SettingsFragment Wine 11 layout")
SETTINGS_LAYOUT.write_text(layout_text, encoding="utf-8")

strings_text = STRINGS.read_text(encoding="utf-8")
string_anchor = '    <string name="unable_to_install_wine">Unable to install Wine</string>\n'
new_strings = """    <string name="unable_to_install_wine">Unable to install Wine</string>
    <string name="wine11_runtime">Wine 11 Runtime</string>
    <string name="wine11_runtime_not_installed">Wine 11.0 is not installed. Import the runtime package manually.</string>
    <string name="wine11_runtime_installed">Wine 11.0 is installed and available for new containers.</string>
    <string name="wine11_runtime_import_help">Select the separate Wine 11 import ZIP. The runtime is stored in app data and is not included in the APK.</string>
    <string name="import_wine11_runtime">Install from package</string>
    <string name="wine11_runtime_import_failed">Unable to import Wine 11. Check the package, checksum, and available storage.</string>
    <string name="wine11_install_before_container">Install the Wine 11.0 runtime in Settings before creating a new container.</string>
"""
strings_text = replace_once(strings_text, string_anchor, new_strings, "Wine 11 string resources")
STRINGS.write_text(strings_text, encoding="utf-8")

# Copy only the small importer source. The runtime archive and manifest must
# remain external files and must never be put into app/src/main/assets.
destination = APP / "app/src/main/java/com/winlator/core/Wine11RuntimeImporter.java"
destination.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(RUNTIME_SOURCE, destination)

old_installer = APP / "app/src/main/java/com/winlator/core/BundledWineRuntimeInstaller.java"
if old_installer.exists():
    old_installer.unlink()

old_assets = APP / "app/src/main/assets/runtime/wine11"
if old_assets.exists():
    shutil.rmtree(old_assets)

print("Applied manual Wine 11 package import integration.")
print("No Wine 11 archive or runtime manifest is copied into APK assets.")
print("Wine prefix and container-pattern generation remain delegated to upstream WineInstaller.")
