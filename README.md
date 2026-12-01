# Winlator NativeLike Performance

An Android-focused customization project based on the official [Winlator](https://github.com/brunodev85/winlator) codebase.

## Project goals

- Bundle a validated Wine 11 runtime in the app instead of requiring a Wine Manager download.
- Improve Box64 configuration, frame pacing, compatibility, and sustained stability.
- Keep conservative compatibility defaults and per-container fallback paths.
- Avoid ARM64EC as the primary execution path.
- Validate on Android devices, with the Infinix Hot 50 4G as an initial target.

> "NativeLike" describes the intended responsiveness and user experience. It does not mean Windows x86/x64 code executes natively on an ARM Android device.

## Current implementation

- The official Winlator upstream repository is pinned as a recursive Git submodule under `upstream/winlator`.
- The official Winlator app submodule is pinned to the exact commit referenced by that upstream revision.
- A project patch changes the Box64 default for new containers from `PERFORMANCE` to `INTERMEDIATE`; saved presets on existing containers are retained.
- Compatibility, Balanced, and Performance profile examples use upstream Box64 preset identifiers.
- A bundled Wine 11 installer is integrated into the pinned app source by scripts/integrate-bundled-wine11.py.
- The installer runs after RootFS is ready, verifies the asset SHA-256, detects the Wine version through upstream WineInstaller, and launches the existing XServerDisplayActivity prefix-generation flow.
- The existing WineInstaller.generateWineprefix() remains the authority for generating Wine prefixes and version-specific container-pattern archives.
- The installed Wine 11 runtime is exposed through Winlator's existing installed-Wine list and container-version selector.
- A GitHub Actions workflow initializes submodules, applies project integrations, and attempts a debug APK build.

## Important limitations

This is an upstream-based customization scaffold, not yet a completed Wine 11 distribution.

- The pinned upstream app baseline declares Wine 10.10 as its main Wine.
- No Wine 11 runtime archive/binaries are included yet.
- The app-side installer integration is present, but the Wine 11 runtime payload is still absent. The asset manifest deliberately remains payload-not-included, so current builds safely retain the upstream Wine runtime.
- The integration and build have not yet been verified by a successful APK build or a device run. A successful CI build would prove compilation only, not app startup or game compatibility.
- No Infinix Hot 50 4G device test has been performed from this repository.

When a verified payload is added, set bundle_state to ready and replace the placeholder SHA-256 with the exact archive digest. The runtime must use the Android/Linux ARM64 host ABI and provide x86 plus x86_64 Windows guest support. Do not remove the upstream Wine/rootfs fallback until runtime startup and container creation have been tested on-device.

## Repository layout

- `upstream/winlator` — pinned official Winlator source and its recursive submodules.
- `patches/` — project-specific source changes applied to the pinned app submodule.
- `config/` — example runtime manifests.
- `profiles/` — compatibility, balanced, and performance profiles.
- `runtime-bundle/` — checksum-verifying asset staging helper source.
- `scripts/` — configuration validation and upstream patch preparation.
- `docs/` — audit, integration plan, and current limitations.

## Validate and prepare source

```bash
git clone --recurse-submodules https://github.com/suisuisui734-spec/Winlator-NativeLike-Performance.git
cd Winlator-NativeLike-Performance
python3 scripts/validate-config.py
python3 scripts/validate-runtime-manifest.py
bash scripts/prepare-upstream.sh
```

## Build manually

```bash
cd upstream/winlator/app
chmod +x gradlew
./gradlew --no-daemon assembleDebug
```

The automated debug build is configured in `.github/workflows/android-debug.yml`.

## Upstream and licensing

The official Winlator project is licensed under LGPL-2.1. Preserve upstream copyright and license notices. The upstream repository, app, gladio, and vortek are pinned through their original Git submodules. Review each bundled component's license separately before packaging it.

## Development principles

1. Pin upstream revisions and build an unchanged baseline before changing app behavior.
2. Keep the upstream Wine/rootfs path available until bundled runtime startup is proven.
3. Verify runtime archive SHA-256 before extraction and stage updates non-destructively.
4. Do not claim performance improvements without repeatable device measurements.
5. Do not use unsafe overclocking or thermal-limit bypasses.
