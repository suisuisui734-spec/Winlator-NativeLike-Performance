# Winlator NativeLike Performance — Bionic Proton ARM64EC

Android-only Bionic build under the **Winlator NativeLike Performance** identity.

## Source and architecture

- Base source: Pipetto-crypto Winlator Bionic CMod, pinned to `43d2bab51d0cceb5668e8dea9335085432dfad6c` (branch `winlator_bionic`).
- Filesystem: Bionic ImageFs and its native installer. This is not the glibc build and does not use the Winlator Mali fork.
- ARM64EC: the Bionic CMod ARM64EC Wine detection and direct launcher path are retained.
- Emulator: FEXCore selection and FEXCore component manager are retained for ARM64EC; the launcher selects the FEX HODLL path when FEXCore is active.
- Container creation: the selected Wine/Proton version's own prefix pack is expanded into the container. Containers are read again when the Containers tab resumes.

## Content catalog and runtime selection

The Contents screen uses the maintained Winlator-CMOD catalog at
`https://raw.githubusercontent.com/nicholasx417/WinNative-Components/main/contents.json`.
A saved custom catalog URL is tried first; when it is unavailable or does not return usable records, the app retries the default catalog. The catalog is parsed only for content types supported by this source base.

The container Wine/Proton selector lists only locally installed profiles whose runtime binary directory, library directory, and `prefixPack` file are present. Downloadable remote catalog entries are not treated as installed runtimes. The removed built-in Proton 9 selectors are not offered.

## Online Proton ARM64EC

The Components screen has a **Download Latest Proton ARM64EC** action. It queries the GameNative Proton Wine latest-release API and selects only the Winlator CMod asset matching `proton-wine-*-arm64ec.wcp.xz`.

The downloader:
1. Resolves the latest release at runtime, rather than pinning an old Proton archive into the APK.
2. Requires GitHub's published SHA-256 digest and rejects the archive if its bytes or declared size do not match.
3. Passes the verified WCP.XZ through the existing CMod profile parser, trust checks, Wine/prefix validation and installation flow.
4. Leaves the runtime selectable in the existing Wine/Proton version selector. The matching prefix pack is used during container creation.

The latest release checked while preparing this update is Proton Wine 11.0-3 (tag `proton-11.0-3-20261201`). The release also warns that the build is for testing and may cause instability, so the app fetches the current latest asset each time instead of treating this specific release as permanently current.

## Build and verification

GitHub Actions checks out recursive submodules, validates the patched Bionic source, builds `:app:assembleDebug`, checks the APK's actual package ID and launcher label, and uploads the debug APK.

A successful CI build validates compilation and package identity. It does not replace a real-device test of ImageFs installation, downloading the runtime, creating a container, and launching a Windows application.
