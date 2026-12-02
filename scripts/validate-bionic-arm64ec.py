#!/usr/bin/env python3
"""Validate real Bionic/ARM64EC create, install, prefix and launch integration."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(sys.argv[1]).resolve()
APP = ROOT / "app/src/main/java/com/winlator/cmod"

def read(relative: str) -> str:
    path = APP / relative
    if not path.is_file():
        raise SystemExit(f"ERROR: required Bionic source file missing: {relative}")
    return path.read_text(encoding="utf-8")

downloader = read("contents/WineDownloader.java")
contents = read("contents/ContentsManager.java")
wine_info = read("core/WineInfo.java")
container_manager = read("container/ContainerManager.java")
detail = read("ContainerDetailFragment.java")
launcher = read("xenvironment/components/GuestProgramLauncherComponent.java")
containers_fragment = read("ContainersFragment.java")
image_fs = read("xenvironment/ImageFs.java")
installer = read("xenvironment/ImageFsInstaller.java")
gradle = (ROOT / "app/build.gradle").read_text(encoding="utf-8")

checks = {
    "standard APK uses the NativeLike Performance package ID": 'applicationId "com.winlator.nativelikeperformance"' in gradle,
    "standard APK label is Winlator NativeLike Performance": 'resValue "string", "app_name", "Winlator NativeLike Performance"' in gradle,
    "standard APK no longer uses the Winlator Mali package ID": 'applicationId "com.winlator.mali"' not in gradle,
    "Bionic ImageFs is the active filesystem model": "class ImageFs" in image_fs and "getRootDir()" in image_fs,
    "first-launch ImageFs installer exists": "installIfNeeded" in installer and "imagefs" in installer.lower(),
    "runtime manager fetches the latest GameNative release": "api.github.com/repos/GameNative/proton-wine/releases/latest" in downloader,
    "runtime manager selects only the CMOD ARM64EC WCP.XZ asset": 'proton-wine-' in downloader and '-arm64ec.wcp.xz' in downloader,
    "runtime manager requires published SHA-256": 'asset.optString("digest"' in downloader and 'sha256:' in downloader,
    "runtime bytes are hashed before extraction": "actual.equalsIgnoreCase(option.expectedSha256)" in downloader and downloader.index("actual.equalsIgnoreCase(option.expectedSha256)") < downloader.index("extraContentFile(Uri.fromFile(wcpFile)"),
    "downloaded ARM64EC runtime gets a canonical Proton ID": "canonicalWineVersion" in contents and 'profile.type = ContentProfile.ContentType.CONTENT_TYPE_PROTON' in contents,
    "XZ WCP extraction is supported": "TarCompressorUtils.Type.XZ" in contents,
    "direct /opt runtime installs are not moved a second time": "profile.installedDirect" in contents and "callback.onSucceed(profile)" in contents,
    "WineInfo detects ARM64EC identifiers": "arm64ec" in wine_info and "isArm64EC()" in wine_info,
    "container creation uses the selected runtime's own prefix": "extractContainerPatternFile(container, container.getWineVersion(), contentsManager" in container_manager,
    "container creation verifies the real Wine binary and prefix pack": 'new File(selectedWine.path, "bin/wine")' in container_manager and "hasPrefixPack" in container_manager,
    "container editor displays actual manager creation errors": "manager.getLastCreateError()" in detail,
    "container list reloads persisted ImageFs containers on resume": "public void onResume()" in containers_fragment and "manager = new ContainerManager(getContext())" in containers_fragment and "loadContainersList();" in containers_fragment,
    "ARM64EC start installs the selected FEXCore files": "extractEmulatorsDlls()" in launcher and "contentsManager.applyContent(profile)" in launcher,
    "FEXCore unixlib is synchronized with the selected component": "reconcileFexUnixlib(fexcoreVersion)" in launcher and '"libarm64ecfex.so"' in launcher,
    "ARM64EC Wine executes directly without Box64": 'command = winePath + "/" + guestExecutable' in launcher and 'HODLL", "libwow64fex.dll"' in launcher,
    "ARM64EC prefix update uses native Wine, not Box64": 'wineInfo.isArm64EC() ? winePath + "/wine" : imageFs.getBinDir() + "/box64 wine"' in launcher,
}

failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS" if ok else "FAIL") + ": " + name)
if failed:
    raise SystemExit(f"ERROR: {len(failed)} Bionic/ARM64EC contracts failed")
print(f"Validated {len(checks)} Bionic/ARM64EC runtime contracts.")
