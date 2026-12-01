# Next implementation steps

1. Clone upstream with recursive submodules in a local build environment; preserve upstream license notices.
2. Pin the upstream commit and app submodule commit in the project audit record.
3. Build an unmodified debug APK first to establish a reproducible baseline.
4. Add a non-destructive bundled-runtime staging path with checksum validation.
5. Add a runtime selector identity, but keep upstream runtime as fallback.
6. Build and test fresh-install, upgrade, container create/duplicate, and failed-runtime rollback flows.
7. Only then integrate Wine 11 runtime payload (source-built or legally redistributable), record exact source revision and checksums, and validate ARM64 host ABI plus x86/x86_64 guest support.
8. Benchmark on the target device under controlled conditions; compare frame-time distributions, cold-start, memory, thermal state, and crashes.

## Status

This is an implementation scaffold and code review artifact. The helper is not integrated into upstream classes, runtime binaries are not included, and APK build/device validation remain pending.
