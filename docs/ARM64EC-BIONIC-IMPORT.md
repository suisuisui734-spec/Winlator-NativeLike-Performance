# Embedded ARM64EC/Bionic runtime setup

The Bionic/ARM64EC path remains experimental until CI builds it and physical-device launch tests are completed. The Bionic ImageFS, Proton ARM64EC and FEXCore archives are **embedded in the APK**. On first use they are copied into app-private cache, verified and installed into the app's private runtime directories.

## First-run setup (primary path)

When creating a container, select **Bionic + Proton ARM64EC / FEXCore**. If the components have not yet been installed, Winlator automatically extracts them from the APK before allowing the container to be created. No internet connection is required. You can also open **Settings → Install embedded Bionic runtime (offline)** to prepare or repair the runtime ahead of time. The local installer processes the three embedded components in dependency order:

1. **Bionic ImageFS** — copied from the APK asset and checked for the required `usr/bin`, `usr/lib`, and expected Bionic libraries. Its SHA-256 is recorded in the manifest created during the APK build; the upstream source does not currently publish an independently verifiable digest.
2. **Proton ARM64EC 11.0-14.1** — embedded from the pinned community release. The APK build verifies the published file size and SHA-256; the local installer rechecks the embedded manifest and validates the WCP profile, ARM64EC marker, native AArch64 Wine loader, Unix libraries, Windows DLL directory and prefix pack.
3. **FEXCore 2611** — embedded from the pinned WCP release. The APK build verifies the published size and SHA-256; the local installer rechecks the embedded manifest and requires both `libwow64fex.dll` and `libarm64ecfex.dll`.

The setup is repeatable: already-installed components are skipped. Temporary copies are removed after successful import. Manual import buttons remain available as an **advanced fallback** for compatible packages. Runtime installation performs no HTTP requests; the network is used only by the APK build pipeline to stage these assets.

The APK build uses the published candidate sources listed below. Proton is a community derivative, not Valve's official Proton package. Embedding the assets makes the APK substantially larger; CI reports the exact embedded payload size and APK artifact size.

Importing or updating components does not intentionally migrate existing glibc containers. ImageFS replacement is blocked if its home folder contains containers and uses a backup/rollback path. Runtime versions are stored in versioned folders.

## Create a Bionic container

- Create a new container and select **Bionic + Proton ARM64EC / FEXCore**.
- Choose the imported Proton version and FEXCore version.
- **INTERMEDIATE** is the default FEXCore preset. Extreme is an explicit experimental preset and may cause instability or compatibility loss.
- Existing glibc + Box64 containers are not migrated automatically and keep their original prefix/runtime.
- The first Bionic graphics path uses the Android system OpenGL ES renderer and WineD3D. Turnip is never selected for Mali.

## Candidate package sources

- Proton candidate: [DroidDeck-Proton 11.0-14.1 ARM64EC](https://github.com/The412Banner/winlator-contents/releases/tag/bionic-layers-20261129-v19). This is a community Proton derivative, not Valve's official Proton. The setup manager pins its published asset size and SHA-256.
- FEXCore: [FEXCore 2611 WCP release](https://github.com/merkezekre2026/fexcore-wcp/releases/tag/fex-nightly-2611-ae495b971). The setup manager pins the asset size and SHA-256 for the selected build.
- Bionic ImageFS: [GameNative ImageFS endpoint](https://downloads.gamenative.app/imagefs_bionic.txz), with a secondary HTTPS mirror. Its publisher does not currently expose a digest used by this project, so the installer performs archive/layout checks. Do not substitute a glibc imagefs archive.

## Current graphics limits

DXVK ARM64EC and VKD3D-Proton ARM64EC are candidate components, not enabled options. This branch currently does not expose them in the container UI because the app does not yet perform the complete Vulkan feature probe required to select the correct driver and wrapper. WineD3D/OpenGL is the safe fallback. Zink and VirGL are also not enabled for the Bionic container path.

## Acceptance tests still required

1. Install the APK, select Bionic in the container editor, and verify local extraction, Proton/FEXCore SHA-256 checks, and ImageFS structure validation without network access.
2. Create a Bionic container; verify the prefix, WinHandler/WFM files and FEXCore DLLs.
3. Launch the Wine desktop and a basic Windows x64 application.
4. Verify audio, gamepad/input, keyboard, clipboard and window resize.
5. Verify WineD3D/OpenGL rendering on the Mali device.
6. Confirm existing glibc/Box64 containers still start.
7. Test FEXCore Extreme separately for frame pacing, crashes, heat and compatibility.

A successful Android build is only a compile check. No physical-device result or FPS improvement is claimed in this document.
