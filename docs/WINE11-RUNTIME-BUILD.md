# Wine 11.0 manual runtime package

## Target architecture

This runtime intentionally does not contain an ARM64 Wine ELF. The Android device is arm64-v8a, but the pinned Winlator launch path invokes Linux x86-64 Wine through Box64 inside RootFS. The correct runtime is therefore:

- Device ABI: arm64-v8a (Android).
- Wine host ABI: x86_64-linux-gnu (Linux/glibc ELF).
- Execution layer: Box64.
- Windows PE guest targets: x86_64 and i386 using Wine 11 new WoW64 mode.
- ARM64EC: excluded.

The source is pinned to wine-mirror/wine tag wine-11.0, commit db11d0fe6a169c457e23d007e20404643d067aa8. The tag and commit are checked by the build script before compiling.

## Build pipeline

1. scripts/build-wine11-runtime.sh clones the pinned source and verifies the version and exact commit.
2. It configures x86_64 host code with --enable-archs=x86_64,i386, disables tests, and installs to a staging prefix.
3. It checks the Wine loader ELF machine, required x86-64/i386 Windows PE library directories, host dependencies, and Wine version.
4. It creates runtime-bundle/assets/runtime/wine11/wine11-runtime.tzst in the CI workspace.
5. scripts/prepare-wine11-manifest.py inspects the archive and writes the actual SHA-256 and archive size into the manifest.
6. scripts/package-wine11-runtime.py creates runtime-bundle/dist/wine11-runtime-import.zip with exactly two entries: manifest.json and wine11-runtime.tzst. The ZIP uses ZIP_STORED because the inner Zstandard archive is already compressed.
7. scripts/prepare-upstream.sh applies the Box64 patch and integrates the small manual importer. It does not copy the runtime archive or manifest into the Android assets.
8. The workflow builds the debug APK and explicitly fails if either Wine 11 payload file appears under APK assets.

## Separate artifacts

The workflow uploads two distinct artifacts:

- winlator-nativelike-wine11-manual-import-debug — Android APK without the optional Wine 11 runtime payload.
- wine11-runtime-manual-import — external ZIP package containing the manifest and .tzst runtime.

The two files are intentionally separate. The APK can be installed and set up without Wine 11; the Wine 11 package is imported only when the user chooses it.

## Manual installation in Winlator

1. Install the APK and complete the normal RootFS setup.
2. Open Settings → Wine 11 Runtime → Install from package.
3. Select the downloaded wine11-runtime-import.zip.
4. The importer checks manifest version and architecture, archive size, SHA-256, tar paths, x86-64 ELF machine type, and the required x86_64/i386 runtime directories.
5. The runtime is staged in Winlator's private opt/installed-wine area and its actual Wine version is detected through the existing Wine execution environment.
6. Confirm installation. Upstream WineInstaller.generateWineprefix() creates the runtime-specific prefix and container-pattern-11.0.tzst.
7. New containers preselect Wine 11.0 after installation. Existing containers retain their saved runtime version.

The importer rejects absolute paths, .. traversal, links that resolve outside the staging directory, and unsupported special tar entries. The upstream prefix-generation flow remains the only code that creates the final Wine runtime installation and container pattern.

## Failure and recovery

A failed ZIP, SHA-256 mismatch, unsupported ABI, malformed archive, invalid Wine version, or extraction error removes the temporary archive and staging directory. The existing upstream Wine/rootfs remains intact. The workflow itself verifies package ZIP integrity and confirms the APK does not contain the Wine payload.

A successful CI run is not a substitute for device testing. Validate first install, manual package import, Wine version detection, prefix generation, app restart, new container creation, x86 and x86-64 application launch, storage use, frame pacing, and thermal stability on the Infinix Hot 50 4G.

## Limitations

The Wine 11 package is large and still requires enough temporary and installed storage during import. The APK no longer carries that extra runtime payload, but no physical-device test or measured APK size comparison has been completed yet.
