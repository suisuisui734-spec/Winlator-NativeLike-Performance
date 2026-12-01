#!/usr/bin/env python3
"""Static contract checks for the experimental Bionic/ARM64EC source integration."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "installer": ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeInstaller.java",
    "setup": ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeSetupManager.java",
    "asset_stager": ROOT / "scripts/prepare-bionic-apk-assets.py",
    "fex": ROOT / "bionic-runtime/src/com/winlator/core/BionicFexCoreManager.java",
    "launcher": ROOT / "bionic-runtime/src/com/winlator/xenvironment/components/BionicProgramLauncherComponent.java",
    "integration": ROOT / "scripts/integrate-bionic-runtime.py",
    "prepare": ROOT / "scripts/prepare-upstream.sh",
}
for name, path in FILES.items():
    if not path.is_file():
        print(f"ERROR: missing Bionic integration source {name}: {path}", file=sys.stderr)
        sys.exit(2)

text = {name: path.read_text(encoding="utf-8") for name, path in FILES.items()}
fex_package_text = text["asset_stager"].split('"id": "fexcore-2611"', 1)[1].split("    },", 1)[0]
proton_package_text = text["asset_stager"].split('"id": "proton-arm64ec"', 1)[1].split("    },", 1)[0]
checks = {
    "one Bionic ImageFS is the app RootFS": 'new File(context.getFilesDir(), "bionic-imagefs")' in text["integration"] and "RootFS.setActiveVariant" not in text["integration"],
    "container manager uses one home directory": 'homeDir = new File(RootFS.find(context).getRootDir(), "home")' in text["integration"] and "glibcHomeDir" not in text["integration"] and "bionicHomeDir" not in text["integration"],
    "container creation follows xuser-N plus prefix workflow": 'RootFS.USER + "-" + id' in text["integration"] and "extractPrefixPack" in text["integration"] and "container.saveData()" in text["integration"],
    "Bionic setup is offline-only": "setupBundledComponentsAsync" in text["setup"] and "HttpURLConnection" not in text["setup"] and "java.net.URL" not in text["setup"],
    "runtime setup reads an APK asset manifest": 'ASSET_DIRECTORY + "manifest.json"' in text["setup"] and "context.getAssets().open" in text["setup"],
    "all three payloads are copied from APK assets": all(name in text["setup"] for name in ("bionic-imagefs", "DroidDeck-proton-11.0-14.1-arm64ec.wcp", "FEXCore-2611-ae495b971.wcp")),
    "Proton and FEXCore embedded package hashes remain pinned": "c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5" in text["setup"] and "fecfa1e86341185a91d6830371fcbc9f512a40b0fff7f3d8ed1ff0d4d55485e1" in text["setup"],
    "installer accepts only app-private file URIs for internal archive copies": '"file".equalsIgnoreCase(uri.getScheme())' in text["installer"] and "app-private cache file" in text["installer"],
    "runtime is prepared from APK assets at app startup": "setupEmbeddedBionicRuntime" in text["integration"] and "BionicRuntimeSetupManager.setupBundledComponentsAsync(this" in text["integration"],
    "Gradle preserves precompressed APK runtime assets": "noCompress += ['txz', 'wcp', 'tzst']" in text["integration"],
    "Gradle limits packaging heap and parallel workers": '"-Xmx4g -XX:MaxMetaspaceSize=1g -Dfile.encoding=UTF-8"' in text["integration"] and 'org.gradle.workers.max", "1"' in text["integration"] and 'org.gradle.parallel", "false"' in text["integration"],
    "build stages all Bionic payloads into APK assets": "prepare-bionic-apk-assets.py" in text["prepare"] and "APP_ASSETS" in text["asset_stager"] and "imagefs_bionic.txz" in text["asset_stager"],
    "automatic runtime setup manager exists": "setupRequiredComponentsAsync" in text["setup"],
    "build script fetches a Bionic ImageFS archive": "downloads.gamenative.app/imagefs_bionic.txz" in text["asset_stager"] and "r2.dev/imagefs_bionic.txz" in text["asset_stager"],
    "build script pins Proton and FEXCore size and SHA-256": "119463787" in text["asset_stager"] and "c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5" in text["asset_stager"] and "1105496" in text["asset_stager"] and "fecfa1e86341185a91d6830371fcbc9f512a40b0fff7f3d8ed1ff0d4d55485e1" in text["asset_stager"],
    "embedded assets are copied and hashed before import": "copyBundledAsset" in text["setup"] and "embedded asset SHA-256 verification failed" in text["setup"] and "awaitImport" in text["setup"],
    "no runtime network client is present": "HttpURLConnection" not in text["setup"] and "java.net.URL" not in text["setup"],
    "ImageFS and FEXCore APK assets use XZ signatures": text["asset_stager"].count('bytes.fromhex("fd377a585a00")') >= 2,
    "Proton APK asset remains Zstandard-compressed": 'bytes.fromhex("28b52ffd")' in proton_package_text,
    "FEXCore importer follows the detected archive format": "TarCompressorUtils.Type archiveType = detectType(archive)" in text["installer"] and "extractSafe(archiveType, archive, staging)" in text["installer"],
    "dual-RootFS runtime switching is removed": "RootFS.setActiveVariant" not in text["integration"] and "glibcHomeDir" not in text["integration"] and "bionicHomeDir" not in text["integration"],
    "integration copies the automatic setup manager": "BionicRuntimeSetupManager.java" in text["integration"],
    "Settings repair action reuses the embedded installer": "BTReinstallSystemFiles" in text["integration"] and "BionicRuntimeSetupManager.setupBundledComponentsAsync(context" in text["integration"],
    "installer validates native AArch64 ELF": "isAarch64Elf(runtimeWine)" in text["installer"],
    "installer rejects unsafe paths": "safeRelativePath" in text["installer"] and "unsafe path" in text["installer"],
    "installer rejects hard links": "Hard links are not accepted" in text["installer"],
    "Proton prefix pack is extracted": "extractPrefixPack" in text["installer"] and "prefixPack" in text["installer"],
    "both FEXCore DLLs are validated": "libwow64fex.dll" in text["installer"] and "libarm64ecfex.dll" in text["installer"],
    "FEX config is per-container": "writeContainerConfig" in text["fex"] and ".fex-emu" in text["fex"],
    "ARM64EC Wine is directly executed": "ProcessHelper.exec(command" in text["launcher"],
    "launcher invokes the selected native Wine path without Box64": "quote(wine.getAbsolutePath())" in text["launcher"] and "/usr/bin/box64" not in text["launcher"],
    "launcher rejects non-Bionic container": "container.isBionic()" in text["launcher"],
    "per-container variant is persisted": "containerVariant" in text["integration"],
    "Bionic container uses the standard Winlator container pattern": '"container_pattern.tzst"' in text["integration"] and "TarCompressorUtils.extract(TarCompressorUtils.Type.ZSTD" in text["integration"],
    "bundled Proton is selected automatically": "getInstalledProtonIds(context)" in text["integration"] and "protonIds.get(0)" in text["integration"],
    "manual archive import UI is removed": all(x not in text["integration"] for x in ("BTImportBionicImageFs", "BTImportArm64EcProton", "BTImportFexCore2611", "SContainerVariant")),
    "Bionic path forces WineD3D fallback": "DXWrappers.WINED3D" in text["integration"],
    "Bionic path does not select Turnip": "GraphicsDrivers.TURNIP" not in text["integration"],
    "Bionic path skips Box64 launcher": "BionicProgramLauncherComponent" in text["integration"],
}
failed = [label for label, ok in checks.items() if not ok]
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + ": " + label)
if failed:
    print(f"ERROR: {len(failed)} Bionic integration checks failed", file=sys.stderr)
    sys.exit(1)
print(f"Validated {len(checks)} Bionic source integration contracts.")
