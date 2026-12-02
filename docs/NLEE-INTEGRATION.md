# NLEE integration with Winlator

## Scope

NLEE is integrated as a CPU/Box64 policy-validation layer in the pinned
official Winlator app. It does not replace Wine, Box64, DynaRec, or DynaCache.
The native JNI library is compiled into the existing Android app through its
existing CMake/Gradle native-build path.

## Launch sequence

1. Winlator extracts the selected Box64 binary before starting the guest.
2. `GuestProgramLauncherComponent` builds its normal environment using the
   existing preset manager.
3. NLEE reads the version token using upstream
   `Box64Utils.extractBinVersion(context)`.
4. Only exact Box64 `0.4.4` is accepted. Policy IDs map to the selected
   built-in presets: Conservative=0, Intermediate/Balanced=1, Performance=2.
5. NLEE validates the profile and the 11 allowlisted DynaRec environment
   variables, then returns them to the Java launcher.
6. The values are merged into the existing `EnvVars` before launch. Per-game
   environment overrides are applied afterward, preserving user overrides.
7. Stability and Custom presets bypass NLEE. Unknown Box64 versions or a
   missing JNI library return null and leave the original Winlator environment
   unchanged.

## Build integration

`scripts/prepare-upstream.sh` calls `scripts/integrate-nlee.py`. The script
copies the NLEE native/Java bridge sources into the pinned Winlator app,
registers `add_subdirectory(nlee)` in the existing native CMake project, and
adds the policy call immediately before the normal launch environment is
completed.

The app's existing ABI filter remains `arm64-v8a`; no second launcher or
parallel Box64 process is introduced.

## Limitations and validation

The initial NLEE profiles deliberately reproduce the existing audited
Winlator presets; this integration alone does not claim an FPS uplift. It
provides a version-gated, centrally validated policy path. Measure performance
on the same device/game/runtime/settings over repeated runs before changing
defaults or claiming gains.

A successful APK build verifies compilation and packaging only. Device tests
must still verify native library loading, Box64 0.4.4 acceptance, fallback on
other versions, all three mapped presets, and custom environment override
precedence.
