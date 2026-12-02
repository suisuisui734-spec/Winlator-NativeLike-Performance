#!/usr/bin/env python3
"""Validate the NativeLike Bionic CMod source and ARM64EC runtime path."""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1]).resolve()
BASE = ROOT / "app/src/main"
JAVA = BASE / "java/com/winlator/cmod"

def read(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"ERROR: required source file missing: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")

gradle = read(ROOT / "app/build.gradle")
manifest = read(BASE / "AndroidManifest.xml")
strings = read(BASE / "res/values/strings.xml")
arrays = read(BASE / "res/values/arrays.xml")
contents_fragment = read(JAVA / "ContentsFragment.java")
downloader = read(JAVA / "contents/ProtonArm64EcDownloader.java")
contents_manager = read(JAVA / "contents/ContentsManager.java")
container_manager = read(JAVA / "container/ContainerManager.java")
wine_info = read(JAVA / "core/WineInfo.java")
launcher = read(JAVA / "xenvironment/components/GuestProgramLauncherComponent.java")
image_fs = read(JAVA / "xenvironment/ImageFs.java")
image_installer = read(JAVA / "xenvironment/ImageFsInstaller.java")
containers_fragment = read(JAVA / "ContainersFragment.java")
promotion_start = contents_manager.find("if (!getTmpDir(context).renameTo(installPath))")
promotion_success = contents_manager.find("callback.onSucceed(profile);", promotion_start)
promotion_block = contents_manager[promotion_start:promotion_success] if promotion_start >= 0 and promotion_success > promotion_start else ""
promotion_returns_on_failure = "callback.onFailed(InstallFailedReason.ERROR_UNKNOWN, null);" in promotion_block and "return;" in promotion_block
container_detail = read(JAVA / "ContainerDetailFragment.java")
layout = read(BASE / "res/layout/contents_fragment.xml")

checks = {
    "Bionic CMod application package is project-owned": 'applicationId "com.winlator.nativelikeperformance"' in gradle,
    "launcher uses the project-owned app label": 'android:label="@string/app_name"' in manifest and '<string name="app_name">Winlator NativeLike Performance</string>' in strings,
    "Mali package branding is absent": "com.winlator.mali" not in gradle and "Winlator Mali" not in strings,
    "legacy bundled Proton 9 build task and stale selector are removed": "downloadProton" not in gradle and "proton-9.0-arm64ec" not in gradle and "proton-9.0-arm64ec" not in arrays,
    "default content catalog points to a maintained Winlator-CMOD feed": "nicholasx417/WinNative-Components/main/contents.json" in read(JAVA / "contents/ContentsManager.java"),
    "content catalog validates remote records and retries the default feed": "hasUsableCatalog(String json)" in contents_fragment and "Downloader.downloadString(ContentsManager.REMOTE_PROFILES)" in contents_fragment,
    "runtime selector includes installed Wine/Proton profiles only": "isWineProfileInstalled(profile)" in container_detail and "profile.remoteUrl != null" in contents_manager,
    "installed runtime requires binary, library, and prefix pack": "binDir.isDirectory()" in contents_manager and "libDir.isDirectory()" in contents_manager and "prefixPack.isFile()" in contents_manager,
    "container creation checks selected runtime prefix before starting": "selectedWineInfo.path" in container_detail and "install_wine_runtime_first" in strings,
    "Bionic ImageFs implementation is present": "class ImageFs" in image_fs and "class ImageFsInstaller" in image_installer,
    "online manager requests the latest GameNative Proton Wine release": "GameNative/proton-wine/releases/latest" in downloader,
    "online manager selects only Winlator CMOD ARM64EC WCP.XZ": 'name.startsWith("proton-wine-")' in downloader and 'name.endsWith("-arm64ec.wcp.xz")' in downloader,
    "online manager requires and verifies published SHA-256": 'optString("digest"' in downloader and "MessageDigest.getInstance" in downloader and "SHA-256 mismatch" in downloader,
    "online download is wired into the visible Components UI": "BTLatestProtonARM64EC" in layout and "ProtonArm64EcDownloader.downloadLatestArm64Ec" in contents_fragment,
    "failed runtime promotion cannot report false installation success": promotion_returns_on_failure,
    "downloaded WCP uses existing profile validation and install flow": "onActivityResult(MainActivity.OPEN_FILE_REQUEST_CODE" in contents_fragment and "manager.extraContentFile(data.getData(), callback)" in contents_fragment,
    "WineInfo recognizes ARM64EC runtime identifiers": "isArm64EC()" in wine_info and "arm64ec" in wine_info.lower(),
    "WineInfo resolves installed ARM64EC profile metadata without legacy regex fallback": "profileName.contains(\"arm64ec\")" in wine_info and "contentsManager.getInstallDir(context, wineProfile).getAbsolutePath()" in wine_info,
    "container creation extracts the selected runtime's own prefix pack": "extractContainerPatternFile(container, container.getWineVersion(), contentsManager" in container_manager and 'new File(wineInfo.path + "/prefixPack.txz")' in container_manager,
    "ARM64EC Wine runs direct with FEXCore HODLL path": "wineInfo.isArm64EC()" in launcher and 'envVars.put("HODLL", "libwow64fex.dll")' in launcher,
    "container creation failure remains visible in the editor": "if (container == null)" in container_detail and "R.string.unable_to_create_container" in container_detail and '<string name="unable_to_create_container">' in strings,
    "container list refreshes after tab resume": "public void onResume()" in containers_fragment and "manager = new ContainerManager(getContext())" in containers_fragment,
    "imagefs-only payload remains a build prerequisite": "preBuild.dependsOn(downloadImageFS)" in gradle,
}

failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS" if ok else "FAIL") + ": " + name)
if failed:
    raise SystemExit(f"ERROR: {len(failed)} NativeLike Bionic integration contracts failed")
print(f"Validated {len(checks)} NativeLike Bionic integration contracts.")
