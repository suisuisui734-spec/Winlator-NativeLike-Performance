# Winlator NativeLike Performance

An Android-only Winlator customization based on the pinned official Winlator source.

## Project direction

This project uses a **multi-runtime Wine model**, not tied to one fixed Wine release.

- The built-in Winlator Wine runtime remains available as the default fallback.
- The optional Wine Runtime Manager includes an online Wine/Proton catalogue and a local manual-import option.
- The online catalogue is fetched at runtime from a community-maintained index; compatible release packages are downloaded only when selected.
- Online packages must provide a GitHub-published SHA-256 digest, pass archive extraction and a Box64 Wine-version probe, and then complete Winlator's normal prefix-generation flow.
- Local manual runtime import accepts tar archives compressed with XZ (`.tar.xz`) or Zstandard (`.tar.zst` / `.tzst`).
- Every successfully installed runtime detected by the manager is listed in the Wine Version selector when creating a container.
- Each new container stores its own Wine runtime identifier and uses the corresponding container-prefix pattern.
- Existing containers retain their saved runtime. Their runtime selector remains locked during editing to avoid changing the Wine executable underneath an existing prefix without a migration.

The target is arm64-v8a Android using Box64 to run compatible Linux x86-64 Wine host binaries. This is not a promise that arbitrary runtimes, ARM64EC, Bionic-only binaries, or unrelated emulator runtimes can run. A runtime must match Winlator's expected archive layout, ABI, libraries, and Wine version-detection behavior.

## Runtime manager

The Wine Runtime Manager is optional and collapsed by default. Open Settings → Advanced → **Show optional Wine Runtime Manager** to reveal it.

From there users can:
1. Browse the online Wine/Proton catalogue, or import a compatible runtime archive from device storage.
2. Select a package and confirm its download; the app verifies its published SHA-256 before extraction.
3. Let Box64 test the package's Wine executable and detect its actual Wine version.
4. Generate its Wine prefix and a package-specific container-pattern archive through the existing Winlator installer flow.
5. Remove an additional runtime only when no container is using it.

The manager is not required to create or run containers. The built-in runtime continues to work when no extra runtime is installed.

## Container runtime selection

Container creation reads the installed runtime list from Winlator's native Wine manager. If additional runtimes are installed, the Wine Version field appears in the container settings. The selected runtime is saved in the container configuration.

At startup, Winlator reads that saved identifier, resolves the matching installation under `/opt/installed-wine`, and launches the container with that runtime. Container creation also extracts the prefix pattern generated for the selected runtime; it does not silently substitute a hard-coded Wine version.

The container settings and execution flow remain based on the official Winlator source rather than mixing unrelated forks. The standard Winlator tabs, graphics settings, DX wrapper, audio, environment variables, drives, and Box64 options remain intact.

## Compatibility and limitations

- The online source is a community catalogue, not an official Wine/Valve/Winlator service. Its contents can change independently of the APK.
- The runtime manager accepts compatible XZ- or Zstandard-compressed Wine tar archives (including WCP release packages). A ZIP containing an arbitrary installer is not a Wine runtime archive and is not accepted.
- The archive must contain a recognizable Wine installation with a `bin/wine` executable and required runtime files. The version probe must succeed through Box64.
- The runtime must be compatible with the app's RootFS and Box64 environment. A runtime downloaded for another host ABI or execution layer may fail validation or launch.
- Different Wine builds reporting the same Wine version may collide in Winlator's current version-based installation identifier. Such variants need distinct runtime identifiers before they can safely coexist.
- Changing runtime for an existing container is intentionally not enabled because its prefix and version-specific container pattern were created for the selected runtime.
- Successful CI compilation does not prove that every third-party runtime starts correctly. Device testing is required.

## Build

The normal Android debug workflow builds one APK. Runtime versions are managed optionally inside the installed app; no separate runtime artifact is required.

1. Open GitHub Actions.
2. Run **Android debug build - Multi Wine Runtime**, or create a pull request to trigger it.
3. Download the `winlator-nativelike-multi-runtime-debug` artifact from the completed run.

The workflow checks project configuration, prepares the pinned official Winlator source, builds the debug APK, and uploads that APK. Extra Wine runtimes are imported by the optional in-app manager after installation.

## Source layout

- `upstream/winlator` — pinned official Winlator source and recursive submodules.
- `patches/` — project-specific Box64 defaults.
- `profiles/` — configuration examples.
- `scripts/integrate-multi-runtime.py` — optional multi-runtime integration into the pinned app source.
- `scripts/prepare-upstream.sh` — reproducible upstream preparation.

## Development principles

1. Preserve the official Winlator runtime and RootFS fallback.
2. Keep each container's selected runtime explicit and persistent.
3. Validate archive format and runtime launch before reporting an installation as successful.
4. Avoid mixing app forks or copying entire mod implementations without checking their launch and prefix assumptions.
5. Do not claim performance improvements without repeatable device measurements.
