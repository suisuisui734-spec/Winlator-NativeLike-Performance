# Proton ARM64EC + Bionic/FEXCore migration

## Objective

Move the preferred execution path to a Bionic ARM64EC container using a current Proton-derived ARM64EC runtime and FEXCore. Keep a separate glibc + Box64 path for existing x86_64 Wine/Proton runtimes and compatibility. These are two execution modes, not interchangeable components inside one container.

The pinned official Winlator app currently has a glibc/Box64 launch path. A Bionic ARM64EC package cannot be installed into that path and expected to run. The migration therefore has a hard integration gate; the app must not display ARM64EC as supported until every required launch and prefix feature is present.

## Runtime candidate

The newest candidate located during this change is **DroidDeck-Proton 11.0-14.1 ARM64EC**, published in Bionic layers v19 on 29 November 2026. It is a community-packaged Proton derivative, not an official Valve Proton distribution. The published release asset is 119,463,787 bytes and its SHA-256 is recorded in config/runtime-matrix.json.

Release: https://github.com/The412Banner/winlator-contents/releases/tag/bionic-layers-20261129-v19

Install this as a separately managed component rather than embedding it in the APK. That keeps the APK smaller and lets the component be updated independently. Verify the release digest before extraction and record the installed digest, source URL, architecture and package version.

## Required application integration

The migration is not complete until the pinned app has all of the following:

1. **Per-container variant:** persist glibc or bionic with the container. Existing containers migrate as glibc; never reinterpret an old container as Bionic.
2. **Runtime metadata:** WineInfo must distinguish x86_64, ARM64EC and ARM64 host builds, and must not identify a runtime by the Wine version string alone.
3. **Bionic filesystem:** provision the matching Bionic ImageFS/RootFS layout and runtime libraries. Do not reuse glibc library paths or assume a glibc root filesystem can host the Bionic Wine launcher.
4. **FEXCore installation:** import and validate FEXCore, stage its runtime files, create per-container FEX configuration, and clean configuration on container removal.
5. **ARM64EC Wine assets:** stage the correct wow64/ARM64EC DLLs and Unix libraries, select the matching prefix pattern, and use the normal Wine prefix-generation flow for this runtime family.
6. **Launch dispatch:** ARM64EC Wine is launched directly through the Bionic launcher with FEXCore. It must not be wrapped in Box64. The existing glibc x86_64 launch path remains Box64-based.
7. **Container editing and duplication:** editing must preserve ABI/runtime identity; duplication copies the runtime, prefix pattern and execution mode consistently.
8. **Failure recovery:** missing FEXCore, ImageFS, DLLs, or prefix pattern must fail before launching Wine and show a precise error instead of falling back to the wrong translator.
9. **Graphics/audio:** driver and wrapper selection must be capability-gated and use the existing Android audio bridge only when the route is functional.

## Graphics policy

The target GPU family is Mali. Use Android's vendor Vulkan/OpenGL ES driver first and interrogate the real physical device and feature set before offering Vulkan-based wrappers.

- **Never select Turnip for Mali.** Turnip is the Adreno Mesa driver.
- DXVK ARM64EC 3.2 is the preferred Direct3D 9/10/11 candidate only after the required Vulkan feature checks succeed.
- DXVK-Sarek ARM64EC 1.14.1 is the conservative fallback for devices that cannot satisfy newer DXVK requirements, if the device's Vulkan implementation works with Sarek.
- VKD3D-Proton ARM64EC 3.1 is exposed only after a separate Direct3D 12/Vulkan feature check; otherwise hide or disable Direct3D 12.
- Zink is offered only when a usable Vulkan device is present. VirGL is offered only if its renderer and host transport are actually installed. WineD3D/OpenGL is a fallback only when the Android EGL/GLES path has passed a real rendering test.

Component source index: https://raw.githubusercontent.com/Arihany/WinlatorWCPHub/main/pack.json

Component notes and compatibility descriptions: https://github.com/Arihany/WinlatorWCPHub

## Presets

- FEXCore Balanced maps to the upstream INTERMEDIATE preset; TSO remains enabled.
- FEXCore Extreme is an explicit experimental option. Its aggressive settings disable TSO-related safeguards and can reduce compatibility. It must not be the default.
- This branch integrates a real Box64 EXTREME preset in Box64PresetManager for the separate glibc/x86_64 mode. It is not a valid setting for ARM64EC containers. Its documented settings and warning are defined in config/component-profiles.json.
- Never show a preset name that has no implementation behind it.

The FEXCore settings use the actual FEX environment-variable names (including the TSOENABLED suffix). Box64 Extreme uses supported Box64 options including BIGBLOCK=3, FORWARD=1024 and PAUSE=1. Detailed values live in config/component-profiles.json. The project validator checks translator/ABI mappings and rejects incompatible combinations.

## Build and test sequence

The CI matrix validator checks the architecture and component contract. This is not the same as the Android app implementing that contract.

Required device acceptance tests, in order:

1. APK installs and opens.
2. Bionic ImageFS and FEXCore install/import with digest and architecture validation.
3. A Bionic ARM64EC container is created and its prefix pattern is generated.
4. The ARM64EC container starts Wine without Box64.
5. A basic Windows x64 program starts.
6. Vulkan/OpenGL capability probes identify the active Mali driver correctly.
7. DXVK D3D9/10/11, VKD3D D3D12, WineD3D, and audio are each tested independently.
8. Box64 x86_64 container still starts and its existing prefix remains intact.
9. FEXCore Extreme and Box64 Extreme are tested separately for frame pacing, crashes, thermals and regressions.

A passing source build or CI manifest check does not prove container startup, graphics compatibility, playable games, or performance on a physical phone.

## Current migration status

Source integration has now been added to the pinned official Winlator app on this draft branch:

- Separate Bionic ImageFS root and persistent per-container variant fields; old containers default to glibc.
- Manual import of Bionic ImageFS, Proton ARM64EC WCP, and FEXCore WCP into app-private storage. Packages are kept out of the APK.
- Runtime package validation, prefix-pack extraction, FEXCore DLL staging, per-container FEXCore configuration, and a direct ARM64EC launcher that does not invoke Box64.
- New-container UI selects the runtime/variant only after the required components are imported; existing containers cannot be converted by changing a spinner.
- Bionic container setup uses the official Winlator container-pattern files for WinHandler/WFM, then the selected Proton prefix pack.
- Bionic graphics is restricted to WineD3D/OpenGL through the Android system GLES path. DXVK/VKD3D, Zink, VirGL and Vulkan are not exposed because a complete physical-device feature probe has not been implemented.
- Box64 Extreme remains a separate glibc/x86_64 profile.

**Current status: source integration is in progress and CI has not yet passed on the latest commit.** The migration remains draft. A successful compile is still not proof that Bionic ImageFS, Proton ARM64EC, FEXCore, audio/input, or game launch works on the physical target device. See [Manual ARM64EC/Bionic import](ARM64EC-BIONIC-IMPORT.md) for component format and acceptance tests.
