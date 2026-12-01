# Winlator NativeLike Performance

An Android-only Winlator customization based on the pinned official Winlator source.

## Target architecture

The intended primary runtime is **Proton ARM64EC + FEXCore in a Bionic container**. A separate **Wine/Proton x86_64 + Box64 in a glibc container** remains available as a compatibility path. These execution modes are strictly separated and stored per container.

This branch ports the Bionic ImageFS importer, Proton ARM64EC/FEXCore installer, separate per-container variant, prefix-pack path and direct launcher into the pinned official source. Its first-run setup is intended to download and install Bionic ImageFS, Proton ARM64EC and FEXCore automatically from Settings; manual import remains an advanced fallback. It remains experimental until CI and physical-device acceptance tests pass. The Bionic option appears only after all required components are installed. See docs/ARM64EC-BIONIC-MIGRATION.md and docs/ARM64EC-BIONIC-IMPORT.md.

## Proton ARM64EC candidate

The newest candidate found for this migration is **DroidDeck-Proton 11.0-14.1 ARM64EC**, published in the Bionic layers v19 release on 29 November 2026. This is a community Proton derivative, not an official Valve Proton build. Its release asset digest and size are pinned in config/runtime-matrix.json for integrity validation.

Release notes: https://github.com/The412Banner/winlator-contents/releases/tag/bionic-layers-20261129-v19

Runtime packages remain separate from the APK and are intended to be installed by the first-run downloader (or imported manually as a fallback). Proton and FEXCore downloads use pinned size and SHA-256 checks. The Bionic ImageFS source does not currently publish a digest verified by this project, so its extracted layout and required libraries are validated instead. Do not bundle large Wine/Proton, FEXCore, DXVK or VKD3D archives into the APK.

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

The optional Wine/Proton Runtime Manager remains limited to the x86_64 + Box64 path. Bionic ARM64EC uses the separate first-run setup in Settings, with manual package imports available as a fallback, and launches through the Bionic/FEXCore launcher.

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
2. Automatic setup downloads and installs Bionic ImageFS, Proton ARM64EC and FEXCore; Proton/FEXCore digest validation and ImageFS structural validation pass.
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
