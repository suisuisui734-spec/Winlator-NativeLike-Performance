#!/usr/bin/env python3
"""Static contract checks for the experimental Bionic/ARM64EC source integration."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
FILES = {
    "installer": ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeInstaller.java",
    "fex": ROOT / "bionic-runtime/src/com/winlator/core/BionicFexCoreManager.java",
    "launcher": ROOT / "bionic-runtime/src/com/winlator/xenvironment/components/BionicProgramLauncherComponent.java",
    "integration": ROOT / "scripts/integrate-bionic-runtime.py",
    "prepare": ROOT / "scripts/prepare-upstream.sh",
}
for name, path in FILES.items():
    if not path.is_file():
        print(f"ERROR: missing Bionic integration source {name}: {path}", file=sys.stderr)
        sys.exit(2)

text = {name: path.read_text(encoding="utf-8") for name, path in FILES.items()}
checks = {
    "installer validates native AArch64 ELF": "isAarch64Elf(runtimeWine)" in text["installer"],
    "installer rejects unsafe paths": "safeRelativePath" in text["installer"] and "unsafe path" in text["installer"],
    "installer rejects hard links": "Hard links are not accepted" in text["installer"],
    "Proton prefix pack is extracted": "extractPrefixPack" in text["installer"] and "prefixPack" in text["installer"],
    "both FEXCore DLLs are validated": "libwow64fex.dll" in text["installer"] and "libarm64ecfex.dll" in text["installer"],
    "FEX config is per-container": "writeContainerConfig" in text["fex"] and ".fex-emu" in text["fex"],
    "ARM64EC Wine is directly executed": "ProcessHelper.exec(command" in text["launcher"],
    "launcher invokes the selected native Wine path without Box64": "quote(wine.getAbsolutePath())" in text["launcher"] and "/usr/bin/box64" not in text["launcher"],
    "launcher rejects non-Bionic container": "container.isBionic()" in text["launcher"],
    "per-container variant is persisted": "containerVariant" in text["integration"],
    "Bionic container uses official container pattern support files": "extractContainerPatternFile(WineInfo.MAIN_WINE_INFO.identifier(), containerDir)" in text["integration"],
    "Bionic runtime is selected in the app": "SProtonRuntime" in text["integration"],
    "manual ImageFS/Proton/FEXCore import UI exists": all(x in text["integration"] for x in ("BTImportBionicImageFs", "BTImportArm64EcProton", "BTImportFexCore2611")),
    "Bionic path forces WineD3D fallback": "DXWrappers.WINED3D" in text["integration"],
    "Bionic path does not select Turnip": "GraphicsDrivers.TURNIP" not in text["integration"],
    "Bionic path skips Box64 launcher": "BionicProgramLauncherComponent" in text["integration"],
}
failed = [label for label, ok in checks.items() if not ok]
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + ": " + label)
if failed:
    print(f"ERROR: {len(failed)} Bionic integration checks failed", file=sys.stderr)
    sys.exit(1)
print(f"Validated {len(checks)} Bionic source integration contracts.")
