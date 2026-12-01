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
- Runtime manifest examples and a SHA-256 staging helper are included.
- A GitHub Actions workflow initializes submodules, applies the project patch, and attempts a debug APK build.

## Important limitations

This is an upstream-based customization scaffold, not yet a completed Wine 11 distribution.

- The pinned upstream app baseline declares Wine 10.10 as its main Wine.
- No Wine 11 runtime archive/binaries are included yet.
- The runtime staging helper is not yet wired into the app's first-run or Wine-prefix generation lifecycle.
- A successful CI APK build (when available) proves compilation only; it does not prove app startup or game compatibility.
- No Infinix Hot 50 4G device test has been performed from this repository.

Do not replace the upstream Wine/rootfs path until a legally redistributable Wine 11 ARM64-host runtime and its version-specific container pattern have been built, hash-verified, and tested. Keep the existing Wine selection and fallback path available during development.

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
