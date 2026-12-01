#!/usr/bin/env python3
"""Apply the NativeLike bundled Wine 11 integration to the pinned Winlator app."""
from pathlib import Path
import hashlib
import json
import shutil
import sys

root = Path(__file__).resolve().parents[1]
app = root / "upstream" / "winlator" / "app"
source_class = root / "runtime-bundle" / "src" / "com" / "winlator" / "core" / "BundledWineRuntimeInstaller.java"
manifest_source = root / "runtime-bundle" / "assets" / "runtime" / "wine11" / "manifest.json"

rootfs_installer = app / "app/src/main/java/com/winlator/xenvironment/RootFSInstaller.java"
wine_installer = app / "app/src/main/java/com/winlator/core/WineInstaller.java"
container_detail = app / "app/src/main/java/com/winlator/ContainerDetailFragment.java"

for required in (source_class, manifest_source, rootfs_installer, wine_installer, container_detail):
    if not required.is_file():
        sys.exit(f"ERROR: required integration input is missing: {required}")

rootfs_text = rootfs_installer.read_text(encoding="utf-8")
if "import com.winlator.core.BundledWineRuntimeInstaller;" not in rootfs_text:
    anchor = "import com.winlator.core.AppUtils;\n"
    if rootfs_text.count(anchor) != 1:
        sys.exit("ERROR: RootFSInstaller import anchor changed; refusing an unsafe source edit")
    rootfs_text = rootfs_text.replace(anchor, anchor + "import com.winlator.core.BundledWineRuntimeInstaller;\n", 1)

success_anchor = "                resetContainerRFSVersions(activity);\n"
success_call = "                BundledWineRuntimeInstaller.installIfAvailable(activity);\n"
if success_call not in rootfs_text:
    if rootfs_text.count(success_anchor) != 1:
        sys.exit("ERROR: RootFSInstaller post-install anchor changed; refusing an unsafe source edit")
    rootfs_text = rootfs_text.replace(success_anchor, success_anchor + success_call, 1)

method_old = """    public static void installIfNeeded(final MainActivity activity) {
        RootFS rootFS = RootFS.find(activity);
        if (!rootFS.isValid() || rootFS.getVersion() < LATEST_VERSION) install(activity);
    }"""
method_new = """    public static void installIfNeeded(final MainActivity activity) {
        RootFS rootFS = RootFS.find(activity);
        if (!rootFS.isValid() || rootFS.getVersion() < LATEST_VERSION) install(activity);
        else BundledWineRuntimeInstaller.installIfAvailable(activity);
    }"""
if method_new not in rootfs_text:
    if rootfs_text.count(method_old) != 1:
        sys.exit("ERROR: RootFSInstaller installIfNeeded anchor changed; refusing an unsafe source edit")
    rootfs_text = rootfs_text.replace(method_old, method_new, 1)
rootfs_installer.write_text(rootfs_text, encoding="utf-8")

# The existing WineInstaller.generateWineprefix() is the authoritative prefix
# generation and container-pattern creation path. This integration deliberately
# reuses it instead of creating a second Wine prefix implementation.
wine_text = wine_installer.read_text(encoding="utf-8")
required_wine_anchor = "public static void generateWineprefix(WineInfo wineInfo, XEnvironment environment)"
if wine_text.count(required_wine_anchor) != 1:
    sys.exit("ERROR: upstream WineInstaller API changed; review prefix-generation integration")
if 'container-pattern-"+wineInfo.fullVersion()' not in wine_text:
    sys.exit("ERROR: upstream versioned Wine container-pattern lifecycle changed")

# Expose only the bundled Wine 11.0 runtime in the Wine selector.
# Do not offer MAIN_WINE_INFO (upstream Wine 10.10) or older Wine packages.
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
if installed_method_new not in wine_text:
    if wine_text.count(installed_method_old) != 1:
        sys.exit("ERROR: WineInstaller.getInstalledWineInfos anchor changed; refusing unsafe edit")
    wine_text = wine_text.replace(installed_method_old, installed_method_new, 1)
    wine_installer.write_text(wine_text, encoding="utf-8")

# New containers should select the bundled Wine 11.0 runtime automatically
# once it is installed. Existing containers retain their saved Wine selection.
detail_text = container_detail.read_text(encoding="utf-8")
# A single available Wine runtime must still be shown; upstream only displayed
# the selector when more than one runtime existed.
visibility_old = "if (wineInfos.size() > 1) loadWineVersionSpinner(view, sWineVersion, wineInfos);"
visibility_new = "if (!wineInfos.isEmpty()) loadWineVersionSpinner(view, sWineVersion, wineInfos);"
if visibility_new not in detail_text:
    if detail_text.count(visibility_old) != 1:
        sys.exit("ERROR: ContainerDetailFragment Wine selector visibility anchor changed")
    detail_text = detail_text.replace(visibility_old, visibility_new, 1)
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
if spinner_new not in detail_text:
    if detail_text.count(spinner_old) != 1:
        sys.exit("ERROR: ContainerDetailFragment Wine spinner anchor changed; refusing unsafe edit")
    detail_text = detail_text.replace(spinner_old, spinner_new, 1)
container_detail.write_text(detail_text, encoding="utf-8")

manifest = json.loads(manifest_source.read_text(encoding="utf-8"))
archive_source = manifest_source.parent / "wine11-runtime.tzst"
if archive_source.is_file():
    actual_hash = hashlib.sha256(archive_source.read_bytes()).hexdigest()
    if manifest.get("bundle_state") != "ready" or actual_hash.lower() != str(manifest.get("sha256", "")).lower():
        sys.exit("ERROR: Wine 11 payload exists but manifest state/SHA-256 does not validate")
elif manifest.get("bundle_state") == "ready":
    sys.exit("ERROR: manifest says Wine 11 is ready but runtime archive is missing")

# Copy app-side installer source and its manifest into the app module's assets.
java_destination = app / "app/src/main/java/com/winlator/core/BundledWineRuntimeInstaller.java"
java_destination.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(source_class, java_destination)

assets_destination = app / "app/src/main/assets/runtime/wine11"
assets_destination.mkdir(parents=True, exist_ok=True)
shutil.copyfile(manifest_source, assets_destination / "manifest.json")

archive_destination = assets_destination / "wine11-runtime.tzst"
if archive_source.is_file():
    shutil.copyfile(archive_source, archive_destination)
else:
    # A disabled manifest is valid for source-only builds; the installer is a no-op.
    archive_destination.unlink(missing_ok=True)

print("Applied bundled Wine 11 source integration.")
print("WineInstaller's upstream prefix-generation flow remains the single prefix authority.")
if not archive_source.is_file():
    print("NOTE: Wine 11 payload is not included; installer will safely retain upstream Wine.")
