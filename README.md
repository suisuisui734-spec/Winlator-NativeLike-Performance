# Winlator NativeLike Performance

An Android-focused customization project based on the official Winlator codebase.

## Project goals

- Provide Wine 11.0 as an optional external runtime package that users import manually.
- Keep the Wine 11 runtime archive out of the APK so the application package does not grow by the runtime payload size.
- Improve Box64 configuration, frame pacing, compatibility, and sustained stability.
- Keep conservative compatibility defaults and the upstream Wine/rootfs fallback.
- Avoid ARM64EC as the primary execution path.
- Validate on Android devices, with the Infinix Hot 50 4G as the initial target.

NativeLike describes the intended responsiveness and user experience. It does not mean Windows x86/x64 code executes natively on an ARM Android device.

## Runtime architecture

This project follows the launch path in the pinned Winlator app:

- Android target device: arm64-v8a.
- Wine host executable: Linux x86-64 ELF, built against glibc.
- Host translation layer: Box64.
- Windows guest architectures: x86-64 and i386 through Wine 11 new WoW64 mode.
- ARM64EC: not built or selected.

The Wine host binary is therefore not an ARM64/Bionic Android executable. Building one would not match this project's Box64 launch path. Wine source is pinned to stable tag wine-11.0, commit db11d0fe6a169c457e23d007e20404643d067aa8.

## Current implementation

- The official Winlator repository and its nested app/graphics submodules are pinned in upstream/winlator.
- A project patch changes the default Box64 preset for new containers from PERFORMANCE to INTERMEDIATE; saved presets on existing containers are retained.
- Compatibility, Balanced, and Performance profile examples use upstream Box64 preset identifiers.
- scripts/integrate-manual-wine11.py adds a manual Wine 11 package importer to the pinned Winlator Settings screen.
- Wine 11 is not copied into app/src/main/assets; APK verification fails if the runtime archive or runtime manifest is found there.
- The external import ZIP contains exactly manifest.json and wine11-runtime.tzst. The inner archive is already Zstandard-compressed and is stored without a second compression pass.
- The importer verifies package metadata, archive size, SHA-256, x86-64 ELF machine type, and required x86_64/i386 Wine directories. It rejects unsafe tar paths and special entries before extraction.
- After validation, the importer asks upstream WineInstaller to detect Wine 11.0 and then uses the existing XServerDisplayActivity / WineInstaller.generateWineprefix() path to create the Wine prefix and versioned container-pattern archive.
- Wine 11 appears in the existing installed-Wine list and per-container selector after a successful manual installation. New containers preselect Wine 11.0; existing containers keep their saved runtime selection.
- The upstream RootFS lifecycle no longer automatically installs a bundled Wine runtime. Installing the APK alone does not install Wine 11.

## Install Wine 11 manually

1. In GitHub Actions, run the Wine 11 manual runtime package and Winlator APK workflow.
2. Download both artifacts: winlator-nativelike-wine11-manual-import-debug (APK) and wine11-runtime-manual-import (external runtime ZIP).
3. Install the APK and complete the normal Winlator system-files setup.
4. Open Settings → Wine 11 Runtime → Install from package, then select wine11-runtime-import.zip.
5. Confirm the Wine 11.0 installation when Winlator finishes validating the runtime. Prefix generation and container-pattern creation are handled by the existing Winlator installation flow.

The ZIP is a separate file and must remain available to the user until import completes. The runtime is extracted into Winlator's private app storage; it is not stored inside the APK and does not require a Wine Manager download.

## Build and validation

The reproducible Wine 11 build is configured in .github/workflows/wine11-runtime.yml. It:

1. Builds the pinned Wine 11.0 x86-64 host runtime with x86_64 and i386 Windows guests and without ARM64EC.
2. Validates the archive layout and generates the real SHA-256 and archive-size metadata.
3. Creates a separate, uncompressed ZIP import package containing the manifest and .tzst runtime.
4. Integrates the small manual importer into the pinned Winlator source and builds the debug APK without copying Wine 11 payload files into APK assets.
5. Verifies that the APK does not contain the Wine 11 .tzst archive or runtime manifest, then uploads the APK and external runtime package as separate artifacts.

For a local source-only check:

~~~
git clone --recurse-submodules https://github.com/suisuisui734-spec/Winlator-NativeLike-Performance.git
cd Winlator-NativeLike-Performance
python3 scripts/validate-config.py
python3 scripts/validate-runtime-manifest.py
bash scripts/prepare-upstream.sh
~~~

The Wine build workflow also runs scripts/package-wine11-runtime.py and validates the ready runtime manifest before uploading the package.

## Current status and limitations

The manual-import implementation is committed as source changes on its feature branch. A successful build and install test must still be confirmed by the GitHub Actions run and on a physical Android device.

- The pinned upstream app baseline still contains its original main Wine as part of the base Winlator system files; the project's Wine selector patch exposes only a separately installed Wine 11.0.
- A successful CI build proves compilation and package checks only. It does not prove runtime startup, prefix generation, game compatibility, or stable performance on the Infinix Hot 50 4G.
- No physical-device test has been performed yet.
- APK size reduction has not been measured yet. It should no longer include the additional Wine 11 runtime archive, but the exact total APK size depends on the remaining Winlator assets and native libraries.

Do not remove the upstream Wine/rootfs fallback until runtime startup, prefix generation, container creation, and failure recovery have been tested on-device.

## Repository layout

- upstream/winlator — pinned official Winlator source and recursive submodules.
- patches/ — project-specific source changes applied to the pinned app.
- config/ — example runtime manifests.
- profiles/ — compatibility, balanced, and performance profiles.
- runtime-bundle/ — Wine 11 runtime manifest and manual importer source.
- scripts/ — build, archive validation, package creation, and upstream integration scripts.
- docs/ — audit, build architecture, and implementation status.

## Upstream and licensing

The official Winlator project is licensed under LGPL-2.1. Wine and all bundled dependencies retain their own upstream licenses and notices. Preserve source and copyright notices and review the licenses of every dependency before distributing built artifacts.

## Development principles

1. Pin upstream revisions and source inputs for reproducible builds.
2. Keep the upstream Wine/rootfs fallback available until runtime startup is proven.
3. Verify runtime archive SHA-256, ELF architecture, directory layout, and dependencies before extraction.
4. Do not claim performance improvements without repeatable device measurements.
5. Do not use unsafe overclocking or thermal-limit bypasses.
