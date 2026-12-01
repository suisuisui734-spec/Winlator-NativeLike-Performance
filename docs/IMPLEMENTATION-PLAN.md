# Implementation plan

## Stage 0 — source pin and reproducibility
- Pin the upstream repository commit and app submodule SHA.
- Record submodule URLs and license notices.
- Reproduce upstream build before modifying app behavior.

## Stage 1 — runtime inventory
- Map Wine runtime directories, component manager logic, first-run installation, and container filesystem generation.
- Identify all runtime selection paths and any download/install dependencies.
- Produce a manifest for bundled Wine runtime assets, version, ABI, license, and SHA-256.

## Stage 2 — bundled runtime integration
- Add a bundled runtime manifest and verify integrity before extraction.
- Keep container-specific prefix data separate from shared runtime files.
- Preserve an upgrade/migration path and allow rollback to the upstream selection mechanism during testing.
- Avoid shipping assets without their required license notices.

## Stage 3 — performance/stability instrumentation
- Log launch stage timings and optional frame-time summaries.
- Keep user-facing logs privacy-preserving; no file contents or personal paths in telemetry.
- Add per-game compatibility overrides and conservative presets.

## Stage 4 — device validation
- Build debug APK, smoke-test first launch, create container, launch a benign test app, and check shutdown/relaunch.
- Compare repeatable frame-time and thermal measurements against upstream baseline.
- Only promote changes after stability and regression checks.
