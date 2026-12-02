# Winlator NativeLike Performance

An Android-focused customization project based on the official [Winlator](https://github.com/brunodev85/winlator) codebase.

## Project goals

- Bundle a validated Wine 11.0 runtime in the APK instead of requiring a Wine Manager download.
- Improve Box64 configuration, frame pacing, compatibility, and sustained stability.
- Keep conservative compatibility defaults and the upstream Wine/rootfs fallback.
- Avoid ARM64EC as the primary execution path.
- Validate on Android devices, with the Infinix Hot 50 4G as the initial target.

> NativeLike describes the intended responsiveness and user experience. It does not mean Windows x86/x64 code executes natively on an ARM Android device.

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
- NLEE is integrated into the existing GuestProgramLauncherComponent launch path. It validates the exact Box64 0.4.4 runtime, maps the built-in Conservative/Intermediate/Performance presets to allowlisted DynaRec variables, and merges them before the existing ProcessHelper.exec() call.
- NLEE safely bypasses Stability and Custom presets; unknown Box64 versions or an unavailable JNI library preserve the upstream environment. User/container environment overrides are merged afterward and retain precedence.
- The NLEE native bridge is built as libnlee_jni.so by the app's existing Android CMake/Gradle build for arm64-v8a; it does not create a second launcher or replace Box64/Wine.
- Compatibility, Balanced, and Performance profile examples use upstream Box64 preset identifiers.
- The bundled Wine installer is integrated into the pinned app source by scripts/integrate-bundled-wine11.py.
- The installer verifies archive SHA-256 and ABI metadata, detects the exact Wine version using upstream WineInstaller, then starts the existing XServerDisplayActivity prefix-generation flow.
- Upstream WineInstaller.generateWineprefix() remains the authority for generating prefixes and version-specific container-pattern archives.
- Wine 11 appears in Winlator's existing installed-Wine list and per-container Wine selector once the runtime is successfully installed.
- New containers automatically preselect exact Wine 11.0 when it is installed; existing containers retain their saved Wine version. Runtime installation and prefix-pattern generation happen once at RootFS readiness, before individual containers are created, rather than reinstalling Wine separately into every container.
- scripts/build-wine11-runtime.sh and .github/workflows/wine11-runtime.yml build the pinned Wine source, validate the x86-64 ELF/package layout, activate the manifest with its real digest, and build an APK with the runtime embedded.

## Current status and limitations

The source-side build pipeline is in place, but its Wine build workflow has not yet produced a verified runtime artifact in this repository.

- The pinned upstream app baseline still contains Wine 10.10 as its main Wine.
- The tracked runtime manifest remains payload-not-included; no fake checksum or placeholder binary is shipped.
- The ordinary .github/workflows/android-debug.yml workflow is a source-only build and does not bundle Wine 11.
- NLEE policy integration is source-wired but still requires the Android APK workflow to compile the combined app and on-device validation to confirm library loading and fallback behavior.
- Run .github/workflows/wine11-runtime.yml from the GitHub Actions tab using Run workflow to build the runtime and the APK that embeds it. Download the wine11-runtime-11.0-box64 and winlator-nativelike-wine11-debug artifacts from that run.
- A successful CI build proves that the artifacts compile and pass automated checks. It does not prove runtime startup, prefix generation, game compatibility, or stable performance on the Infinix Hot 50 4G.
- No physical-device test has been performed yet.

Do not remove the upstream Wine/rootfs fallback until runtime startup, prefix generation, container creation, and failure recovery have been tested on-device.

## Repository layout

- upstream/winlator — pinned official Winlator source and recursive submodules.
- patches/ — project-specific source changes applied to the pinned app.
- config/ — example runtime manifests.
- profiles/ — compatibility, balanced, and performance profiles.
- runtime-bundle/ — runtime manifest and installer source.
- nlee-integration/ — NLEE native policy engine and JNI/Java bridge copied into the app during preparation.
- scripts/ — build, archive validation, and upstream integration scripts.
- docs/ — audit, build architecture, and implementation status.

## Validate and prepare a source-only build

```bash
git clone --recurse-submodules https://github.com/suisuisui734-spec/Winlator-NativeLike-Performance.git
cd Winlator-NativeLike-Performance
python3 scripts/validate-config.py
python3 scripts/validate-runtime-manifest.py
bash scripts/prepare-upstream.sh
```

## Build Wine 11 and APK

The reproducible Wine 11 build is configured in .github/workflows/wine11-runtime.yml. It is a separate, manually dispatched workflow because compiling Wine and embedding its archive increases build time and APK size. The workflow pins source, enables x86_64 and i386 Windows targets, excludes ARM64EC, records a computed SHA-256, builds the Android APK, and uploads both the runtime and APK as artifacts.

See docs/WINE11-RUNTIME-BUILD.md for the full build and validation flow. See docs/NLEE-INTEGRATION.md for the NLEE launch integration and safety fallback behavior.

## Upstream and licensing

The official Winlator project is licensed under LGPL-2.1. Wine and all bundled dependencies retain their own upstream licenses and notices. Preserve source and copyright notices and review the licenses of every dependency before distributing built artifacts.

## Development principles

1. Pin upstream revisions and source inputs for reproducible builds.
2. Keep the upstream Wine/rootfs path available until bundled runtime startup is proven.
3. Verify runtime archive SHA-256, ELF architecture, directory layout, and dependencies before extraction.
4. Do not claim performance improvements without repeatable device measurements.
5. Do not use unsafe overclocking or thermal-limit bypasses.
