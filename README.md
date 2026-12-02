# Winlator NativeLike Performance

Android customization built on the **official brunodev85/winlator source**, with a project-owned Box64 tuning profile and the existing official-source multi-runtime Wine integration.

## Source of truth

- Main source: https://github.com/brunodev85/winlator, pinned to commit 30aafbdb9eea47b92669201621e03cd2cf04540d.
- App source: https://github.com/brunodev85/winlator-app, pinned to commit a030f552f452158a2db64fdb32b490fa19c0b48d.
- The repository submodule remains https://github.com/brunodev85/winlator.git.
- No Pipetto CMod or Winlator Mali submodule is used on this branch. NativeLike changes are applied as small, reviewable integration scripts and patches on top of the pinned official source.

## NativeLike Box64 tuning

New containers default to **NativeLike Balanced** instead of the stock Performance preset. It is a moderate DynaRec configuration intended to avoid the most aggressive code-block and CALL/RET transformations as the default, while enabling common fast paths.

| Box64 variable | NativeLike Balanced | Intent |
|---|---:|---|
| BOX64_DYNAREC_SAFEFLAGS | 1 | Common CALL/RET flag handling |
| BOX64_DYNAREC_FASTNAN | 1 | Fast NaN handling |
| BOX64_DYNAREC_FASTROUND | 1 | Fast rounding path |
| BOX64_DYNAREC_X87DOUBLE | 0 | Permit float use where possible for x87 |
| BOX64_DYNAREC_BIGBLOCK | 2 | Larger blocks without the most aggressive mode |
| BOX64_DYNAREC_STRONGMEM | 0 | No extra strong-memory emulation |
| BOX64_DYNAREC_FORWARD | 128 | Conservative forward-block search |
| BOX64_DYNAREC_CALLRET | 0 | Keep the default jump-table CALL/RET path |
| BOX64_DYNAREC_WAIT | 1 | Wait for DynaRec blocks to be ready |
| BOX64_DYNAREC_NATIVEFLAGS | 1 | Use host flags where supported |
| BOX64_DYNAREC_WEAKBARRIER | 1 | Weak-barrier mode |

The stock **Stability**, **Conservative**, **Intermediate**, and **Performance** choices remain available. The Performance preset is still available for per-game testing; it is not forced globally because aggressive DynaRec settings can help one game and destabilize another. Box64 documents BIGBLOCK=2 as the normal larger-block mode and describes the trade-offs of DynaRec flags, forward blocks and CALL/RET tuning in its usage guide: https://github.com/ptitSeb/box64/blob/main/docs/USAGE.md.

This is a configuration profile, not a measured FPS claim. Performance improvements must be verified on-device with the same game scene, resolution, graphics driver, Wine runtime and DX wrapper. Record average FPS, 1% lows or frame-time consistency, temperature and throttling. Do not compare different settings across different scenes and call the result an optimization.

## Adaptive NativeLike execution

The launcher enables Box64 DynaCache with a 512 MiB limit and assigns a separate cache directory for each container, Box64 version, and Wine runtime identity. This prevents cache files from being mixed when the same container changes runtime or when different containers use different runtime stacks. Cache paths are derived from the active container directory, not a shared application-wide cache. The goal is to reduce repeat-launch translation work; first launch still builds cache data and no FPS gain is claimed without device measurements. CI tests verify namespace separation and path-traversal resistance.

For containers using the NativeLike profile, the launcher passes the selected executable path into a conservative engine detector. If the executable directory contains Unity markers (UnityPlayer.dll, GameAssembly.dll, or MonoBleedingEdge), Box64 uses BOX64_DYNAREC_BIGBLOCK=0, a mode Box64 documents as suitable for high-thread-count/JIT workloads such as Unity. Unknown games retain the NativeLike Balanced value. The detector does not change CALL/RET, memory-model, or floating-point flags, and explicit container environment variables take precedence.

This is an engine-aware policy, not an automatic FPS benchmark. It is designed to avoid applying the most aggressive generic setting to Unity/JIT titles. Validate it with repeatable per-game frame-time tests before treating it as a performance win.

## Multi-runtime Wine

The existing official-source integration is retained:

- Built-in Winlator Wine remains the fallback.
- The optional Wine Runtime Manager supports manual compatible XZ/Zstandard archives and an online community catalogue.
- Packages are checked, probed through Box64 and installed through Winlator's Wine installation/prefix-generation flow.
- Each installed runtime gets a unique identifier and its own container-prefix pattern.
- Containers save their selected runtime; duplication preserves that selection.
- Existing containers are not silently switched to another Wine build.

The online catalogue is community-maintained, not an official Wine, Valve or Winlator service. A package must match this app's RootFS, ABI, archive layout and launch expectations. An arbitrary archive or ARM64EC-only payload is not assumed compatible.

## Bionic and FEXCore port status

The separate port work is tracked in [docs/BIONIC_FEXCORE_OFFICIAL_PORT.md](docs/BIONIC_FEXCORE_OFFICIAL_PORT.md) and [porting/bionic-fexcore-status.json](porting/bionic-fexcore-status.json).

This branch keeps the official Winlator source and audits the integration points before enabling a second filesystem or ARM64EC launcher. **Bionic ImageFS, ARM64EC Wine, FEXCore/WoWBox64 lifecycle, direct ARM64EC launch and device validation are not implemented yet.** The old CMod Bionic ImageFS payload location has not been verified as a current, integrity-checkable source. Do not interpret the existence of the reference-only CMod implementation as support in this APK.

CI runs `scripts/validate-bionic-port-readiness.py` to ensure that the official source pin remains intact and to report unfinished port gates.

## Explicit platform limits

This branch deliberately returns to official Winlator source and does **not** claim to be a Bionic or ARM64EC port.

- RootFS and launch model remain those of the pinned official Winlator version.
- Box64 is the x86_64 translation path.
- Bionic ImageFs, FEXCore ARM64EC integration, and direct ARM64EC Wine execution are not implemented by this branch.
- These require a separate port of the relevant Android/native runtime, filesystem installer, package layout and launch paths onto official source. They must not be faked by only changing a runtime label or copying a fork's UI.

## Build and verification

GitHub Actions:
1. Checks that the upstream submodule still points to official Winlator.
2. Checks out the pinned source and recursive submodules.
3. Applies the Box64 default patch, the multi-runtime integration and the NativeLike performance layer.
4. Validates the NativeLike Box64 profile and APK identity.
5. Builds the debug APK and uploads winlator-nativelike-official-performance-debug.

A successful CI build validates source integration and compilation. It does not prove better FPS, successful third-party runtime launches, Bionic compatibility or ARM64EC functionality. Those require real-device tests.

## Source layout

- upstream/winlator — pinned official Winlator source.
- patches/ — small official-source patches, including the default Box64 profile.
- scripts/integrate-multi-runtime.py — official-source multi-runtime Wine integration.
- scripts/integrate-nativelike-performance.py — NativeLike package identity and Box64 profile.
- scripts/prepare-upstream.sh — reproducible source preparation.
- scripts/validate-config.py — repository and configuration checks.
