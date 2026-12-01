# Winlator NativeLike Performance

Android-only customization based on the pinned official Winlator source.

## Priority: reliable container creation and launch

The experimental Bionic/ARM64EC/FEXCore route, dual-root switching, embedded runtime payload, online multi-runtime manager, and custom container creation/launch patches have been removed from the **build path**. They made the core container lifecycle too fragile and were not validated on a physical device.

This branch now preserves the **official Winlator container lifecycle** without patches to container creation or launch:

1. First-launch setup installs the official RootFS and waits for its version marker.
2. The `+` button opens container configuration only after RootFS is valid; otherwise setup feedback should be shown.
3. `ContainerManager` allocates an ID and creates `xuser-N`.
4. The official container pattern initializes the Wine prefix.
5. Container configuration and registry settings are saved.
6. Launch activates the selected prefix and starts the official Wine/Box64 environment.

## Previous build failure

The embedded Bionic/Proton/FEXCore payload was approximately **290 MiB** before APK packaging. Gradle failed at `compressDebugAssets` with `Java heap space`. Other recent CI runs also failed during patch integration/validation. The simplified build no longer stages these assets.

## Simplified build

Only the pinned official Winlator source is built. No experimental runtime payloads are staged, and no container lifecycle patch is applied.

```bash
python3 scripts/validate-config.py
python3 -m py_compile scripts/*.py
bash scripts/prepare-upstream.sh
cd upstream/winlator/app
./gradlew --no-daemon assembleDebug
```

CI validates the upstream container lifecycle sources and compiles a debug APK. Passing CI is not proof of device runtime; acceptance requires physical-device checks.

## Device acceptance checklist

- [ ] Fresh install: RootFS first-run installation completes and its marker exists.
- [ ] `+` opens container editor (or clearly reports setup failure).
- [ ] Save creates `xuser-N` and its configuration.
- [ ] Container appears after returning/reopening the list.
- [ ] Run activates the selected prefix and starts Wine.
- [ ] Existing containers are not erased by app updates.

The official Winlator source and licenses are retained. Performance tuning is postponed until create/run works reliably.
