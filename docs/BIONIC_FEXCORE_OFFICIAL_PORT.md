# Bionic + FEXCore port onto Official Winlator

## Scope

This work keeps `brunodev85/winlator` as the only application source base. The Pipetto Bionic CMod tree is a **read-only architecture reference**. It is not a Git submodule, build input, or source tree copied into the app.

Pinned upstreams on this branch:

- Winlator main repository: `30aafbdb9eea47b92669201621e03cd2cf04540d`
- Winlator app submodule: `a030f552f452158a2db64fdb32b490fa19c0b48d`

## What the Official source currently does

| Concern | Official implementation | Why Bionic/ARM64EC needs a deliberate port |
|---|---|---|
| First-run filesystem | `MainActivity` calls `RootFSInstaller.installIfNeeded()`; `RootFSInstaller` extracts `rootfs.tzst` and writes `.rfs_version`. | A Bionic ImageFS needs its own version marker, installer, payload verification, upgrade and rollback rules. The existing installer must not erase or mislabel it. |
| Filesystem abstraction | `RootFS.find(context)` resolves the app-private `rootfs` directory; its helper paths and Wine default are glibc-oriented. | ImageFS uses a different layout and default Wine location. It must coexist with the official RootFS until migration and rollback are proven. |
| Container creation | `ContainerManager` creates the container directory and extracts a Wine-version container pattern. | ARM64EC requires the matching runtime's prefix pack/template, not a normal x86-64 Wine container pattern. |
| Wine identity | `WineInfo` parses `wine-<version>-<arch>` only for the current x86/x86_64 model. | Proton/Wine type, ARM64EC ABI, installed path and prefix identity must be explicit and persisted. A string in a spinner is not an ABI probe. |
| Guest launch | `GuestProgramLauncherComponent` builds a Box64 command and sets Box64 environment variables. | ARM64EC launch is a different execution path: the selected compatible ARM64EC Wine host must be invoked directly and the correct WoW64 module must be available. |
| Components | Official uses `GeneralComponents` and its installable-component model. | FEXCore and WoWBox64 need compatible package definitions, checksums, install/uninstall lifecycle, version selection and per-container DLL deployment. |
| Native support | Official CMake builds the Winlator native library, fake input and existing renderer dependencies. | Bionic process support and SysV shared-memory compatibility require a reviewed native build integration; adding Java UI alone is insufficient. |

## Required implementation sequence

### 1. Bionic filesystem backend — not yet implemented

Introduce a separate backend object (do not replace `RootFS` in-place):

- Own app-private directory, e.g. `files/bionic-imagefs`.
- Independent ImageFS version marker and integrity manifest.
- Atomic install: download/import to staging, verify archive and required paths, then promote.
- Never delete `files/rootfs`, installed official Wine runtimes, or existing containers during Bionic install or rollback.
- Explicit backend identity in container metadata. The selected backend must resolve consistently in file manager, container manager, Wine installer, X server environment, audio and launcher.
- A failed or incomplete Bionic install must leave Official RootFS usable.

**Payload blocker:** the Bionic reference branch's historical build script downloads a split `imagefs.txz` and its checksum from the old `winlator3/winlator-extra` GitLab location. That payload location has not been verified as currently accessible, so this port must not hard-code it as a trusted production source. Before implementation can ship, identify a maintained, immutable payload source with a published SHA-256, architecture and licensing/provenance information.

### 2. Wine/Proton runtime identity and ABI checks — not yet implemented

Extend the official runtime model so the identity is structured rather than inferred from a dropdown label:

- Runtime family: Wine or Proton.
- Host ABI: glibc x86_64, Bionic ARM64EC, or another explicitly supported ABI.
- Guest architecture and WoW64 mode.
- Installed runtime path and immutable package digest.
- Exact container prefix/template associated with that runtime.

Installation must validate ELF class, machine and dynamic dependencies before promotion. A 64-bit ELF check alone does not establish ARM64EC compatibility.

### 3. FEXCore/WoWBox64 lifecycle — not yet implemented

Pinned candidates are listed in `porting/component-candidates.json`: FEXCore 2611.1 PPA stable and WOWBox64 0.4.5, each with release size and SHA-256 metadata. The plain FEXCore PPA package is selected for initial compatibility work; its `-unix` variant is deliberately not selected until the exact Wine/Proton runtime proves it supports the FEX unixlib loader. CI now downloads these pinned WCP candidates, checks byte size and SHA-256, inspects the Zstandard tar members and `profile.json` mappings, and rejects unsafe paths or missing FEX DLLs. Passing this archive check does not prove runtime ABI compatibility or device functionality.


A first inventory of candidate WCP artifacts is recorded in \`porting/component-candidates.json\`. It currently records immutable GitHub release URLs and published SHA-256 values for:
- FEXCore 2611 packages from \`merkezekre2026/fexcore-wcp\` and \`The412Banner/Nightlies\`.
- WOWBox64 0.4.5 from \`The412Banner/Nightlies\`.

The FEXCore package publisher documents a WCP manifest plus \`system32/libarm64ecfex.dll\` and \`system32/libwow64fex.dll\`. This documents the expected payload shape, but is not proof the archive has been inspected or works with the Official RootFS. These artifacts are candidate component payloads only; no FEXCore/WOWBox64 selection is exposed in the APK.

Use Official's component manager rather than importing CMod's Content framework wholesale:

- Add FEXCore and WoWBox64 package definitions with version, URL, SHA-256 and expected files.
- Stage and verify archive contents before installation.
- Track installed versions and remove only packages not used by a container.
- Store the selected WoW64 implementation and version per container.
- Deploy the correct `libwow64fex.dll` or WoWBox64 DLL set into the matching prefix's `system32`; do not extract it into an unrelated container.

### 4. ARM64EC launcher — not yet implemented

The launcher must resolve a structured runtime descriptor. For ARM64EC it must:

- Confirm the runtime host ABI is supported by the selected Bionic backend.
- Resolve the actual executable within the installed runtime.
- Select FEXCore or WoWBox64 only when its payload is installed and compatible.
- Set the matching WoW64 module and required environment.
- Refuse launch with an actionable error if the binary, module or prefix is missing.

The normal Box64 path remains unchanged for the Official glibc runtime.

### 5. Native integration and device gates — not yet implemented

Review whether the Bionic process environment needs the Android SysVSHM shim, linker integration, or other native libraries. Integrate only the required code into the Official CMake build, with explicit ABI and license checks.

Required validation before calling the port complete:

1. CI compiles Official-source APK and checks package identity.
2. Automated archive tests cover corrupted, incomplete and mismatched payloads.
3. Device installs Bionic ImageFS without overwriting Official RootFS.
4. A new Bionic container is created from the correct ARM64EC prefix pack.
5. FEXCore and WoWBox64 variants can be switched per container without cross-contaminating prefixes.
6. A Windows application launches and exits cleanly.
7. Repeatable device tests record frame time, FPS, temperature and stability against Official Box64 using the same game, scene, resolution and graphics configuration.

## Current release statement

This branch is **port preparation**, not a Bionic/ARM64EC release. The current app continues to use Official RootFS + Box64. Do not display Bionic, ARM64EC or FEXCore as available features until the implementation and device gates above pass.
