# Winlator NativeLike Performance — Bionic ARM64EC

Android-only Bionic Winlator build. This project uses a pinned **Winlator Mali Bionic** source revision as the actual app base; it does not build the official glibc/Box64 app and then display a Bionic label.

## Runtime model

- **Root filesystem:** Bionic ImageFs.
- **Windows runtime:** Proton ARM64EC, downloaded on demand from the Online Runtime Manager.
- **Current release feed:** GameNative Proton Wine releases, selecting only `proton-wine-*-arm64ec.wcp.xz`.
- **Integrity:** runtime release asset must publish a SHA-256 digest; the downloaded archive is checked before extraction.
- **Runtime installation:** the package is registered under a stable `proton-<version>-arm64ec` ID. The installer verifies that `bin/wine` and the runtime's own prefix pack are present.
- **Container creation:** the selected Proton layer's prefix pack is extracted into the new container; container creation fails with a visible reason if the runtime or prefix is incomplete.
- **Execution:** the Bionic ARM64EC launcher uses the selected Wine binary directly and sets the FEXCore HODLL path. It does not route ARM64EC Wine through Box64.
- **FEXCore:** the Bionic source's FEXCore manager and launcher are retained. Bundled FEXCore remains available; online FEXCore profiles can be installed from the Components manager.

## User flow

1. Complete the Bionic ImageFs first-run setup.
2. Open the container editor and tap **Download Wine/Proton**.
3. Choose **GameNative Latest Proton ARM64EC**. The app downloads the latest compatible WCP.XZ, verifies SHA-256, extracts it and checks the Wine executable and prefix pack.
4. Select the installed `proton-*-arm64ec` entry. The editor exposes the FEXCore selection for ARM64EC.
5. Save the container. The app creates its directory and extracts that Proton version's matching prefix pack.
6. Run the container. The Bionic launcher starts ARM64EC Wine directly with FEXCore.

## Build

The build uses the pinned Winlator Mali Bionic revision `0411a4b602ed00d71bef52e6a7ccb82a8e709b1a`. CI clones its recursive submodules, applies the runtime-manager/integrity patches, checks the container and ARM64EC launch contracts, and builds the `standardDebug` APK.

Passing CI proves the source patches and APK compile. A real device launch test is still required to certify runtime behavior on the target phone.
