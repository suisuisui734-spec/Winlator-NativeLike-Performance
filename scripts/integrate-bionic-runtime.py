#!/usr/bin/env python3
"""Integrate the manual Bionic ImageFS + ARM64EC Proton + FEXCore path.

The default pinned app remains glibc/Box64. This script creates a separate
Bionic image root and a separate launcher path; it never wraps ARM64EC Wine in
Box64 and never changes existing containers' ABI.
"""
from pathlib import Path
import shutil
import re

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
JAVA = APP / "app/src/main/java/com/winlator"
RES = APP / "app/src/main/res"
SOURCES = [
    (ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeInstaller.java",
     JAVA / "core/BionicRuntimeInstaller.java"),
    (ROOT / "bionic-runtime/src/com/winlator/core/BionicFexCoreManager.java",
     JAVA / "core/BionicFexCoreManager.java"),
    (ROOT / "bionic-runtime/src/com/winlator/xenvironment/components/BionicProgramLauncherComponent.java",
     JAVA / "xenvironment/components/BionicProgramLauncherComponent.java"),
]

def fail(message):
    raise SystemExit("ERROR: " + message)

def replace_once(source, old, new, label):
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def replace_method(source, signature, replacement, label):
    start = source.find(signature)
    if start < 0:
        fail(f"{label}: method signature not found: {signature}")
    brace = source.find("{", start)
    if brace < 0:
        fail(f"{label}: method body brace not found")
    depth = 0
    in_string = False
    escaped = False
    in_char = False
    for i in range(brace, len(source)):
        ch = source[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if in_char:
            if escaped:
                escaped = False
            elif ch == "\\\\":
                escaped = True
            elif ch == "'":
                in_char = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "'":
            in_char = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[:start] + replacement + source[i + 1:]
    fail(f"{label}: unmatched method braces")

for source, destination in SOURCES:
    if not source.is_file():
        fail(f"missing project integration source: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)

# 1) Keep the existing glibc RootFS intact and introduce a separate Bionic tree.
rootfs_file = JAVA / "xenvironment/RootFS.java"
rootfs = rootfs_file.read_text(encoding="utf-8")
rootfs = replace_once(
    rootfs,
    "    private final File rootDir;\\n    private String winePath = \\"/opt/wine\\";\\n",
    "    private static volatile boolean activeBionic = false;\\n    private final File rootDir;\\n    private final boolean bionic;\\n    private String winePath = \\"/opt/wine\\";\\n",
    "RootFS variant fields",
)
rootfs = replace_once(
    rootfs,
    "    private RootFS(File rootDir) {\\n        this.rootDir = rootDir;\\n    }\\n\\n    public static RootFS find(Context context) {\\n        File legacyDir = new File(context.getFilesDir(), \\"imagefs\\");\\n        File rootDir = new File(context.getFilesDir(), \\"rootfs\\");\\n        if (legacyDir.isDirectory()) legacyDir.renameTo(rootDir);\\n        return new RootFS(rootDir);\\n    }",
    "    private RootFS(File rootDir, boolean bionic) {\\n        this.rootDir = rootDir;\\n        this.bionic = bionic;\\n    }\\n\\n    public static void setActiveVariant(boolean bionic) { activeBionic = bionic; }\\n\\n    public static RootFS find(Context context) { return find(context, activeBionic); }\\n\\n    public static RootFS find(Context context, boolean bionic) {\\n        if (bionic) return new RootFS(new File(context.getFilesDir(), \\"bionic-imagefs\\"), true);\\n        File legacyDir = new File(context.getFilesDir(), \\"imagefs\\");\\n        File rootDir = new File(context.getFilesDir(), \\"rootfs\\");\\n        if (legacyDir.isDirectory()) legacyDir.renameTo(rootDir);\\n        return new RootFS(rootDir, false);\\n    }\\n\\n    public boolean isBionic() { return bionic; }",
    "RootFS separate Bionic root selection",
)
rootfs_file.write_text(rootfs, encoding="utf-8")

# 2) Persist execution ABI and FEXCore options per container. Old configs default to glibc.
container_file = JAVA / "container/Container.java"
container = container_file.read_text(encoding="utf-8")
container = replace_once(
    container,
    '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\\n',
    '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\\n    private String containerVariant = "glibc";\\n    private String fexcoreVersion = "2611";\\n    private String fexcorePreset = "INTERMEDIATE";\\n',
    "Container variant fields",
)
container = replace_once(
    container,
    "    public void setWineVersion(String wineVersion) {\\n        this.wineVersion = wineVersion;\\n    }\\n",
    "    public void setWineVersion(String wineVersion) {\\n        this.wineVersion = wineVersion;\\n    }\\n\\n    public String getContainerVariant() { return containerVariant; }\\n    public boolean isBionic() { return \\"bionic\\".equalsIgnoreCase(containerVariant); }\\n    public void setContainerVariant(String value) { containerVariant = \\"bionic\\".equalsIgnoreCase(value) ? \\"bionic\\" : \\"glibc\\"; }\\n    public String getFexCoreVersion() { return fexcoreVersion; }\\n    public void setFexCoreVersion(String value) { if (value != null && value.matches(\\"[0-9]{4}\\")) fexcoreVersion = value; }\\n    public String getFexCorePreset() { return fexcorePreset; }\\n    public void setFexCorePreset(String value) { if (value != null) fexcorePreset = value; }\\n",
    "Container variant accessors",
)
container = replace_once(
    container,
    '            data.put("extraData", extraData);\\n\\n            if (!WineInfo.isMainWineVersion(wineVersion)) data.put("wineVersion", wineVersion);',
    '            data.put("extraData", extraData);\\n            data.put("containerVariant", containerVariant);\\n            data.put("fexcoreVersion", fexcoreVersion);\\n            data.put("fexcorePreset", fexcorePreset);\\n\\n            if (!WineInfo.isMainWineVersion(wineVersion)) data.put("wineVersion", wineVersion);',
    "Container variant persistence",
)
container = replace_once(
    container,
    '                case "wineVersion" :\\n                    setWineVersion(data.getString(key));\\n                    break;',
    '                case "wineVersion" :\\n                    setWineVersion(data.getString(key));\\n                    break;\\n                case "containerVariant" :\\n                    setContainerVariant(data.getString(key));\\n                    break;\\n                case "fexcoreVersion" :\\n                    setFexCoreVersion(data.getString(key));\\n                    break;\\n                case "fexcorePreset" :\\n                    setFexCorePreset(data.getString(key));\\n                    break;',
    "Container variant load",
)
container_file.write_text(container, encoding="utf-8")

# 3) Manage container folders under their own ImageFS roots.
manager_file = JAVA / "container/ContainerManager.java"
manager = manager_file.read_text(encoding="utf-8")
manager = replace_once(manager, "    private final File homeDir;\\n", "    private final File glibcHomeDir;\\n    private final File bionicHomeDir;\\n", "ContainerManager home roots")
manager = replace_method(manager, "    public ContainerManager(Context context)", """    public ContainerManager(Context context) {
        this.context = context;
        glibcHomeDir = new File(RootFS.find(context, false).getRootDir(), "home");
        bionicHomeDir = new File(RootFS.find(context, true).getRootDir(), "home");
        loadContainers();
    }""", "ContainerManager constructor")
manager = replace_method(manager, "    private void loadContainers()", """    private void loadContainers() {
        containers.clear();
        maxContainerId = 0;
        scanContainerRoot(glibcHomeDir, false);
        scanContainerRoot(bionicHomeDir, true);
    }

    private void scanContainerRoot(File home, boolean bionic) {
        File[] files = home.listFiles();
        if (files == null) return;
        for (File file : files) {
            if (!file.isDirectory() || !file.getName().startsWith(RootFS.USER + "-")) continue;
            try {
                int id = Integer.parseInt(file.getName().substring((RootFS.USER + "-").length()));
                Container container = new Container(id);
                container.setRootDir(file);
                JSONObject data = new JSONObject(FileUtils.readString(container.getConfigFile()));
                container.loadData(data);
                // The filesystem containing the config is authoritative for old configs.
                container.setContainerVariant(bionic ? "bionic" : "glibc");
                containers.add(container);
                maxContainerId = Math.max(maxContainerId, id);
            } catch (Exception e) {
                android.util.Log.e("ContainerManager", "Unable to load container " + file, e);
            }
        }
    }

    private File homeDirFor(Container container) {
        return container != null && container.isBionic() ? bionicHomeDir : glibcHomeDir;
    }""", "ContainerManager load containers")
manager = replace_method(manager, "    public void activateContainer(Container container)", """    public void activateContainer(Container container) {
        File homeDir = homeDirFor(container);
        container.setRootDir(new File(homeDir, RootFS.USER + "-" + container.id));
        RootFS.setActiveVariant(container.isBionic());
        File file = new File(homeDir, RootFS.USER);
        file.delete();
        FileUtils.symlink(RootFS.USER + "-" + container.id, file.getPath());
    }""", "ContainerManager activate")
manager = replace_method(manager, "    private Container createContainer(JSONObject data)", """    private Container createContainer(JSONObject data) {
        try {
            boolean bionic = "bionic".equalsIgnoreCase(data.optString("containerVariant", "glibc"));
            File home = bionic ? bionicHomeDir : glibcHomeDir;
            int id = maxContainerId + 1;
            data.put("id", id);
            data.put("containerVariant", bionic ? "bionic" : "glibc");
            File containerDir = new File(home, RootFS.USER + "-" + id);
            if (!containerDir.mkdirs()) return null;

            Container container = new Container(id);
            container.setRootDir(containerDir);
            container.loadData(data);
            container.setContainerVariant(bionic ? "bionic" : "glibc");

            boolean patternReady;
            if (bionic) {
                String runtimeId = container.getWineVersion();
                File runtimeWine = BionicRuntimeInstaller.getRuntimeWine(context, runtimeId);
                patternReady = BionicRuntimeInstaller.isImageFsReady(context)
                        && runtimeWine != null && runtimeWine.isFile()
                        && BionicRuntimeInstaller.extractPrefixPack(context, runtimeId, containerDir)
                        && BionicRuntimeInstaller.stageFexCore(context, container.getFexCoreVersion(), containerDir);
                // Mali-safe initial profile: Android's OpenGL ES path, no Adreno Turnip/Vortek layer,
                // and Wine's built-in OpenGL path until Vulkan features are probed on-device.
                container.setGraphicsDriver(GraphicsDrivers.GLADIO + "," + GraphicsDrivers.GLADIO);
                container.setDXWrapper(DXWrappers.WINED3D);
            } else {
                boolean isMainWineVersion = !data.has("wineVersion") || WineInfo.isMainWineVersion(data.getString("wineVersion"));
                if (!isMainWineVersion) container.setWineVersion(data.getString("wineVersion"));
                patternReady = extractContainerPatternFile(container.getWineVersion(), containerDir);
            }

            if (!patternReady) {
                FileUtils.delete(containerDir);
                return null;
            }
            container.saveData();
            maxContainerId++;
            containers.add(container);
            return container;
        } catch (Exception e) {
            android.util.Log.e("ContainerManager", "Container creation failed", e);
        }
        return null;
    }""", "ContainerManager create")
manager = replace_method(manager, "    private void duplicateContainer(Container srcContainer)", """    private void duplicateContainer(Container srcContainer) {
        int id = maxContainerId + 1;
        File dstDir = new File(homeDirFor(srcContainer), RootFS.USER + "-" + id);
        if (!dstDir.mkdirs()) return;
        if (!FileUtils.copy(srcContainer.getRootDir(), dstDir, (file) -> FileUtils.chmod(file, 0771))) {
            FileUtils.delete(dstDir);
            return;
        }

        Container dst = new Container(id);
        dst.setRootDir(dstDir);
        dst.setName(srcContainer.getName() + " (" + context.getString(R.string.copy) + ")");
        dst.setScreenSize(srcContainer.getScreenSize());
        dst.setEnvVars(srcContainer.getEnvVars());
        dst.setCPUList(srcContainer.getCPUList());
        dst.setCPUListWoW64(srcContainer.getCPUListWoW64());
        dst.setGraphicsDriver(srcContainer.getGraphicsDriver());
        dst.setGraphicsDriverConfig(srcContainer.getGraphicsDriverConfig());
        dst.setDXWrapper(srcContainer.getDXWrapper());
        dst.setDXWrapperConfig(srcContainer.getDXWrapperConfig());
        dst.setAudioDriver(srcContainer.getAudioDriver());
        dst.setAudioDriverConfig(srcContainer.getAudioDriverConfig());
        dst.setWinComponents(srcContainer.getWinComponents());
        dst.setDrives(srcContainer.getDrives());
        dst.setHUDMode(srcContainer.getHUDMode());
        dst.setStartupSelection(srcContainer.getStartupSelection());
        dst.setBox64Preset(srcContainer.getBox64Preset());
        dst.setDesktopTheme(srcContainer.getDesktopTheme());
        dst.setWineVersion(srcContainer.getWineVersion());
        dst.setContainerVariant(srcContainer.getContainerVariant());
        dst.setFexCoreVersion(srcContainer.getFexCoreVersion());
        dst.setFexCorePreset(srcContainer.getFexCorePreset());
        dst.saveData();
        maxContainerId++;
        containers.add(dst);
    }""", "ContainerManager duplicate")
manager = manager.replace("new File(RootFS.find(context).getRootDir(), \"/opt/wine/lib/wine/\"+srcName)",
                          "new File(RootFS.find(context, false).getRootDir(), \"/opt/wine/lib/wine/\"+srcName)")
manager_file.write_text(manager, encoding="utf-8")

# 4) Select root/launcher from the container's persisted variant.
xserver_file = JAVA / "XServerDisplayActivity.java"
xserver = xserver_file.read_text(encoding="utf-8")
xserver = replace_once(
    xserver,
    "            containerManager.activateContainer(container);\\n",
    "            containerManager.activateContainer(container);\\n            rootFS = RootFS.find(this, container.isBionic());\\n",
    "XServer active root selection",
)
xserver = replace_once(
    xserver,
    '            String wineVersion = container.getWineVersion();\\n            wineInfo = WineInfo.fromIdentifier(this, wineVersion);\\n\\n            if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);',
    '            String wineVersion = container.getWineVersion();\\n            if (container.isBionic()) {\\n                File runtimeWine = BionicRuntimeInstaller.getRuntimeWine(this, wineVersion);\\n                if (runtimeWine == null || !runtimeWine.isFile()) {\\n                    AppUtils.showToast(this, "The selected ARM64EC Proton runtime is missing.");\\n                    finish();\\n                    return;\\n                }\\n                wineInfo = null;\\n                rootFS.setWinePath(runtimeWine.getParentFile().getParentFile().getAbsolutePath());\\n            } else {\\n                wineInfo = WineInfo.fromIdentifier(this, wineVersion);\\n                if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);\\n            }',
    "XServer runtime resolver",
)
xserver = replace_once(
    xserver,
    "    private void setupWineSystemFiles() {\\n        String appVersion = String.valueOf(AppUtils.getVersionCode(this));\\n",
    "    private void setupWineSystemFiles() {\\n        if (container != null && container.isBionic()) {\\n            // ARM64EC Proton prefixes are generated from the selected runtime's own prefixPack.\\n            // Do not inject glibc x86_64 DXVK/registry files into this ABI.\\n            container.putExtra(\\"appVersion\\", String.valueOf(AppUtils.getVersionCode(this)));\\n            container.putExtra(\\"rfsVersion\\", String.valueOf(rootFS.getVersion()));\\n            container.saveData();\\n            return;\\n        }\\n        String appVersion = String.valueOf(AppUtils.getVersionCode(this));\\n",
    "XServer Bionic system-file guard",
)
# Replace guest launcher construction and wiring with an ABI-aware branch.
xserver = replace_once(
    xserver,
    "        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();",
    "        boolean useBionicLauncher = container != null && container.isBionic();\\n        GuestProgramLauncherComponent guestProgramLauncherComponent = useBionicLauncher ? null : new GuestProgramLauncherComponent();\\n        BionicProgramLauncherComponent bionicProgramLauncherComponent = useBionicLauncher ? new BionicProgramLauncherComponent(container) : null;",
    "XServer launcher dispatch declaration",
)
xserver = replace_once(
    xserver,
    "            guestProgramLauncherComponent.setGuestExecutable(guestExecutable);",
    "            if (bionicProgramLauncherComponent != null) bionicProgramLauncherComponent.setGuestExecutable(guestExecutable);\\n            else guestProgramLauncherComponent.setGuestExecutable(guestExecutable);",
    "XServer guest executable routing",
)
xserver = replace_once(
    xserver,
    "            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra(\\"box64Preset\\", container.getBox64Preset()) : container.getBox64Preset());",
    "            if (guestProgramLauncherComponent != null) guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra(\\"box64Preset\\", container.getBox64Preset()) : container.getBox64Preset());",
    "XServer Box64 preset guard",
)
xserver = replace_once(
    xserver,
    "        if (graphicsDriver[0].equals(GraphicsDrivers.VORTEK)) {",
    "        if ((container == null || !container.isBionic()) && graphicsDriver[0].equals(GraphicsDrivers.VORTEK)) {",
    "Disable Vortek for initial Bionic OpenGL path",
)
xserver = replace_once(
    xserver,
    "        if (graphicsDriver[1].equals(GraphicsDrivers.VIRGL)) {",
    "        if ((container == null || !container.isBionic()) && graphicsDriver[1].equals(GraphicsDrivers.VIRGL)) {",
    "Disable VirGL unless installed/validated for Bionic",
)
xserver = replace_once(
    xserver,
    "        guestProgramLauncherComponent.setEnvVars(envVars);\\n        guestProgramLauncherComponent.setTerminationCallback((status) -> exit());\\n        environment.addComponent(guestProgramLauncherComponent);",
    "        if (bionicProgramLauncherComponent != null) {\\n            bionicProgramLauncherComponent.setEnvVars(envVars);\\n            bionicProgramLauncherComponent.setTerminationCallback((status) -> exit());\\n            environment.addComponent(bionicProgramLauncherComponent);\\n        } else {\\n            guestProgramLauncherComponent.setEnvVars(envVars);\\n            guestProgramLauncherComponent.setTerminationCallback((status) -> exit());\\n            environment.addComponent(guestProgramLauncherComponent);\\n        }",
    "XServer final launcher attachment",
)
xserver = replace_once(
    xserver,
    "    private void exit() {\\n        winHandler.stop();",
    "    private void exit() {\\n        winHandler.stop();\\n        RootFS.setActiveVariant(false);",
    "Reset active root after session",
)
xserver_file.write_text(xserver, encoding="utf-8")

print("Integrated Bionic filesystem selection, per-container ABI storage, prefix creation, and native Proton/FEXCore launch dispatch.")
