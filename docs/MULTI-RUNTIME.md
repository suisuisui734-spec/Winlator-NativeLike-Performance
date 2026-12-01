> Scope: this document describes only the existing glibc + x86_64 + Box64 compatibility path. It does not install or launch Bionic ARM64EC Proton packages. Do not remove its ARM64EC/Bionic filters until the separate Bionic/FEXCore importer, prefix-generation and launcher path is implemented.

# Optional multi-runtime Wine management

## Runtime manager

The app keeps the Wine manager supplied by the pinned official Winlator source. In release builds it is reachable from Settings → Advanced → Show optional Wine Runtime Manager and remains collapsed until requested.

The manager contains an online catalogue and a local import path. The online catalogue is fetched from the community-maintained Winlator Contents index at runtime and lists compatible Wine and Proton release assets. At the time the integration was checked, the index contained 18 Wine/Proton packages matching this project's x86-64 and non-Bionic filter; the live count changes as upstream publishes or removes entries. The manager excludes ARM64EC, ARM64, AArch64, and Bionic-layer variants because this app's runtime path is Linux x86-64 Wine through Box64.

For online packages, the manager resolves the GitHub release asset, requires the release-published SHA-256 digest, downloads the package only after user confirmation, verifies the digest, extracts it, and asks Box64 to run the candidate Wine executable. A failed digest or failed Wine-version probe prevents the package being installed as a container runtime.

The local import path can also import a compatible Wine tar archive from Android storage. It identifies the compression format from the file signature:

- XZ stream: `FD 37 7A 58 5A 00`
- Zstandard stream: `28 B5 2F FD`

The archive must be a Wine installation layout that the selected Box64 environment can run. The manager detects the actual `wine --version` from the imported directory before offering installation. The candidate directory is placed first in `BOX64_LD_LIBRARY_PATH` during that probe, followed by common x86-64 RootFS library directories.

## Package-specific runtime identity

Each online package receives a stable runtime key derived from its catalogue type and package name. The key is included in the installed Wine identifier and in that runtime's container-pattern filename. This is important because different Proton/Wine variants may report the same upstream Wine version. Without a package-specific identifier they could overwrite each other's runtime directories or prefix patterns.

The manager does not add a runtime to the installable list until the package download passes the published digest check and Box64 successfully reports a Wine version. Winlator then creates the package's prefix and pattern through its existing installer flow.

## Container relationship

The existing Winlator code supplies the important multi-runtime path:

1. `WineInstaller.getInstalledWineInfos()` enumerates the built-in runtime and installed Wine directories.
2. `ContainerDetailFragment` populates the Wine Version selector when additional versions exist.
3. Container creation saves the chosen `wineVersion` identifier.
4. `ContainerManager` extracts the container pattern associated with that identifier.
5. `XServerDisplayActivity` resolves the saved identifier and sets the matching runtime path before launching the container.

The selected runtime is therefore associated with the container, not globally switched for every container. Duplicating a container also preserves its selected runtime ID. Existing containers keep their current runtime. Changing their runtime in-place is deliberately not exposed because their prefix and container pattern were generated for the runtime selected at creation.

## Supported runtime scope

This is multi-version Wine support for Linux x86-64 Wine host builds executed by Box64 on arm64-v8a Android. It is not a generic plugin system for arbitrary emulator runtimes or different host ABIs. A Wine build has to match the app's RootFS libraries, archive layout, and Wine version detection.

The online catalogue flow adds a per-package runtime key and pattern filename to distinguish different builds that report the same Wine version.

## Validation

CI builds the APK and checks that the optional manager and container runtime wiring integrate into the pinned upstream app. Device validation is still required for:
- import from local XZ and Zstandard tar archives;
- Box64 version probe for each runtime;
- prefix and container-pattern generation;
- creating separate containers with different installed runtimes;
- starting each container and launching a Windows program.

A passing Android build does not prove every third-party runtime is compatible.
