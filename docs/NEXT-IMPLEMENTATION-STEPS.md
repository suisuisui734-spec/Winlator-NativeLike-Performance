# Next implementation steps

## Implemented in source integration

1. The app preparation script now copies the Wine 11 installer class and its manifest into the pinned Winlator app module.
2. RootFSInstaller.installIfNeeded() invokes the bundled installer when the existing RootFS is ready; a successful fresh RootFS install invokes it after extraction.
3. The installer validates the bundled archive SHA-256 before extraction to /opt/installed-wine/.wine11-staging.
4. It asks upstream WineInstaller.findWineVersionAsync() to identify the runtime and accepts only Wine 11.
5. It starts the existing XServerDisplayActivity with generate_wineprefix=true; upstream WineInstaller.generateWineprefix() creates the prefix and version-specific container-pattern archive.
6. On the next app start, the installer checks for both the final runtime directory and its matching container-pattern archive. Failed or interrupted installation retains the upstream Wine fallback.

## Remaining work

1. Supply a legally redistributable or source-built Wine 11 runtime archive for Android/Linux ARM64 host ABI with x86 and x86_64 Windows guest support.
2. Add the archive at runtime-bundle/assets/runtime/wine11/wine11-runtime.tzst, set bundle_state to ready, and record its real SHA-256 in the adjacent manifest. The build preparation script rejects a missing or mismatched payload when the manifest claims readiness.
3. Run python3 scripts/integrate-bundled-wine11.py against the pinned recursive upstream checkout, then build assembleDebug.
4. Verify fresh install, existing RootFS upgrade, prefix generation, the Wine 11 entry in the container selector, container creation, restart recovery, and failure fallback.
5. Test on the Infinix Hot 50 4G. Record frame-time distributions, cold-start time, memory, thermal behavior, and crash rate before claiming performance gains.

## Current status

The installer source is now wired into the app preparation/integration path, but Wine 11 binaries are not included. The asset manifest remains disabled, APK compilation is not yet verified, and there has been no device test. The upstream Wine 10.10 path remains available as the fallback.