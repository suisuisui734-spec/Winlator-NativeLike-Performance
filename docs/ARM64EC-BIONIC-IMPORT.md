# Automatic ARM64EC/Bionic runtime setup

The Bionic/ARM64EC path remains experimental until CI builds it and physical-device launch tests are completed. Large components are stored in app-private storage and are **not bundled into the APK**.

## First-run setup (primary path)

Open Winlator **Settings** and tap **Download & install Bionic runtime**. The setup manager downloads and installs the required components in dependency order:

1. **Bionic ImageFS** — downloaded over HTTPS, then checked for the required `usr/bin`, `usr/lib`, and expected Bionic libraries before installation. The ImageFS publisher does not currently provide a digest that this project can independently pin, so its trust check is structural rather than a claimed SHA-256 verification.
2. **Proton ARM64EC 11.0-14.1** — downloaded from the pinned community release. The installer checks the published file size and SHA-256, then validates the WCP profile, ARM64EC marker, native AArch64 Wine loader, Unix libraries, Windows DLL directory and prefix pack.
3. **FEXCore 2611** — downloaded from the pinned WCP release. The setup manager checks the published size and SHA-256; the importer then validates the profile/version and requires both `libwow64fex.dll` and `libarm64ecfex.dll`.

The setup is repeatable: already-installed components are skipped. Interrupted downloads keep a temporary `.part` file and resume with HTTP Range when the source supports it; the final file is promoted only after the expected size and, for Proton/FEXCore, SHA-256 checks pass. Manual import buttons remain available as an **advanced fallback** for users with their own compatible packages. The first-run path must complete before a Bionic container can be created.

The setup uses the published candidate sources listed below. Proton is a community derivative, not Valve's official Proton package. ImageFS and runtime payloads remain separate from the APK, so APK size does not include these large files.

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

1. Run the automatic first-time setup; verify downloaded file sizes, the Proton/FEXCore SHA-256 records, and the ImageFS structure validation.
2. Create a Bionic container; verify the prefix, WinHandler/WFM files and FEXCore DLLs.
3. Launch the Wine desktop and a basic Windows x64 application.
4. Verify audio, gamepad/input, keyboard, clipboard and window resize.
5. Verify WineD3D/OpenGL rendering on the Mali device.
6. Confirm existing glibc/Box64 containers still start.
7. Test FEXCore Extreme separately for frame pacing, crashes, heat and compatibility.

A successful Android build is only a compile check. No physical-device result or FPS improvement is claimed in this document.
