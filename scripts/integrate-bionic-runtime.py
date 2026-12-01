#!/usr/bin/env python3
"""Integrate the Bionic ARM64EC/FEXCore path into the pinned official Winlator app."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
JAVA = APP / "app/src/main/java/com/winlator"
RES = APP / "app/src/main/res"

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
        fail(f"{label}: method body not found")
    depth = 0
    in_string = False
    in_char = False
    escaped = False
    in_line_comment = False
    in_block_comment = False
    i = brace
    while i < len(source):
        ch = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_string or in_char:
            if escaped:
                escaped = False
            elif ch == chr(92):
                escaped = True
            elif in_string and ch == '"':
                in_string = False
            elif in_char and ch == "'":
                in_char = False
        elif ch == "/" and nxt == "/":
            in_line_comment = True
            i += 1
        elif ch == "/" and nxt == "*":
            in_block_comment = True
            i += 1
        elif ch == '"':
            in_string = True
        elif ch == "'":
            in_char = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[:start] + replacement + source[i + 1:]
        i += 1
    fail(f"{label}: unable to find method end")

# Copy the independently testable runtime pipeline and native launch components.
for source, destination in (
    (ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeInstaller.java",
     JAVA / "core/BionicRuntimeInstaller.java"),
    (ROOT / "bionic-runtime/src/com/winlator/core/BionicFexCoreManager.java",
     JAVA / "core/BionicFexCoreManager.java"),
    (ROOT / "bionic-runtime/src/com/winlator/xenvironment/components/BionicProgramLauncherComponent.java",
     JAVA / "xenvironment/components/BionicProgramLauncherComponent.java"),
):
    if not source.is_file():
        fail(f"missing integration input: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)

# RootFS: the Bionic userland is a second private tree, never replacing glibc RootFS.
path = JAVA / "xenvironment/RootFS.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, """    private final File rootDir;
    private String winePath = "/opt/wine";

    private RootFS(File rootDir) {
        this.rootDir = rootDir;
    }

    public static RootFS find(Context context) {
        File legacyDir = new File(context.getFilesDir(), "imagefs");
        File rootDir = new File(context.getFilesDir(), "rootfs");
        if (legacyDir.isDirectory()) legacyDir.renameTo(rootDir);
        return new RootFS(rootDir);
    }""", """    private static volatile boolean activeBionic = false;
    private final File rootDir;
    private final boolean bionic;
    private String winePath = "/opt/wine";

    private RootFS(File rootDir, boolean bionic) {
        this.rootDir = rootDir;
        this.bionic = bionic;
    }

    public static void setActiveVariant(boolean bionic) { activeBionic = bionic; }

    public static RootFS find(Context context) { return find(context, activeBionic); }

    public static RootFS find(Context context, boolean bionic) {
        if (bionic) return new RootFS(new File(context.getFilesDir(), "bionic-imagefs"), true);
        File legacyDir = new File(context.getFilesDir(), "imagefs");
        File rootDir = new File(context.getFilesDir(), "rootfs");
        if (legacyDir.isDirectory()) legacyDir.renameTo(rootDir);
        return new RootFS(rootDir, false);
    }

    public boolean isBionic() { return bionic; }""", "RootFS Bionic variant")
path.write_text(s, encoding="utf-8")

# Container: persist variant + translator-specific FEXCore settings. Old configs stay glibc.
path = JAVA / "container/Container.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s,
    '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\n',
    '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\n'
    '    private String containerVariant = "glibc";\n'
    '    private String fexcoreVersion = "2611";\n'
    '    private String fexcorePreset = "INTERMEDIATE";\n',
    "Container variant fields")
s = replace_once(s, """    public void setWineVersion(String wineVersion) {
        this.wineVersion = wineVersion;
    }
""", """    public void setWineVersion(String wineVersion) {
        this.wineVersion = wineVersion;
    }

    public String getContainerVariant() { return containerVariant; }
    public boolean isBionic() { return "bionic".equalsIgnoreCase(containerVariant); }
    public void setContainerVariant(String value) {
        containerVariant = "bionic".equalsIgnoreCase(value) ? "bionic" : "glibc";
    }
    public String getFexCoreVersion() { return fexcoreVersion; }
    public void setFexCoreVersion(String value) {
        if (value != null && value.matches("[0-9]{4}")) fexcoreVersion = value;
    }
    public String getFexCorePreset() { return fexcorePreset; }
    public void setFexCorePreset(String value) {
        if (value != null && value.matches("STABILITY|COMPATIBILITY|INTERMEDIATE|PERFORMANCE|EXTREME"))
            fexcorePreset = value;
    }
""", "Container variant getters/setters")
s = replace_once(s,
    '            data.put("extraData", extraData);\n\n            if (!WineInfo.isMainWineVersion(wineVersion)) data.put("wineVersion", wineVersion);',
    '            data.put("extraData", extraData);\n'
    '            data.put("containerVariant", containerVariant);\n'
    '            data.put("fexcoreVersion", fexcoreVersion);\n'
    '            data.put("fexcorePreset", fexcorePreset);\n\n'
    '            if (!WineInfo.isMainWineVersion(wineVersion)) data.put("wineVersion", wineVersion);',
    "Container variant save")
s = replace_once(s,
    '                case "wineVersion" :\n                    setWineVersion(data.getString(key));\n                    break;',
    '                case "wineVersion" :\n                    setWineVersion(data.getString(key));\n                    break;\n'
    '                case "containerVariant" :\n                    setContainerVariant(data.getString(key));\n                    break;\n'
    '                case "fexcoreVersion" :\n                    setFexCoreVersion(data.getString(key));\n                    break;\n'
    '                case "fexcorePreset" :\n                    setFexCorePreset(data.getString(key));\n                    break;',
    "Container variant load")
path.write_text(s, encoding="utf-8")

# ContainerManager: scan and activate two independent home roots; IDs remain globally unique.
path = JAVA / "container/ContainerManager.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, "import com.winlator.core.Callback;\n",
    "import com.winlator.core.Callback;\nimport com.winlator.core.BionicRuntimeInstaller;\n",
    "ContainerManager Bionic import")
s = replace_once(s, "    private final File homeDir;\n",
    "    private final File glibcHomeDir;\n    private final File bionicHomeDir;\n",
    "ContainerManager root fields")
s = replace_method(s, "    public ContainerManager(Context context)", """    public ContainerManager(Context context) {
        this.context = context;
        glibcHomeDir = new File(RootFS.find(context, false).getRootDir(), "home");
        bionicHomeDir = new File(RootFS.find(context, true).getRootDir(), "home");
        loadContainers();
    }""", "ContainerManager constructor")
s = replace_method(s, "    private void loadContainers()", """    private void loadContainers() {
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
                // The folder's image root is authoritative for configs created before this field existed.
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
    }""", "ContainerManager dual-root load")
s = replace_method(s, "    public void activateContainer(Container container)", """    public void activateContainer(Container container) {
        File home = homeDirFor(container);
        container.setRootDir(new File(home, RootFS.USER + "-" + container.id));
        RootFS.setActiveVariant(container.isBionic());
        File userLink = new File(home, RootFS.USER);
        userLink.delete();
        FileUtils.symlink(RootFS.USER + "-" + container.id, userLink.getPath());
    }""", "ContainerManager activate variant")
s = replace_method(s, "    private Container createContainer(JSONObject data)", """    private Container createContainer(JSONObject data) {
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
                // First Bionic profile is Mali-safe: system GLES/OpenGL + WineD3D.
                // Vulkan wrappers remain unavailable until the runtime's Vulkan features are probed.
                container.setGraphicsDriver(GraphicsDrivers.GLADIO + "," + GraphicsDrivers.GLADIO);
                container.setDXWrapper(DXWrappers.WINED3D);
            } else {
                boolean mainWine = !data.has("wineVersion") || WineInfo.isMainWineVersion(data.getString("wineVersion"));
                if (!mainWine) container.setWineVersion(data.getString("wineVersion"));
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
    }""", "ContainerManager create dual runtime")
s = replace_method(s, "    private void duplicateContainer(Container srcContainer)", """    private void duplicateContainer(Container srcContainer) {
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
    }""", "ContainerManager duplicate dual runtime")
s = s.replace('new File(RootFS.find(context).getRootDir(), "/opt/wine/lib/wine/"+srcName)',
              'new File(RootFS.find(context, false).getRootDir(), "/opt/wine/lib/wine/"+srcName)')
path.write_text(s, encoding="utf-8")

# XServerDisplayActivity: select the proper root and never send ARM64EC Wine through Box64.
path = JAVA / "XServerDisplayActivity.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, "import com.winlator.core.AppUtils;\n",
    "import com.winlator.core.AppUtils;\nimport com.winlator.core.BionicRuntimeInstaller;\n",
    "XServer Bionic runtime import")
s = replace_once(s, "import com.winlator.xenvironment.components.GuestProgramLauncherComponent;\n",
    "import com.winlator.xenvironment.components.GuestProgramLauncherComponent;\nimport com.winlator.xenvironment.components.BionicProgramLauncherComponent;\n",
    "XServer Bionic launcher import")
s = replace_once(s, "            containerManager.activateContainer(container);\n",
    "            containerManager.activateContainer(container);\n            rootFS = RootFS.find(this, container.isBionic());\n",
    "XServer choose container image root")
s = replace_once(s, """            String wineVersion = container.getWineVersion();
            wineInfo = WineInfo.fromIdentifier(this, wineVersion);

            if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);""",
    """            String wineVersion = container.getWineVersion();
            if (container.isBionic()) {
                File runtimeWine = BionicRuntimeInstaller.getRuntimeWine(this, wineVersion);
                if (runtimeWine == null || !runtimeWine.isFile()) {
                    AppUtils.showToast(this, "The selected ARM64EC Proton runtime is missing.");
                    finish();
                    return;
                }
                wineInfo = null;
                rootFS.setWinePath(runtimeWine.getParentFile().getParentFile().getAbsolutePath());
            } else {
                wineInfo = WineInfo.fromIdentifier(this, wineVersion);
                if (wineInfo != WineInfo.MAIN_WINE_INFO) rootFS.setWinePath(wineInfo.path);
            }""",
    "XServer resolve Bionic runtime")
s = replace_once(s, """    private void setupWineSystemFiles() {
        String appVersion = String.valueOf(AppUtils.getVersionCode(this));""",
    """    private void setupWineSystemFiles() {
        if (container != null && container.isBionic()) {
            // This prefix came from the selected Proton WCP; don't inject glibc DXVK files.
            container.putExtra("appVersion", String.valueOf(AppUtils.getVersionCode(this)));
            container.putExtra("rfsVersion", String.valueOf(rootFS.getVersion()));
            container.saveData();
            return;
        }
        String appVersion = String.valueOf(AppUtils.getVersionCode(this));""",
    "XServer prevent glibc prefix patches")
s = replace_once(s, "        GuestProgramLauncherComponent guestProgramLauncherComponent = new GuestProgramLauncherComponent();",
    """        boolean useBionicLauncher = container != null && container.isBionic();
        GuestProgramLauncherComponent guestProgramLauncherComponent = useBionicLauncher ? null : new GuestProgramLauncherComponent();
        BionicProgramLauncherComponent bionicProgramLauncherComponent = useBionicLauncher ? new BionicProgramLauncherComponent(container) : null;""",
    "XServer dual launcher declaration")
s = replace_once(s, "            guestProgramLauncherComponent.setGuestExecutable(guestExecutable);",
    """            if (bionicProgramLauncherComponent != null) bionicProgramLauncherComponent.setGuestExecutable(guestExecutable);
            else guestProgramLauncherComponent.setGuestExecutable(guestExecutable);""",
    "XServer route guest command")
s = replace_once(s,
    '            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra("box64Preset", container.getBox64Preset()) : container.getBox64Preset());',
    '            if (guestProgramLauncherComponent != null) guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra("box64Preset", container.getBox64Preset()) : container.getBox64Preset());',
    "XServer don't read Box64 preset for ARM64EC")
s = replace_once(s, "        if (graphicsDriver[0].equals(GraphicsDrivers.VORTEK)) {",
    "        if ((container == null || !container.isBionic()) && graphicsDriver[0].equals(GraphicsDrivers.VORTEK)) {",
    "Bionic disables unvalidated Vortek path")
s = replace_once(s, "        if (graphicsDriver[1].equals(GraphicsDrivers.VIRGL)) {",
    "        if ((container == null || !container.isBionic()) && graphicsDriver[1].equals(GraphicsDrivers.VIRGL)) {",
    "Bionic disables unvalidated VirGL path")
s = replace_once(s, """        guestProgramLauncherComponent.setEnvVars(envVars);
        guestProgramLauncherComponent.setTerminationCallback((status) -> exit());
        environment.addComponent(guestProgramLauncherComponent);""",
    """        if (bionicProgramLauncherComponent != null) {
            bionicProgramLauncherComponent.setEnvVars(envVars);
            bionicProgramLauncherComponent.setTerminationCallback((status) -> exit());
            environment.addComponent(bionicProgramLauncherComponent);
        } else {
            guestProgramLauncherComponent.setEnvVars(envVars);
            guestProgramLauncherComponent.setTerminationCallback((status) -> exit());
            environment.addComponent(guestProgramLauncherComponent);
        }""",
    "XServer attach correct launcher")
s = replace_once(s, "    private void exit() {\n        winHandler.stop();",
    "    private void exit() {\n        winHandler.stop();\n        RootFS.setActiveVariant(false);",
    "XServer reset active RootFS")
path.write_text(s, encoding="utf-8")

print("Integrated separate Bionic roots, per-container ABI persistence, Proton prefix creation and the native FEXCore launcher.")
