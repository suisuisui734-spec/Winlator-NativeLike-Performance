# Official Winlator upstream audit (initial)

**Upstream:** `brunodev85/winlator`
**Observed upstream tree SHA:** `30aafbdb9eea47b92669201621e03cd2cf04540d`
**Observed app submodule SHA:** `a030f552f452158a2db64fdb32b490fa19c0b48d`
**Audit status:** remote tree inspection only; no upstream checkout or Android build in this workspace.

## Verified structure

- `app` is a submodule pointing to `brunodev85/winlator-app`.
- `gladio` and `vortek` are graphics-related submodules.
- `installable_components` includes Box64, DXVK, Turnip, VKD3D and WineD3D component directories.
- The app submodule contains a bundled Box64 0.4.4 archive (`box64-0.4.4.tzst`, approx. 4.54 MB in Git tree metadata), Box64 default config, environment-variable metadata, and a container-pattern archive (`container_pattern.tzst`, approx. 7.4 MB).
- The official release notes identified Winlator 11.2 as the latest release seen during this initial audit; versions must be rechecked and pinned before a reproducible build.

## Implications for the project

1. Keep the upstream app submodule and its integration points; do not replace the whole runtime/container lifecycle before understanding it.
2. Runtime bundling should be implemented as a package manifest + integrity check + migration-aware installer, not by deleting Wine Manager paths blindly.
3. Box64 settings must remain per-container/per-game where the upstream supports this. Use conservative defaults and compatibility overrides rather than global aggressive tuning.
4. Graphics components are modular; maintain driver/wrapper selection and fallback behavior.
5. Measure startup time, frame-time consistency, crash rate, and thermal behavior. Do not claim native execution or guaranteed performance uplift.

## Planned audit targets in the app submodule

- App initialization / first-run extraction
- Container filesystem setup and rootfs pattern extraction
- Wine/runtime component install and selection
- Box64 launch environment and preset handling
- Graphics driver and DX wrapper selection
- Container creation, persistence, and upgrade migration
- Build variants, ABI configuration, native dependencies, and Gradle setup

## Limitations

This report is based on GitHub tree metadata and README/release information, not a full local source checkout. No code in upstream has been modified; no APK has been built or tested.
