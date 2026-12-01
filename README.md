# Winlator NativeLike Performance

An Android-focused development project based on the official [Winlator](https://github.com/brunodev85/winlator) codebase.

## Project goals

- Ship a validated Wine 11 runtime with the application instead of requiring a Wine Manager download.
- Improve Box64 configuration, frame pacing, compatibility, and sustained stability.
- Keep conservative compatibility defaults and per-container fallback paths.
- Avoid ARM64EC as the primary execution path.
- Validate on Android devices, with the Infinix Hot 50 4G as an initial target.

> "NativeLike" describes the intended responsiveness and user experience. It does not mean Windows x86/x64 code executes natively on an ARM Android device.

## Current status

This repository begins with an implementation scaffold and upstream audit. It is **not yet a complete Winlator fork**.

- Configuration profiles and validation scripts are included.
- A checksum-verified runtime staging helper is included as an integration starting point.
- Wine 11 runtime binaries are **not included**.
- The helper is **not yet wired into the upstream Wine/container lifecycle**.
- No Android APK has been built or device-tested from this repository.

Do not treat the example runtime manifests as production manifests. Replace placeholders only after a legally redistributable runtime has been built or obtained, its license notices have been included, and its archive has been verified.

## Repository layout

- `config/` — example runtime manifests.
- `profiles/` — compatibility, balanced, and performance profiles.
- `runtime-bundle/` — runtime staging helper source.
- `scripts/` — JSON and runtime manifest validation.
- `docs/` — upstream audit, implementation plan, and current limitations.

## Validate the scaffold

From the repository root:

```bash
python3 scripts/validate-config.py
python3 scripts/validate-runtime-manifest.py
```

The runtime manifest validator intentionally reports the example manifest as not production-ready while placeholder checksums remain.

## Upstream and licensing

The project uses the official Winlator project as its intended upstream base. Preserve upstream copyright and license notices when integrating or redistributing upstream code and components. Review each bundled component's license separately before packaging it.

## Development principles

1. Pin upstream revisions and build an unchanged baseline before modifying app behavior.
2. Keep the existing Wine/rootfs path available until bundled runtime startup is proven.
3. Verify runtime archive SHA-256 before extraction and stage updates non-destructively.
4. Do not claim performance improvements without repeatable device measurements.
5. Do not use unsafe overclocking or thermal-limit bypasses.
