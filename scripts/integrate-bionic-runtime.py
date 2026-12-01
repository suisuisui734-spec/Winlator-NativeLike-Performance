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
    (ROOT / "bionic-runtime/src/com/winlator/core/BionicRuntimeSetupManager.java",
     JAVA / "core/BionicRuntimeSetupManager.java"),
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
s = replace_once(s, "    private int maxContainerId = 0;\n",
    "    private int maxContainerId = 0;\n    private volatile String lastCreateError = \"\";\n",
    "ContainerManager last creation error")
s = replace_once(s, """    public ArrayList<Container> getContainers() {
        return containers;
    }""", """    public ArrayList<Container> getContainers() {
        return containers;
    }

    public String getLastCreateError() { return lastCreateError; }
    public void reloadContainers() { loadContainers(); }""",
    "ContainerManager diagnostic and reload API")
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
        File containerDir = null;
        lastCreateError = "";
        try {
            boolean bionic = "bionic".equalsIgnoreCase(data.optString("containerVariant", "glibc"));
            File home = bionic ? bionicHomeDir : glibcHomeDir;
            if (!home.isDirectory() && !home.mkdirs())
                return failContainerCreation(null, "Cannot create container home directory: " + home);

            int id = maxContainerId + 1;
            String folderName;
            do {
                folderName = RootFS.USER + "-" + id;
                id++;
            } while (new File(glibcHomeDir, folderName).exists()
                    || new File(bionicHomeDir, folderName).exists());
            id--;

            data.put("id", id);
            data.put("containerVariant", bionic ? "bionic" : "glibc");
            containerDir = new File(home, RootFS.USER + "-" + id);
            if (!containerDir.mkdirs())
                return failContainerCreation(containerDir, "Cannot create container directory: " + containerDir);

            Container container = new Container(id);
            container.setRootDir(containerDir);
            container.loadData(data);
            container.setContainerVariant(bionic ? "bionic" : "glibc");

            if (bionic) {
                String runtimeId = container.getWineVersion();
                if (!BionicRuntimeInstaller.isImageFsReady(context))
                    return failContainerCreation(containerDir, "Bionic ImageFS is not ready.");
                File runtimeWine = BionicRuntimeInstaller.getRuntimeWine(context, runtimeId);
                if (runtimeWine == null || !runtimeWine.isFile())
                    return failContainerCreation(containerDir, "The selected Proton ARM64EC runtime is missing or invalid: " + runtimeId);
                if (!extractContainerPatternFile(WineInfo.MAIN_WINE_INFO.identifier(), containerDir))
                    return failContainerCreation(containerDir, "Could not extract Winlator's container pattern.");
                if (!BionicRuntimeInstaller.extractPrefixPack(context, runtimeId, containerDir))
                    return failContainerCreation(containerDir, "Could not extract the Proton prefix pack.");
                if (!BionicRuntimeInstaller.stageFexCore(context, container.getFexCoreVersion(), containerDir))
                    return failContainerCreation(containerDir, "Could not install FEXCore " + container.getFexCoreVersion() + " into the container.");

                container.setGraphicsDriver(GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
                container.setDXWrapper(DXWrappers.WINED3D);
            } else {
                boolean mainWine = !data.has("wineVersion")
                        || WineInfo.isMainWineVersion(data.getString("wineVersion"));
                if (!mainWine) container.setWineVersion(data.getString("wineVersion"));
                if (!extractContainerPatternFile(container.getWineVersion(), containerDir))
                    return failContainerCreation(containerDir, "Could not extract the selected Wine container pattern.");
            }

            container.saveData();
            if (!container.getConfigFile().isFile())
                return failContainerCreation(containerDir, "Container configuration could not be saved.");
            maxContainerId = id;
            containers.add(container);
            return container;
        } catch (Exception e) {
            android.util.Log.e("ContainerManager", "Container creation failed", e);
            return failContainerCreation(containerDir,
                    e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
        }
    }

    private Container failContainerCreation(File containerDir, String reason) {
        lastCreateError = reason == null || reason.trim().isEmpty()
                ? "Unknown container creation error." : reason;
        android.util.Log.e("ContainerManager", "Container creation failed: " + lastCreateError);
        if (containerDir != null && containerDir.exists()) FileUtils.delete(containerDir);
        return null;
    }""", "ContainerManager create dual runtime with diagnostics")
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
              'new File(new File(RootFS.find(context, false).getRootDir(), "opt/wine/lib/wine"), srcName)')
path.write_text(s, encoding="utf-8")

# Keep the Containers list independent from whichever runtime was last active.
path = JAVA / "ContainersFragment.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, "import android.widget.TextView;\n",
    "import android.widget.TextView;\nimport android.widget.Toast;\n",
    "ContainersFragment runtime warning Toast")
s = replace_once(s, "import com.winlator.xenvironment.RootFS;\n",
    "import com.winlator.xenvironment.RootFS;\nimport com.winlator.core.BionicRuntimeInstaller;\nimport com.winlator.core.BionicRuntimeSetupManager;\n",
    "ContainersFragment Bionic runtime imports")
s = replace_once(s, "        if (!RootFS.find(getContext()).isValid()) return false;\n",
    """        Context runtimeContext = getContext();
        if (runtimeContext == null) return false;
        boolean glibcReady = RootFS.find(runtimeContext, false).isValid();
        boolean bionicReady = BionicRuntimeInstaller.isImageFsReady(runtimeContext)
                || BionicRuntimeSetupManager.hasBundledPayloads(runtimeContext);
        if (!glibcReady && !bionicReady) {
            Toast.makeText(runtimeContext,
                    "No container runtime is installed or embedded in this APK.",
                    Toast.LENGTH_LONG).show();
            return true;
        }""",
    "ContainersFragment accepts the embedded Bionic runtime")
s = replace_once(s, "    private void loadContainersList() {\n        ArrayList<Container> containers = manager.getContainers();\n        recyclerView.setAdapter(new ContainersAdapter(containers));\n        if (containers.isEmpty()) emptyTextView.setVisibility(View.VISIBLE);\n    }",
    """    @Override
    public void onResume() {
        super.onResume();
        if (manager != null && recyclerView != null && emptyTextView != null) {
            manager.reloadContainers();
            loadContainersList();
        }
    }

    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();
        recyclerView.setAdapter(new ContainersAdapter(containers));
        emptyTextView.setVisibility(containers.isEmpty() ? View.VISIBLE : View.GONE);
    }""",
    "ContainersFragment refreshes saved containers on resume")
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
s = replace_once(s, """            boolean wineprefixNeedsUpdate = container.getExtra("wineprefixNeedsUpdate").equals("t");
            if (wineprefixNeedsUpdate) {""",
    """            boolean wineprefixNeedsUpdate = !container.isBionic()
                    && container.getExtra("wineprefixNeedsUpdate").equals("t");
            if (wineprefixNeedsUpdate) {""",
    "Bionic skips the glibc prefix-update routine")
s = replace_once(s, """            if (!isGenerateWineprefix()) {
                setupWineSystemFiles();
                extractGraphicsDriverFiles();
                changeWineAudioDriver();
            }""",
    """            if (!isGenerateWineprefix()) {
                setupWineSystemFiles();
                if (container == null || !container.isBionic()) extractGraphicsDriverFiles();
                else envVars.put("vblank_mode", "0");
                changeWineAudioDriver();
            }""",
    "Bionic uses system GLES without extracting glibc graphics payloads")
s = replace_once(s, "    protected void onDestroy() {\n        winHandler.stop();",
    "    protected void onDestroy() {\n        RootFS.setActiveVariant(false);\n        winHandler.stop();",
    "Reset Bionic active root on activity destroy")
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


# 5) Add explicit manual import actions; large ImageFS/runtime payloads stay outside the APK.
settings_file = JAVA / "SettingsFragment.java"
settings = settings_file.read_text(encoding="utf-8")
settings = replace_once(settings, "import com.winlator.core.AppUtils;\n",
    "import com.winlator.core.AppUtils;\nimport com.winlator.core.BionicRuntimeInstaller;\nimport com.winlator.core.BionicRuntimeSetupManager;\n",
    "Settings Bionic installer import")
settings = replace_once(settings, "import android.widget.TextView;\n",
    "import android.widget.TextView;\nimport android.widget.Toast;\n",
    "Settings Toast import")
settings = replace_once(settings, "    private Callback<Uri> selectWineFileCallback;\n",
    """    private Callback<Uri> selectWineFileCallback;
    private enum BionicImportKind { IMAGEFS, PROTON, FEXCORE }
    private BionicImportKind pendingBionicImport;
""", "Settings pending Bionic import")
settings = replace_method(settings, "    public void onActivityResult(int requestCode, int resultCode, @Nullable Intent data)", """    public void onActivityResult(int requestCode, int resultCode, @Nullable Intent data) {
        if (requestCode != MainActivity.OPEN_FILE_REQUEST_CODE) return;
        if (pendingBionicImport != null) {
            BionicImportKind kind = pendingBionicImport;
            pendingBionicImport = null;
            if (resultCode != Activity.RESULT_OK || data == null || data.getData() == null) return;
            Context context = getContext();
            preloaderDialog.show(R.string.preparing_installation);
            BionicRuntimeInstaller.ResultCallback callback = (success, detail) -> {
                preloaderDialog.closeOnUiThread();
                if (getActivity() == null) return;
                getActivity().runOnUiThread(() -> Toast.makeText(getActivity(),
                        (success ? "Imported: " : "Import failed: ") + detail,
                        Toast.LENGTH_LONG).show());
            };
            if (kind == BionicImportKind.IMAGEFS)
                BionicRuntimeInstaller.importImageFsAsync(context, data.getData(), callback);
            else if (kind == BionicImportKind.PROTON)
                BionicRuntimeInstaller.importProtonWcpAsync(context, data.getData(), callback);
            else
                BionicRuntimeInstaller.importFexCoreAsync(context, data.getData(), "2611", callback);
            return;
        }
        if (resultCode == Activity.RESULT_OK) {
            try {
                if (selectWineFileCallback != null && data != null) selectWineFileCallback.call(data.getData());
            } catch (Exception e) {
                AppUtils.showToast(getContext(), R.string.unable_to_import_profile);
            }
        }
        selectWineFileCallback = null;
    }""", "Settings Bionic import callback")
settings = replace_once(settings,
    "        preferences = PreferenceManager.getDefaultSharedPreferences(context);\n",
    """        preferences = PreferenceManager.getDefaultSharedPreferences(context);
        view.findViewById(R.id.BTImportBionicImageFs).setOnClickListener(v -> selectBionicRuntimeFile(BionicImportKind.IMAGEFS));
        view.findViewById(R.id.BTImportArm64EcProton).setOnClickListener(v -> selectBionicRuntimeFile(BionicImportKind.PROTON));
        view.findViewById(R.id.BTSetupBionicRuntime).setOnClickListener(v -> setupBionicRuntimeAutomatically());
        view.findViewById(R.id.BTImportFexCore2611).setOnClickListener(v -> selectBionicRuntimeFile(BionicImportKind.FEXCORE));
""", "Settings Bionic import click listeners")
settings = replace_once(settings,
    "    private void loadGamepadModelSpinner(Spinner sGamepadModel) {",
    """    private void setupBionicRuntimeAutomatically() {
        Context context = getContext();
        if (context == null) return;
        View fragmentView = getView();
        TextView status = fragmentView == null ? null : fragmentView.findViewById(R.id.TVBionicSetupStatus);
        preloaderDialog.show(R.string.preparing_installation);
        BionicRuntimeSetupManager.setupBundledComponentsAsync(context,
            (component, downloadedBytes, totalBytes) -> {
                if (status == null) return;
                String label = component;
                if (totalBytes > 0L) {
                    int percent = (int) Math.min(100L, (downloadedBytes * 100L) / totalBytes);
                    label += " — " + percent + "%";
                }
                status.setText(label);
            },
            (success, message) -> {
                preloaderDialog.closeOnUiThread();
                Activity activity = getActivity();
                if (activity == null) return;
                if (status != null) status.setText(success
                        ? "Ready: all required Bionic components are installed."
                        : "Setup failed: " + message);
                Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
            });
    }

    private void selectBionicRuntimeFile(BionicImportKind kind) {
        pendingBionicImport = kind;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        getActivity().startActivityFromFragment(this, intent, MainActivity.OPEN_FILE_REQUEST_CODE);
    }

    private void loadGamepadModelSpinner(Spinner sGamepadModel) {""",
    "Settings Bionic file picker")
settings_file.write_text(settings, encoding="utf-8")

settings_xml_file = RES / "layout/settings_fragment.xml"
settings_xml = settings_xml_file.read_text(encoding="utf-8")
settings_xml = replace_once(settings_xml,
    """                    <View style="@style/FieldSeparator" />

                    <LinearLayout
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="horizontal"
                        android:gravity="center_horizontal">

                        <Button
                            style="@style/ButtonNeutral"
                            android:id="@+id/BTReinstallSystemFiles"
    """,
    """                    <View style="@style/FieldSeparator" />

                    <TextView
                        android:layout_width="wrap_content"
                        android:layout_height="wrap_content"
                        android:text="Bionic / ARM64EC runtime imports" />

                    <TextView
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Install the Bionic ImageFS, Proton ARM64EC and FEXCore packages embedded in this APK. No runtime download is needed." />

                    <Button
                        style="@style/ButtonNeutral"
                        android:id="@+id/BTSetupBionicRuntime"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Install embedded Bionic runtime (offline)" />

                    <TextView
                        android:id="@+id/TVBionicSetupStatus"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Runtime setup has not been run." />

                    <TextView
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Advanced fallback: import packages manually if automatic download is unavailable." />

                    <Button
                        style="@style/ButtonNeutral"
                        android:id="@+id/BTImportBionicImageFs"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Import Bionic ImageFS (.txz / .tzst)" />

                    <Button
                        style="@style/ButtonNeutral"
                        android:id="@+id/BTImportArm64EcProton"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Import Proton ARM64EC (.wcp)" />

                    <Button
                        style="@style/ButtonNeutral"
                        android:id="@+id/BTImportFexCore2611"
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:text="Import FEXCore 2611 (.tzst)" />

                    <View style="@style/FieldSeparator" />

                    <LinearLayout
                        android:layout_width="match_parent"
                        android:layout_height="wrap_content"
                        android:orientation="horizontal"
                        android:gravity="center_horizontal">

                        <Button
                            style="@style/ButtonNeutral"
                            android:id="@+id/BTReinstallSystemFiles"
    """,
    "Settings Bionic manual import UI")
settings_xml_file.write_text(settings_xml, encoding="utf-8")

# 6) Add per-container ABI/runtime selection. ABI is locked for existing containers.
detail_file = JAVA / "ContainerDetailFragment.java"
detail = detail_file.read_text(encoding="utf-8")
detail = replace_once(detail, "import com.winlator.core.AppUtils;\n",
    "import com.winlator.core.AppUtils;\nimport com.winlator.core.BionicRuntimeInstaller;\nimport com.winlator.core.BionicRuntimeSetupManager;\nimport com.winlator.container.DXWrappers;\nimport com.winlator.xenvironment.RootFS;\n",
    "Container detail Bionic import")
detail = replace_once(detail, "import android.widget.TextView;\n",
    "import android.app.ProgressDialog;\nimport android.widget.TextView;\nimport android.widget.Toast;\n",
    "Container detail progress dialog")
detail = replace_once(detail,
    """        final Spinner sWineVersion = view.findViewById(R.id.SWineVersion);
        if (wineInfos.size() > 1) loadWineVersionSpinner(view, sWineVersion, wineInfos);
""",
    """        final Spinner sWineVersion = view.findViewById(R.id.SWineVersion);
        if (wineInfos.size() > 1) loadWineVersionSpinner(view, sWineVersion, wineInfos);

        final Spinner sContainerVariant = view.findViewById(R.id.SContainerVariant);
        ArrayList<String> variants = new ArrayList<>(Arrays.asList("glibc + Box64", "Bionic + Proton ARM64EC / FEXCore"));
        sContainerVariant.setAdapter(new ArrayAdapter<>(context, android.R.layout.simple_spinner_dropdown_item, variants));

        final ArrayList<String> installedProtonIds = BionicRuntimeInstaller.getInstalledProtonIds(context);
        final ArrayList<String> installedFexVersions = BionicRuntimeInstaller.getInstalledFexCoreVersions(context);
        final boolean[] bionicReady = { BionicRuntimeInstaller.isImageFsReady(context)
                && !installedProtonIds.isEmpty() && !installedFexVersions.isEmpty() };
        final boolean[] bionicSetupPending = { false };
        final boolean autoSelectBionic = !isEditMode()
                && !RootFS.find(context, false).isValid()
                && BionicRuntimeSetupManager.hasBundledPayloads(context)
                && !bionicReady[0];

        final Spinner sProtonRuntime = view.findViewById(R.id.SProtonRuntime);
        final ArrayAdapter<String> protonAdapter = new ArrayAdapter<>(context,
                android.R.layout.simple_spinner_dropdown_item, installedProtonIds);
        sProtonRuntime.setAdapter(protonAdapter);
        final Spinner sFexCoreVersion = view.findViewById(R.id.SFexCoreVersion);
        final ArrayAdapter<String> fexCoreAdapter = new ArrayAdapter<>(context,
                android.R.layout.simple_spinner_dropdown_item, installedFexVersions);
        sFexCoreVersion.setAdapter(fexCoreAdapter);
        final Spinner sFexCorePreset = view.findViewById(R.id.SFexCorePreset);
        ArrayList<String> fexPresets = new ArrayList<>(Arrays.asList("STABILITY", "COMPATIBILITY", "INTERMEDIATE", "PERFORMANCE", "EXTREME"));
        sFexCorePreset.setAdapter(new ArrayAdapter<>(context, android.R.layout.simple_spinner_dropdown_item, fexPresets));
        AppUtils.setSpinnerSelectionFromValue(sFexCorePreset, "INTERMEDIATE");

        if (isEditMode()) {
            sContainerVariant.setSelection(container.isBionic() ? 1 : 0);
            sContainerVariant.setEnabled(false);
            if (container.isBionic()) {
                AppUtils.setSpinnerSelectionFromValue(sProtonRuntime, container.getWineVersion());
                AppUtils.setSpinnerSelectionFromValue(sFexCoreVersion, container.getFexCoreVersion());
                AppUtils.setSpinnerSelectionFromValue(sFexCorePreset, container.getFexCorePreset());
                sProtonRuntime.setEnabled(false);
            }
        } else {
            sContainerVariant.setSelection(bionicReady[0] ? 1 : 0);
        }

        Runnable updateRuntimeVisibility = () -> {
            boolean bionic = sContainerVariant.getSelectedItemPosition() == 1;
            view.findViewById(R.id.LLBionicContainerOptions).setVisibility(bionic ? View.VISIBLE : View.GONE);
            view.findViewById(R.id.LLWineVersion).setVisibility(!bionic && wineInfos.size() > 1 ? View.VISIBLE : View.GONE);
        };
        sContainerVariant.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View item, int position, long id) {
                if (position == 1 && !bionicReady[0]) {
                    sContainerVariant.setSelection(0);
                    if (bionicSetupPending[0]) return;
                    bionicSetupPending[0] = true;
                    ProgressDialog setupDialog = new ProgressDialog(context);
                    setupDialog.setTitle("Preparing embedded Bionic runtime");
                    setupDialog.setMessage("Copying runtime archives from the APK...");
                    setupDialog.setProgressStyle(ProgressDialog.STYLE_HORIZONTAL);
                    setupDialog.setIndeterminate(true);
                    setupDialog.setCancelable(false);
                    setupDialog.show();
                    BionicRuntimeSetupManager.setupBundledComponentsAsync(context,
                        (component, completedBytes, totalBytes) -> {
                            if (!setupDialog.isShowing()) return;
                            setupDialog.setMessage(component);
                            if (totalBytes > 0L) {
                                setupDialog.setIndeterminate(false);
                                setupDialog.setMax(100);
                                setupDialog.setProgress((int) Math.min(100L,
                                        (completedBytes * 100L) / totalBytes));
                            }
                        },
                        (success, message) -> {
                            if (setupDialog.isShowing()) setupDialog.dismiss();
                            bionicSetupPending[0] = false;
                            if (!success) {
                                Toast.makeText(context, "Embedded runtime setup failed: " + message,
                                        Toast.LENGTH_LONG).show();
                                return;
                            }
                            installedProtonIds.clear();
                            installedProtonIds.addAll(BionicRuntimeInstaller.getInstalledProtonIds(context));
                            installedFexVersions.clear();
                            installedFexVersions.addAll(BionicRuntimeInstaller.getInstalledFexCoreVersions(context));
                            protonAdapter.notifyDataSetChanged();
                            fexCoreAdapter.notifyDataSetChanged();
                            bionicReady[0] = BionicRuntimeInstaller.isImageFsReady(context)
                                    && !installedProtonIds.isEmpty() && !installedFexVersions.isEmpty();
                            if (!bionicReady[0]) {
                                Toast.makeText(context, "Embedded runtime installation is incomplete.",
                                        Toast.LENGTH_LONG).show();
                                return;
                            }
                            sContainerVariant.setSelection(1);
                            updateRuntimeVisibility.run();
                            Toast.makeText(context, "Embedded Bionic runtime is ready. You can create the container.",
                                    Toast.LENGTH_LONG).show();
                        });
                    return;
                }
                updateRuntimeVisibility.run();
            }
            @Override public void onNothingSelected(AdapterView<?> parent) {}
        });
        updateRuntimeVisibility.run();
        if (autoSelectBionic) {
            // With no glibc RootFS, guide the first-run flow directly into the bundled Bionic setup.
            sContainerVariant.post(() -> sContainerVariant.setSelection(1));
        }
""",
    "Container detail ABI and runtime selector")
detail = replace_once(detail,
    "                    container.setGraphicsDriver(graphicsDriver);\n",
    """                    if (container.isBionic()) {
                        container.setGraphicsDriver(GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
                        container.setDXWrapper(DXWrappers.WINED3D);
                        if (sFexCoreVersion.getSelectedItem() != null)
                            container.setFexCoreVersion(sFexCoreVersion.getSelectedItem().toString());
                        if (sFexCorePreset.getSelectedItem() != null)
                            container.setFexCorePreset(sFexCorePreset.getSelectedItem().toString());
                    } else container.setGraphicsDriver(graphicsDriver);
""",
    "Bionic edit uses Mali-safe fallback")
detail = replace_once(detail,
    """                    data.put("desktopTheme", desktopTheme);

                    if (wineInfos.size() > 1) {
                        data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier());
                    }""",
    """                    data.put("desktopTheme", desktopTheme);

                    boolean createBionic = sContainerVariant.getSelectedItemPosition() == 1;
                    if (createBionic) {
                        if (!bionicReady[0] || sProtonRuntime.getSelectedItem() == null || sFexCoreVersion.getSelectedItem() == null) {
                            Toast.makeText(context, "Bionic runtime components are incomplete. Import them in Settings.", Toast.LENGTH_LONG).show();
                            return;
                        }
                        data.put("containerVariant", "bionic");
                        data.put("wineVersion", sProtonRuntime.getSelectedItem().toString());
                        data.put("fexcoreVersion", sFexCoreVersion.getSelectedItem().toString());
                        data.put("fexcorePreset", sFexCorePreset.getSelectedItem().toString());
                        data.put("graphicsDriver", GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
                        data.put("dxwrapper", DXWrappers.WINED3D);
                    } else {
                        data.put("containerVariant", "glibc");
                        if (wineInfos.size() > 1) {
                            data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier());
                        }
                    }""",
    "Create container ABI selection")
detail = replace_once(detail,
    """                    manager.createContainerAsync(data, (container) -> {
                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();
                    });""",
    """                    manager.createContainerAsync(data, (container) -> {
                        preloaderDialog.close();
                        if (container == null) {
                            String reason = manager.getLastCreateError();
                            if (reason == null || reason.trim().isEmpty())
                                reason = "No detailed error was returned.";
                            Toast.makeText(context, "Container creation failed: " + reason,
                                    Toast.LENGTH_LONG).show();
                            return;
                        }
                        this.container = container;
                        saveWineRegistryKeys(view);
                        getActivity().onBackPressed();
                    });""",
    "Container detail reports creation failure")

detail_file.write_text(detail, encoding="utf-8")

detail_xml_file = RES / "layout/container_detail_fragment.xml"
detail_xml = detail_xml_file.read_text(encoding="utf-8")
detail_xml = replace_once(detail_xml,
    """            <EditText
                style="@style/EditText"
                android:id="@+id/ETName"
                android:inputType="textCapSentences" />
""",
    """            <EditText
                style="@style/EditText"
                android:id="@+id/ETName"
                android:inputType="textCapSentences" />

            <TextView
                android:layout_width="wrap_content"
                android:layout_height="wrap_content"
                android:text="Execution runtime" />

            <Spinner
                style="@style/ComboBox"
                android:id="@+id/SContainerVariant"
                android:layout_width="match_parent" />

            <LinearLayout
                android:id="@+id/LLBionicContainerOptions"
                android:layout_width="match_parent"
                android:layout_height="wrap_content"
                android:orientation="vertical"
                android:visibility="gone">

                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="Proton ARM64EC runtime" />
                <Spinner
                    style="@style/ComboBox"
                    android:id="@+id/SProtonRuntime"
                    android:layout_width="match_parent" />

                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="FEXCore version" />
                <Spinner
                    style="@style/ComboBox"
                    android:id="@+id/SFexCoreVersion"
                    android:layout_width="match_parent" />

                <TextView
                    android:layout_width="wrap_content"
                    android:layout_height="wrap_content"
                    android:text="FEXCore preset (Extreme is experimental)" />
                <Spinner
                    style="@style/ComboBox"
                    android:id="@+id/SFexCorePreset"
                    android:layout_width="match_parent" />
            </LinearLayout>
""",
    "Container detail Bionic UI")
detail_xml_file.write_text(detail_xml, encoding="utf-8")

gradle_file = APP / "app/build.gradle"
gradle_text = gradle_file.read_text(encoding="utf-8")
if "noCompress 'txz', 'wcp'" not in gradle_text:
    gradle_lines = gradle_text.splitlines(keepends=True)
    ndk_indices = [i for i, line in enumerate(gradle_lines)
                   if line.strip() == "ndkVersion '24.0.8215888'"]
    if len(ndk_indices) != 1:
        fail("Preserve precompressed Bionic APK assets: pinned NDK line was not found exactly once")
    gradle_lines[ndk_indices[0]:ndk_indices[0]] = [
        "    aaptOptions {\n",
        "        noCompress 'txz', 'wcp'\n",
        "    }\n",
        "\n",
    ]
    gradle_text = "".join(gradle_lines)
gradle_file.write_text(gradle_text, encoding="utf-8")

print("Integrated embedded Bionic runtime setup, per-container ARM64EC/FEXCore selection and APK assets.")

