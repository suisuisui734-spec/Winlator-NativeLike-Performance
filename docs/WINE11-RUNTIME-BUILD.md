# Wine 11.0 runtime build

## Target architecture

This runtime intentionally does not contain an ARM64 Wine ELF. The Android device is arm64-v8a, but the pinned Winlator launch path invokes Linux x86-64 Wine through Box64 inside RootFS. The correct runtime is therefore:

- Device ABI: arm64-v8a (Android).
- Wine host ABI: x86_64-linux-gnu (Linux/glibc ELF).
- Execution layer: Box64.
- Windows PE guest targets: x86_64 and i386 using Wine 11 new WoW64 mode.
- ARM64EC: excluded.

The source is pinned to wine-mirror/wine tag wine-11.0, commit db11d0fe6a169c457e23d007e20404643d067aa8. The tag is checked again by the build script before compiling.

## Build pipeline

1. scripts/build-wine11-runtime.sh clones the pinned source and verifies the version and exact commit.
2. It configures x86_64 host code with --enable-archs=x86_64,i386, disables tests, and installs to a staging prefix.
3. It checks the Wine loader ELF machine, required x86-64/i386 Windows PE library directories, host dependencies, and Wine version.
4. It creates runtime-bundle/assets/runtime/wine11/wine11-runtime.tzst.
5. scripts/prepare-wine11-manifest.py inspects the archive and writes its actual SHA-256 into the manifest. The manifest is enabled only after the checks pass.
6. .github/workflows/wine11-runtime.yml builds Wine and then uses scripts/prepare-upstream.sh to copy the validated payload and app installer into the pinned Winlator app before assembling the debug APK.

## Trigger and artifacts

Open the repository's Actions tab, select Wine 11 runtime and Winlator APK, then run the workflow. A successful run uploads two artifacts:

- wine11-runtime-11.0-box64: the compressed Wine runtime and manifest.
- winlator-nativelike-wine11-debug: the APK with the runtime embedded.

The regular android-debug.yml workflow remains a source-only debug build and does not include Wine 11.

## Install and runtime lifecycle

The app-side installer verifies the asset digest and architecture metadata, extracts to a staging directory under /opt/installed-wine, and asks upstream WineInstaller to detect the real Wine version. It then launches the existing XServerDisplayActivity prefix generation flow. Upstream WineInstaller.generateWineprefix() remains responsible for generating the prefix and container-pattern archive. The upstream main Wine stays available as fallback.

## Checks not yet completed

The workflow source is committed, but no Wine 11 runtime archive has yet been produced or device-tested in this repository. A successful CI run is only a build/package check. Before treating this as production-ready, test on an Infinix Hot 50 4G: first install, runtime detection, prefix generation, container creation, Wine 11 selection, starting both x86 and x86-64 applications, app restart recovery, fallback behavior, memory, frame pacing, and thermal stability.

Do not change the tracked manifest to ready manually and do not put a guessed SHA-256 in it. The build helper calculates the digest from the actual archive.
