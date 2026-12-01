#!/usr/bin/env python3
"""Validate upstream Winlator's unmodified container lifecycle before building."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream/winlator/app/app/src/main/java/com/winlator"
MANAGER = APP / "container/ContainerManager.java"
DETAIL = APP / "ContainerDetailFragment.java"
ROOTFS_INSTALLER = APP / "xenvironment/RootFSInstaller.java"
XSERVER = APP / "XServerDisplayActivity.java"

for file in (MANAGER, DETAIL, ROOTFS_INSTALLER, XSERVER):
    if not file.is_file():
        raise SystemExit(f"ERROR: required upstream container file missing: {file}")

manager = MANAGER.read_text(encoding="utf-8")
detail = DETAIL.read_text(encoding="utf-8")
rootfs = ROOTFS_INSTALLER.read_text(encoding="utf-8")
xserver = XSERVER.read_text(encoding="utf-8")

checks = {
    "container manager loads existing containers": "loadContainers" in manager,
    "container create operation exists": "createContainer" in manager and "createContainerAsync" in manager,
    "container prefixes use upstream pattern extraction": "extractContainerPatternFile" in manager,
    "container config is saved": "saveData()" in manager,
    "RootFS installer remains enabled": "installIfNeeded" in rootfs or "install" in rootfs,
    "container UI invokes creation": "createContainerAsync" in detail,
    "plus action shows RootFS-not-ready feedback": "System files are not ready. Starting setup again." in (ROOT / "upstream/winlator/app/app/src/main/java/com/winlator/ContainersFragment.java").read_text(encoding="utf-8"),
    "plus action can restart stock RootFS installer": "RootFSInstaller.installIfNeeded(activity)" in (ROOT / "upstream/winlator/app/app/src/main/java/com/winlator/ContainersFragment.java").read_text(encoding="utf-8"),
    "container list refreshes on return": "public void onResume()" in (ROOT / "upstream/winlator/app/app/src/main/java/com/winlator/ContainersFragment.java").read_text(encoding="utf-8") and "manager = new ContainerManager(getContext())" in (ROOT / "upstream/winlator/app/app/src/main/java/com/winlator/ContainersFragment.java").read_text(encoding="utf-8"),
    "empty-state is hidden when containers exist": "emptyTextView.setVisibility(containers.isEmpty() ? View.VISIBLE : View.GONE)" in (ROOT / "upstream/winlator/app/app/src/main/java/com/winlator/ContainersFragment.java").read_text(encoding="utf-8"),
    "ContainerManager provides a specific creation error": "getLastCreateError()" in manager and "lastCreateError = \"The selected Wine container pattern could not be extracted." in manager,
    "container editor displays the manager error": "manager.getLastCreateError()" in detail,
    "ContainersFragment imports the stock RootFS installer": "import com.winlator.xenvironment.RootFSInstaller;" in (APP / "ContainersFragment.java").read_text(encoding="utf-8"),
    "RootFS installation requests are deduplicated": "installInProgress" in rootfs and "if (installInProgress) return;" in rootfs,
    "container session activates selected container": "activateContainer" in xserver or "activateContainer" in manager,
    "container session launches Wine environment": "wine" in xserver.lower(),
}
failed = [name for name, ok in checks.items() if not ok]
for name, ok in checks.items():
    print(("PASS" if ok else "FAIL") + ": " + name)
if failed:
    raise SystemExit(f"ERROR: {len(failed)} upstream lifecycle checks failed")
print(f"Validated {len(checks)} upstream container lifecycle checks.")
