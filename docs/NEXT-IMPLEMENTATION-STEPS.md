# Wine 11 runtime implementation status

## Implemented in source integration

1. The app preparation script copies the Wine 11 installer class and manifest into the pinned Winlator app module.
2. RootFSInstaller invokes the bundled installer when RootFS is ready; a successful fresh RootFS install also invokes it.
3. The installer validates the bundled archive SHA-256 and ABI metadata before extraction to a staging directory under /opt/installed-wine.
4. The installer asks upstream WineInstaller.findWineVersionAsync() to identify the actual runtime and requires exact Wine 11.0.
5. It launches the existing XServerDisplayActivity with generate_wineprefix=true; upstream WineInstaller.generateWineprefix() creates the prefix and version-specific container-pattern archive.
6. After restart, the installer checks for the final versioned runtime directory and matching container pattern. The upstream Wine remains the fallback.

## Implemented Wine build pipeline

1. Wine source is pinned to wine-mirror/wine tag wine-11.0 and commit db11d0fe6a169c457e23d007e20404643d067aa8.
2. scripts/build-wine11-runtime.sh configures Linux x86-64 Wine host code and x86_64/i386 Windows targets with --enable-archs=x86_64,i386. ARM64EC is excluded.
3. The build script verifies Wine loader ELF machine type, architecture-specific library directories, host dependencies, and Wine 11.0 version output.
4. scripts/prepare-wine11-manifest.py validates the generated archive and calculates the actual SHA-256. It is the only step that changes the build manifest to ready.
5. .github/workflows/wine11-runtime.yml builds Wine, validates the manifest, prepares the pinned Winlator source, builds the APK with the runtime asset, and uploads runtime/APK artifacts.

## Correct runtime architecture

The Android device target is arm64-v8a, but the Wine host binary is Linux x86-64 ELF/glibc and executes through Box64 inside RootFS. Wine 11 new WoW64 is built for the x86_64 and i386 Windows guest architectures. It is not an ARM64/Bionic Wine binary. See docs/WINE11-RUNTIME-BUILD.md.

## Remaining work

1. Run the Wine 11 runtime workflow in GitHub Actions and resolve any Wine configure/build/package issues reported by CI.
2. Confirm the uploaded runtime archive and manifest pass archive and SHA-256 checks, and confirm the APK contains the asset.
3. Install the APK on an Infinix Hot 50 4G and verify first-run install, Wine 11 version detection, prefix generation, installed-Wine selector entry, container creation, and app restart recovery.
4. Test both 32-bit and 64-bit Windows games/applications. Record launch success, frame-time consistency, crashes, memory use, and thermal behavior. Do not assume compatibility from successful compilation.
5. Test installer failures and rollback/fallback paths before making Wine 11 the only runtime.

## Current status

The source-side build pipeline and CI workflow are committed. The tracked runtime manifest deliberately remains payload-not-included because no Wine 11 archive has yet been generated and verified in this repository. The workflow has not yet been run to completion, and there has been no physical-device test. The pinned upstream Wine 10.10 path remains available.
