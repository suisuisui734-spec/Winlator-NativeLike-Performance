# Official upstream integration

## Pinned source

- Official upstream: https://github.com/brunodev85/winlator
- Pinned Winlator commit: 30aafbdb9eea47b92669201621e03cd2cf04540d
- Official app submodule: https://github.com/brunodev85/winlator-app
- Pinned app commit: a030f552f452158a2db64fdb32b490fa19c0b48d
- The upstream root repository declares app, gladio, and vortek as submodules. Use recursive submodule initialization.

## Project patch applied

patches/0001-box64-balanced-default.patch changes the Box64 fallback/default preset from PERFORMANCE to INTERMEDIATE. Existing containers that persist a preset are not rewritten. This is a conservative default, not a claim of higher FPS.

## Runtime integration boundary

The pinned app declares MAIN_WINE_VERSION = 10.10. Wine 11.0 is a separate versioned runtime and must not replace the upstream main Wine blindly.

The app's GuestProgramLauncherComponent invokes Linux x86-64 Wine through /usr/local/bin/box64 inside RootFS. Therefore the correct host runtime for an arm64-v8a Android phone is Linux x86-64 ELF/glibc, executed by Box64. This is not an ARM64/Bionic Wine binary.

The runtime build targets the x86_64 and i386 Windows PE architectures using Wine 11 new WoW64 mode. ARM64EC is deliberately excluded. Source is pinned to wine-mirror/wine tag wine-11.0, commit db11d0fe6a169c457e23d007e20404643d067aa8.

The installer verifies the bundle digest and architecture metadata, stages the archive below /opt/installed-wine, and invokes upstream WineInstaller version detection. It then delegates prefix and version-specific container-pattern generation to XServerDisplayActivity and WineInstaller.generateWineprefix(). The upstream Wine 10.10 runtime remains the fallback.

## Build and validation

scripts/build-wine11-runtime.sh builds the pinned source, validates the x86-64 ELF loader and guest directories, and creates a Zstandard archive. scripts/prepare-wine11-manifest.py writes the digest calculated from that actual archive. The workflow .github/workflows/wine11-runtime.yml uses the runtime payload to build the APK and uploads both the archive and APK.

The tracked manifest remains payload-not-included until the build produces a valid archive. The source build and app workflow still require a successful Wine build CI run and device testing before the runtime can be considered production-ready.

See docs/WINE11-RUNTIME-BUILD.md for the full build workflow.
## New-container Wine selection

When RootFS is ready, the bundled-runtime installer checks for Wine 11.0 and installs it once into the shared versioned Wine directory. This must happen before creating individual containers: Wine 11.0's prefix and container-pattern archive are shared installation assets, while each new container receives its own prefix from that pattern. The new-container Wine version spinner now automatically selects exact Wine 11.0 when it is present. Existing containers keep their saved Wine version and are not silently migrated. If the runtime payload is absent or installation fails, the upstream main Wine remains the fallback and is used for new containers.
