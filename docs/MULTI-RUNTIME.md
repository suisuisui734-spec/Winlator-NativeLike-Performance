# Optional multi-runtime Wine management

## Runtime manager

The app keeps the Wine manager supplied by the pinned official Winlator source. In release builds it is reachable from Settings → Advanced → Show optional Wine Runtime Manager and remains collapsed until requested.

The manager can import a compatible Wine tar archive from Android storage, display installed versions, and remove an additional runtime when no container references it. The importer identifies the compression format from the file signature:

- XZ stream: `FD 37 7A 58 5A 00`
- Zstandard stream: `28 B5 2F FD`

The archive must be a Wine installation layout that the selected Box64 environment can run. The manager detects the actual `wine --version` from the imported directory before offering installation. The candidate directory is placed first in `BOX64_LD_LIBRARY_PATH` during that probe, followed by common x86-64 RootFS library directories.

## Container relationship

The existing Winlator code supplies the important multi-runtime path:

1. `WineInstaller.getInstalledWineInfos()` enumerates the built-in runtime and installed Wine directories.
2. `ContainerDetailFragment` populates the Wine Version selector when additional versions exist.
3. Container creation saves the chosen `wineVersion` identifier.
4. `ContainerManager` extracts the container pattern associated with that identifier.
5. `XServerDisplayActivity` resolves the saved identifier and sets the matching runtime path before launching the container.

The selected runtime is therefore associated with the container, not globally switched for every container. Existing containers keep their current runtime. Changing their runtime in-place is deliberately not exposed because their prefix and container pattern were generated for the runtime selected at creation.

## Supported runtime scope

This is multi-version Wine support for Linux x86-64 Wine host builds executed by Box64 on arm64-v8a Android. It is not a generic plugin system for arbitrary emulator runtimes or different host ABIs. A Wine build has to match the app's RootFS libraries, archive layout, and Wine version detection.

The current upstream version-based identifier does not distinguish two different Wine distributions that report exactly the same version. Such builds must receive distinct runtime identifiers and matching container-pattern filenames before they can safely coexist.

## Validation

CI builds the APK and checks that the optional manager and container runtime wiring integrate into the pinned upstream app. Device validation is still required for:
- import from local XZ and Zstandard tar archives;
- Box64 version probe for each runtime;
- prefix and container-pattern generation;
- creating separate containers with different installed runtimes;
- starting each container and launching a Windows program.

A passing Android build does not prove every third-party runtime is compatible.
