# Official upstream integration

## Pinned source

This project tracks the official Winlator repository as a Git submodule:

- Upstream: https://github.com/brunodev85/winlator
- Pinned upstream commit: `30aafbdb9eea47b92669201621e03cd2cf04540d`
- Official app submodule: https://github.com/brunodev85/winlator-app
- Pinned app submodule commit: `a030f552f452158a2db64fdb32b490fa19c0b48d`
- Upstream Winlator commit date: 2026-11-02
- App submodule commit date: 2026-09-14

The upstream root repository itself declares `app`, `gladio`, and `vortek` as submodules. Use recursive submodule initialization so all three exact upstream gitlinks are obtained.

## Local checkout

```bash
git clone --recurse-submodules https://github.com/suisuisui734-spec/Winlator-NativeLike-Performance.git
cd Winlator-NativeLike-Performance
git submodule update --init --recursive
bash scripts/prepare-upstream.sh
```

## Project patch applied

`patches/0001-box64-balanced-default.patch` changes the Box64 fallback/default preset from `PERFORMANCE` to `INTERMEDIATE`.

Why this is the first change:

- Upstream `Box64Preset.DEFAULT` is `PERFORMANCE`.
- Its performance preset enables more aggressive dynarec choices (including larger blocks, native flags, and a longer forward window).
- `INTERMEDIATE` keeps safe flags enabled, keeps native flags disabled, and uses a more moderate block setting.
- Existing containers that already persist a Box64 preset are not rewritten. New containers and configurations without an explicit preset use the balanced default.
- Users can still select `STABILITY`, `CONSERVATIVE`, or `PERFORMANCE` per container.

This is a conservative default, not a claim of higher FPS. Device/game benchmarks are still required.

## Runtime integration boundary

The inspected pinned app declares `MAIN_WINE_VERSION = 10.10`. Wine 11 is a separate deliverable and cannot be enabled by changing that constant alone.

The runtime installation path also creates a Wine prefix and a per-version container-pattern archive. The rootfs currently contains the upstream main Wine. A bundled Wine 11 package must include a verified ARM64-host Wine runtime and license notices, be staged into the installed-Wine directory, then pass the existing Wine-prefix generation path before containers can select it.

No Wine 11 archive is checked into this repository yet. Do not remove or overwrite the upstream Wine 10.10/rootfs path while the bundled runtime is unverified.

## Build

The GitHub Actions workflow `.github/workflows/android-debug.yml` initializes nested submodules, applies the patch, and attempts a debug APK build. A successful CI artifact proves compilation only; it does not prove startup or game compatibility on the Infinix Hot 50 4G.
