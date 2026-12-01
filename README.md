# Winlator NativeLike Performance

An Android-only Winlator customization based on the pinned official Winlator source.

## Target architecture

The intended primary runtime is **Proton ARM64EC + FEXCore in a Bionic container**. A separate **Wine/Proton x86_64 + Box64 in a glibc container** remains available as a compatibility path. These execution modes are strictly separated and stored per container.

This branch packages the Bionic ImageFS, Proton ARM64EC and FEXCore archives directly inside the APK. When a user selects the Bionic container type for the first time, Winlator copies and installs those embedded assets locally; it does not download runtime components during app use. Settings also provides an offline install/repair action, while manual import remains an advanced fallback. The path remains experimental until CI and physical-device acceptance tests pass. See docs/ARM64EC-BIONIC-MIGRATION.md and docs/ARM64EC-BIONIC-IMPORT.md.

## Proton ARM64EC candidate

The newest candidate found for this migration is **DroidDeck-Proton 11.0-14.1 ARM64EC**, published in the Bionic layers v19 release on 29 November 2026. This is a community Proton derivative, not an official Valve Proton build. Its release asset digest and size are pinned in config/runtime-matrix.json for integrity validation.

Release notes: https://github.com/The412Banner/winlator-contents/releases/tag/bionic-layers-20261129-v19

The Bionic ImageFS, Proton ARM64EC WCP and FEXCore WCP are staged as APK assets during the build. The build pipeline pins Proton/FEXCore size and SHA-256, checks archive signatures, and records the ImageFS build-time SHA-256 in the embedded manifest; ImageFS is additionally validated for its Bionic filesystem layout when installed. These payloads make the APK substantially larger, but no runtime download is needed after installation. DXVK/VKD3D are not bundled because their Mali/Vulkan feature path is not yet validated.

## Execution paths

| Mode | Container | Windows runtime ABI | Translator |
|---|---|---|---|
| Proton ARM64EC | Bionic | ARM64EC + x64 | FEXCore |
| Wine/Proton x86_64 | glibc | x86_64 + i386 | Box64 |

Never launch ARM64EC Wine through Box64. Never inject ARM64EC DLLs into a glibc/Box64 prefix. Existing containers remain glibc/Box64 unless their prefix and runtime are explicitly migrated.

## Graphics and audio policy

- Mali uses the Android vendor Vulkan/OpenGL ES driver as the starting point. Turnip is blocked because it is an Adreno driver.
- The Bionic path currently uses WineD3D/OpenGL with the Android system GLES driver.
- DXVK ARM64EC 3.2 and DXVK-Sarek 1.14.1 are catalog candidates but are **not enabled in the Bionic UI yet**.
- VKD3D-Proton ARM64EC 3.1, Zink and VirGL are also disabled until real Vulkan capability probes are implemented and device-tested.
- Turnip is blocked for Mali.
- Keep Winlator's working Android audio bridge and verify output before advertising audio support.

Component source index: https://raw.githubusercontent.com/Arihany/WinlatorWCPHub/main/pack.json

## Performance presets

FEXCore Balanced maps to the upstream INTERMEDIATE preset and keeps TSO enabled. FEXCore Extreme maps to the real upstream EXTREME preset and is opt-in because its TSO-related changes can cause compatibility regressions. Box64 Balanced maps to the upstream INTERMEDIATE preset; this branch adds a real Box64 EXTREME option to Box64PresetManager for glibc x86_64 containers, using documented dynarec settings (BIGBLOCK=3, FORWARD=1024, PAUSE=1). Extreme may help some workloads but can also regress compatibility or performance; it is not a guaranteed FPS boost.

See config/component-profiles.json for the profile contract and config/runtime-matrix.json for ABI and graphics rules.

## Existing runtime manager

The optional Wine/Proton Runtime Manager remains limited to the x86_64 + Box64 path. Bionic ARM64EC uses the embedded APK assets and local installer, with Settings repair and manual package import as fallbacks, and launches through the Bionic/FEXCore launcher.

## APK size and packaging

The build downloads the three runtime archives into the app's `assets/bionic-runtime/` directory and embeds them in the APK without recompressing the already-compressed archives. The generated assets are not committed to the Git repository. The CI log prints the exact total payload size and the final APK artifact size; expect a substantially larger APK than the upstream Winlator build.

## Build and validation

The Android debug workflow builds the pinned official app and runs the project validators. Passing CI proves source compilation and configuration integrity only; it does not prove a Bionic container can launch.

Run locally:

```bash
python3 scripts/validate-config.py
python3 scripts/validate-runtime-matrix.py --self-test
bash scripts/prepare-upstream.sh
cd upstream/winlator/app
./gradlew --no-daemon assembleDebug
```

## Required physical-device acceptance tests

1. APK installs and opens.
2. Selecting Bionic installs the embedded ImageFS, Proton ARM64EC and FEXCore offline; package digests and ImageFS structure validation pass.
3. ARM64EC prefix/container-pattern generation succeeds.
4. ARM64EC Wine starts through the Bionic/FEXCore launcher without Box64.
5. A basic Windows x64 program starts.
6. Mali Vulkan/OpenGL detection selects the Android vendor driver and never selects Turnip.
7. DXVK, VKD3D, WineD3D, Zink/VirGL where supported, and audio are each tested independently.
8. Existing glibc/Box64 containers continue to work.
9. Both Extreme presets are tested independently for stability, frame pacing, heat and regressions.

No physical-device validation or performance improvement is claimed until these tests are actually completed.

## Development principles

1. Keep the official Winlator source as the base; port only the minimum Bionic/FEXCore launch path needed.
2. Keep ABI/runtime identity explicit and persistent per container.
3. Validate the archive digest, ABI, layout and prefix pattern before marking a component installed.
4. Hide unsupported graphics wrappers and presets instead of displaying nonfunctional choices.
5. Keep the x86_64/Box64 fallback until the Bionic path has passed the complete device test sequence.
6. Do not use unsafe overclocking or thermal-limit bypasses.

Licenses and copyright notices from Winlator, Wine/Proton, FEXCore, Box64, Mesa, DXVK, VKD3D and all included components must be preserved.
