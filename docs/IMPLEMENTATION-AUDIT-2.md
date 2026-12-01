# Implementation Audit 2 — Runtime & container path

## Upstream files examined

- `com.winlator.core.WineInfo`: declares `MAIN_WINE_VERSION = "10.10"`, `MAIN_WINE_INFO` and Wine identifiers.
- `com.winlator.core.WineInstaller`: extracts a selected Wine archive into `/preinstall/wine`, detects executable/bitness, generates a wineprefix, and compresses container pattern data.
- `com.winlator.xenvironment.RootFSInstaller`: rootfs versioning, installation/extraction, rootfs reset and compact-container-pattern generation.
- `com.winlator.container.ContainerManager`: creates/duplicates/removes containers and extracts the matching container pattern.
- `com.winlator.container.Container`: stores Wine version selection, Box64 preset, graphics wrapper and environment variables per container.
- `com.winlator.core.GeneralComponents`: components are installed/selected independently and built-in names are listed by component type.

## Key design consequence

Bundling a Wine runtime should not simply overwrite `MAIN_WINE_VERSION` or replace rootfs `/opt/wine` blindly. Wine version identity, prefix-pattern generation, rootfs versioning, and existing container migration are coupled. Runtime installation needs its own versioned directory and a compatibility check before a container is switched to it.

## Proposed safe migration

1. Keep the upstream Wine runtime and rootfs untouched as fallback.
2. Add an explicit bundled runtime identity (e.g. `wine-11-bundled`) that resolves to a versioned runtime directory.
3. Stage assets to a temporary file/directory; verify SHA-256 before promotion.
4. Only promote after required files, executable ELF architecture and directory layout pass validation.
5. Preserve the old runtime and prefix until test containers launch successfully; no destructive migration on first boot.
6. Make runtime choice per-container, with fallback to upstream Wine if bundle validation or startup checks fail.
7. Do not advertise Wine 11 bundled until licensed binaries/source build, checksums, test evidence, and ABI validation are available.

## Performance stance

Do not force a single global Box64 performance preset. Keep compatibility/stability as default and expose per-container presets. Avoid unsafe CPU clock/thermal controls. Measure cold-start time, frame pacing, crash rate, and temperature in repeatable game tests before claiming improvements.

## Current blockers

- Full upstream source tree is not cloned into the working folder; source was inspected through GitHub tree and raw file fetches.
- No Wine 11 ARM64-host runtime archive or source build output is included.
- Android SDK/NDK build was not run; no APK produced.
