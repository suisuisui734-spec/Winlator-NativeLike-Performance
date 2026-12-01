# Winlator NativeLike Performance

Android-only build based on the pinned official Winlator source.

## Scope (simplified)

Removed from the build and branch working files: experimental Bionic/ARM64EC/FEXCore, multi-runtime selection/import, dual-root switching, oversized embedded runtime payloads, and experimental launcher changes.

The project now keeps the **official Winlator container create and launch implementation**. Only three small reliability changes are applied:

- The `+` action gives clear feedback and retries the official RootFS installer if system files are invalid.
- RootFS installation is single-flight and exception-safe, preventing duplicate setup requests from leaving the install state stuck.
- Returning from the container editor refreshes the list; empty-state visibility updates correctly.
- If the stock container creation callback returns null, the editor reports failure rather than silently closing.

## Normal lifecycle

1. First launch installs the RootFS.
2. The RootFS validity/version marker is checked before container creation.
3. Stock `ContainerManager` allocates `xuser-N`, extracts the matching Wine prefix pattern and saves config.
4. Stock launch activates the selected prefix and starts Wine/Box64.

## Build validation

CI checks the pinned upstream/app submodule revisions, patch anchors, source lifecycle assertions and builds a debug APK. Passing CI does **not** substitute for testing on the device.

## Device checklist

- [ ] Fresh install finishes RootFS setup and shows a success/version marker.
- [ ] `+` opens the container editor.
- [ ] Save creates an `xuser-N` folder and config.
- [ ] Container appears after returning or reopening the list.
- [ ] Run starts the selected container.
- [ ] Existing container data remains intact.

No performance tuning or extra runtime features will be added until create/run works reliably.
