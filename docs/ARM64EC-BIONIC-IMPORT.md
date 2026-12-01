# Manual ARM64EC/Bionic component installation

The Bionic/ARM64EC path is implemented as a source integration on the migration branch, but remains experimental until CI builds it and the device launch tests below are completed. Large components are imported into app-private storage and are **not bundled into the APK**.

## Import order

Open Winlator **Settings** and use the three Bionic import buttons:

1. **Bionic ImageFS** — select a Bionic root filesystem TAR compressed with XZ (`.txz`) or Zstandard (`.tzst`). The archive must have `usr/bin` and `usr/lib` at its root.
2. **Proton ARM64EC** — select a Proton WCP (Zstandard-compressed TAR). The installer validates the package profile, ARM64EC marker, native AArch64 Wine loader, Unix libraries, Windows DLL directory and prefix pack before it installs.
3. **FEXCore 2611** — select a FEXCore WCP (Zstandard-compressed TAR) whose `profile.json` declares `type: FEXCore` and a `versionName` containing 2611 (2611.1 is accepted). The installer requires both `libwow64fex.dll` and `libarm64ecfex.dll`, then stages only those DLLs. The installed folder uses the package's actual profile version.

Importing a package does not replace the APK or overwrite existing containers. ImageFS replacement is blocked if its home folder contains containers and uses a backup/rollback path. Runtime versions are stored in versioned folders.

## Create a Bionic container

- Create a new container and select **Bionic + Proton ARM64EC / FEXCore**.
- Choose the imported Proton version and FEXCore version.
- **INTERMEDIATE** is the default FEXCore preset. Extreme is an explicit experimental preset and may cause instability or compatibility loss.
- Existing glibc + Box64 containers are not migrated automatically and keep their original prefix/runtime.
- The first Bionic graphics path uses the Android system OpenGL ES renderer and WineD3D. Turnip is never selected for Mali.

## Candidate package sources

- Proton candidate: [DroidDeck-Proton 11.0-14.1 ARM64EC](https://github.com/The412Banner/winlator-contents/releases/tag/bionic-layers-20261129-v19). This is a community Proton derivative, not Valve's official Proton. Asset SHA-256: `c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5`. The app records the imported file hash but does not independently compare it to this pinned candidate; check the digest before manual import.
- FEXCore: [The412Banner Nightlies FEXCore releases](https://github.com/The412Banner/Nightlies/releases) or [FEXCore WCP releases](https://github.com/merkezekre2026/fexcore-wcp/releases). Current candidate family is 2611/2611.1. Verify the profile version and architecture before import.
- Bionic ImageFS: obtain a Bionic ImageFS package from a Bionic Winlator distribution that is compatible with the pinned Winlator app. Do not use a glibc imagefs archive.

## Current graphics limits

DXVK ARM64EC and VKD3D-Proton ARM64EC are candidate components, not enabled options. This branch currently does not expose them in the container UI because the app does not yet perform the complete Vulkan feature probe required to select the correct driver and wrapper. WineD3D/OpenGL is the safe fallback. Zink and VirGL are also not enabled for the Bionic container path.

## Acceptance tests still required

1. Import ImageFS, Proton and FEXCore; verify imported manifest/version and checksum records.
2. Create a Bionic container; verify the prefix, WinHandler/WFM files and FEXCore DLLs.
3. Launch the Wine desktop and a basic Windows x64 application.
4. Verify audio, gamepad/input, keyboard, clipboard and window resize.
5. Verify WineD3D/OpenGL rendering on the Mali device.
6. Confirm existing glibc/Box64 containers still start.
7. Test FEXCore Extreme separately for frame pacing, crashes, heat and compatibility.

A successful Android build is only a compile check. No physical-device result or FPS improvement is claimed in this document.
