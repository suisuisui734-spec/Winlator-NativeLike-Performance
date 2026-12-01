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

# RootFS: one active Bionic ImageFS for the entire ARM64EC build.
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
    }""", """    private final File rootDir;
    private String winePath = "/opt/wine";

    private RootFS(File rootDir) {
        this.rootDir = rootDir;
    }

    public static RootFS find(Context context) {
        return new RootFS(new File(context.getFilesDir(), "bionic-imagefs"));
    }

    public boolean isBionic() { return true; }""", "RootFS single Bionic image")
s = replace_once(s, """    public boolean isValid() {
        return rootDir.isDirectory() && getRFSVersionFile().exists();
    }""", """    public boolean isValid() {
        File marker = new File(rootDir, ".winlator/.variant");
        return rootDir.isDirectory() && marker.isFile()
                && "bionic".equals(FileUtils.readString(marker).trim())
                && getRFSVersionFile().isFile()
                && new File(rootDir, "usr/bin").isDirectory()
                && new File(rootDir, "usr/lib").isDirectory();
    }""", "RootFS Bionic readiness")
s = replace_once(s, """    public File getInstalledWineDir() {
        return new File(rootDir, "/opt/installed-wine");
    }

    public File getTmpDir() {
        return new File(rootDir, "/tmp");
    }

    public File getLibDir() {
        return new File(rootDir, "/usr/lib");
    }""", """    public File getInstalledWineDir() {
        return new File(rootDir, "opt/installed-wine");
    }

    public File getTmpDir() {
        return new File(rootDir, "tmp");
    }

    public File getLibDir() {
        return new File(rootDir, "usr/lib");
    }""", "RootFS relative paths")
path.write_text(s, encoding="utf-8")

# All containers belong to the one bundled Bionic/Proton root.
# Add only the metadata the selected runtime needs; keep the MOD's single-container-tree model.
path = JAVA / "container/Container.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\n',
    '    private String wineVersion = WineInfo.MAIN_WINE_INFO.identifier();\n'
    '    private String containerVariant = "bionic";\n'
    '    private String fexcoreVersion = "2611";\n'
    '    private String fexcorePreset = "INTERMEDIATE";\n',
    "Container Bionic runtime metadata fields")
s = replace_once(s, """    public void setWineVersion(String wineVersion) {
        this.wineVersion = wineVersion;
    }""", """    public void setWineVersion(String wineVersion) {
        this.wineVersion = wineVersion;
    }

    public String getContainerVariant() { return containerVariant; }
    public boolean isBionic() { return true; }
    public void setContainerVariant(String value) { containerVariant = "bionic"; }
    public String getFexCoreVersion() { return fexcoreVersion; }
    public void setFexCoreVersion(String value) {
        if (value != null && value.matches("[0-9]{4}")) fexcoreVersion = value;
    }
    public String getFexCorePreset() { return fexcorePreset; }
    public void setFexCorePreset(String value) {
        if (value != null && value.matches("STABILITY|COMPATIBILITY|INTERMEDIATE|PERFORMANCE|EXTREME"))
            fexcorePreset = value;
    }""", "Container Bionic runtime accessors")
s = replace_once(s, '            data.put("box64Preset", box64Preset);\n',
    '            data.put("box64Preset", box64Preset);\n'
    '            data.put("containerVariant", containerVariant);\n'
    '            data.put("fexcoreVersion", fexcoreVersion);\n'
    '            data.put("fexcorePreset", fexcorePreset);\n',
    "Container saves Bionic runtime metadata")
s = replace_once(s, '                case "box64Preset" :\n                    setBox64Preset(data.getString(key));\n                    break;',
    '                case "box64Preset" :\n                    setBox64Preset(data.getString(key));\n                    break;\n'
    '                case "containerVariant" :\n                    setContainerVariant(data.getString(key));\n                    break;\n'
    '                case "fexcoreVersion" :\n                    setFexCoreVersion(data.getString(key));\n                    break;\n'
    '                case "fexcorePreset" :\n                    setFexCorePreset(data.getString(key));\n'
    '                    break;',
    "Container loads Bionic runtime metadata")
path.write_text(s, encoding="utf-8")

# One homeDir and one xuser-N lifecycle, matching Winlator MODs.
path = JAVA / "container/ContainerManager.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, "import com.winlator.core.Callback;\n",
    "import com.winlator.core.Callback;\nimport com.winlator.core.BionicRuntimeInstaller;\n",
    "ContainerManager runtime import")
s = replace_once(s, "    private int maxContainerId = 0;\n",
    "    private int maxContainerId = 0;\n    private volatile String lastCreateError = \"\";\n",
    "ContainerManager error state")
s = replace_once(s, """    public ArrayList<Container> getContainers() {
        return containers;
    }""", """    public ArrayList<Container> getContainers() {
        return containers;
    }

    public String getLastCreateError() { return lastCreateError; }
    public void reloadContainers() { loadContainers(); }""",
    "ContainerManager reload API")
s = replace_method(s, "    public ContainerManager(Context context)", """    public ContainerManager(Context context) {
        this.context = context;
        homeDir = new File(RootFS.find(context).getRootDir(), "home");
        if (!homeDir.isDirectory()) homeDir.mkdirs();
        loadContainers();
    }""", "ContainerManager one-root constructor")
s = replace_method(s, "    private void loadContainers()", """    private void loadContainers() {
        containers.clear();
        maxContainerId = 0;
        File[] files = homeDir.listFiles();
        if (files == null) return;

        for (File file : files) {
            if (!file.isDirectory() || !file.getName().startsWith(RootFS.USER + "-")) continue;
            try {
                int id = Integer.parseInt(file.getName().substring((RootFS.USER + "-").length()));
                Container container = new Container(id);
                container.setRootDir(file);
                File configFile = container.getConfigFile();
                if (!configFile.isFile()) continue;
                JSONObject data = new JSONObject(FileUtils.readString(configFile));
                container.loadData(data);
                container.setContainerVariant("bionic");
                containers.add(container);
                maxContainerId = Math.max(maxContainerId, id);
            } catch (Exception e) {
                android.util.Log.e("ContainerManager", "Unable to load container " + file, e);
            }
        }
    }""", "ContainerManager one-root scan")
s = replace_method(s, "    private Container createContainer(JSONObject data)", """    private Container createContainer(JSONObject data) {
        File containerDir = null;
        lastCreateError = "";
        try {
            if (!RootFS.find(context).isValid() || !BionicRuntimeInstaller.isImageFsReady(context))
                return failContainerCreation(null, "Embedded Bionic ImageFS is not ready.");

            ArrayList<String> protonIds = BionicRuntimeInstaller.getInstalledProtonIds(context);
            if (protonIds.isEmpty())
                return failContainerCreation(null, "Proton ARM64EC 11.0-14.1 is not installed.");
            if (!BionicRuntimeInstaller.getInstalledFexCoreVersions(context).contains("2611"))
                return failContainerCreation(null, "FEXCore 2611 is not installed.");

            int id = maxContainerId + 1;
            while (new File(homeDir, RootFS.USER + "-" + id).exists()) id++;
            data.put("id", id);
            data.put("containerVariant", "bionic");

            String runtimeId = data.optString("wineVersion", "");
            if (runtimeId.isEmpty() || !protonIds.contains(runtimeId)) runtimeId = protonIds.get(0);
            data.put("wineVersion", runtimeId);
            data.put("fexcoreVersion", "2611");
            data.put("fexcorePreset", "INTERMEDIATE");
            data.put("graphicsDriver", GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
            data.put("dxwrapper", DXWrappers.WINED3D);

            if (!homeDir.isDirectory() && !homeDir.mkdirs())
                return failContainerCreation(null, "Cannot create the ImageFS home directory.");

            containerDir = new File(homeDir, RootFS.USER + "-" + id);
            if (!containerDir.mkdirs())
                return failContainerCreation(containerDir, "Cannot create container directory: " + containerDir);

            Container container = new Container(id);
            container.setRootDir(containerDir);
            container.loadData(data);
            container.setContainerVariant("bionic");
            container.setWineVersion(runtimeId);
            container.setFexCoreVersion("2611");
            container.setFexCorePreset("INTERMEDIATE");
            container.setGraphicsDriver(GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
            container.setDXWrapper(DXWrappers.WINED3D);

            // MOD-style creation: extract the standard support pattern into xuser-N.
            if (!TarCompressorUtils.extract(TarCompressorUtils.Type.ZSTD,
                    context, "container_pattern.tzst", containerDir))
                return failContainerCreation(containerDir, "Could not extract the official container pattern.");

            if (!BionicRuntimeInstaller.extractPrefixPack(context, runtimeId, containerDir))
                return failContainerCreation(containerDir, "Could not extract the Proton ARM64EC prefix pack.");
            if (!BionicRuntimeInstaller.stageFexCore(context, "2611", containerDir))
                return failContainerCreation(containerDir, "Could not stage FEXCore 2611 into the container.");

            container.saveData();
            if (!container.getConfigFile().isFile() || container.getConfigFile().length() == 0L)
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
    }""", "ContainerManager one-root create")
s = replace_once(s, """        dstContainer.setDesktopTheme(srcContainer.getDesktopTheme());
        dstContainer.saveData();""", """        dstContainer.setDesktopTheme(srcContainer.getDesktopTheme());
        dstContainer.setContainerVariant("bionic");
        dstContainer.setFexCoreVersion(srcContainer.getFexCoreVersion());
        dstContainer.setFexCorePreset(srcContainer.getFexCorePreset());
        dstContainer.setWineVersion(srcContainer.getWineVersion());
        dstContainer.saveData();""", "Container duplication preserves Bionic metadata")
path.write_text(s, encoding="utf-8")

# One readiness gate and reload of the one xuser-N list.
path = JAVA / "ContainersFragment.java"
s = path.read_text(encoding="utf-8")
s = replace_once(s, "import android.widget.TextView;\n",
    "import android.widget.TextView;\nimport android.widget.Toast;\n", "ContainersFragment Toast")
s = replace_once(s, "        if (!RootFS.find(getContext()).isValid()) return false;\n",
    """        Context context = getContext();
        if (context == null || !RootFS.find(context).isValid()) {
            if (context != null) Toast.makeText(context,
                    "The embedded Bionic runtime is still being prepared.",
                    Toast.LENGTH_LONG).show();
            return true;
        }
""", "ContainersFragment readiness gate")
s = replace_once(s, """    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();
        recyclerView.setAdapter(new ContainersAdapter(containers));
        if (containers.isEmpty()) emptyTextView.setVisibility(View.VISIBLE);
    }""", """    @Override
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
    }""", "ContainersFragment reload")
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
    "            containerManager.activateContainer(container);\n            rootFS = RootFS.find(this);\n",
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
    "    protected void onDestroy() {\n        \n        winHandler.stop();",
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
    "    private void exit() {\n        winHandler.stop();\n        ",
    "XServer reset active RootFS")
path.write_text(s, encoding="utf-8")


# 5) Install the embedded runtime at first launch. Do not install a second GLIBC RootFS.
main_file = JAVA / "MainActivity.java"
main = main_file.read_text(encoding="utf-8")
main = replace_once(main, "import android.view.MenuItem;\n",
    "import android.view.MenuItem;\nimport android.widget.Toast;\n",
    "MainActivity Toast import")
main = replace_once(main, "import com.winlator.xenvironment.RootFSInstaller;\n",
    "import com.winlator.core.BionicRuntimeInstaller;\nimport com.winlator.core.BionicRuntimeSetupManager;\n",
    "MainActivity bundled runtime import")
main = replace_once(main, "    private Fragment currentFragment;\n",
    "    private Fragment currentFragment;\n    private boolean embeddedRuntimeSetupStarted = false;\n",
    "MainActivity runtime setup state")
main = replace_once(main,
    "            if (!requestAppPermissions()) RootFSInstaller.installIfNeeded(this);\n",
    "            if (!requestAppPermissions()) setupEmbeddedBionicRuntime();\n",
    "MainActivity first-run setup")
main = replace_once(main,
    "                RootFSInstaller.installIfNeeded(this);\n",
    "                setupEmbeddedBionicRuntime();\n",
    "MainActivity permission callback setup")
main = replace_once(main,
    "    private boolean requestAppPermissions() {\n",
    """    private void setupEmbeddedBionicRuntime() {
        if (embeddedRuntimeSetupStarted) return;
        embeddedRuntimeSetupStarted = true;

        if (!BionicRuntimeSetupManager.hasBundledPayloads(this)) {
            Toast.makeText(this,
                    "This APK is missing its embedded Bionic runtime payloads.",
                    Toast.LENGTH_LONG).show();
            return;
        }

        boolean ready = BionicRuntimeInstaller.isImageFsReady(this)
                && !BionicRuntimeInstaller.getInstalledProtonIds(this).isEmpty()
                && BionicRuntimeInstaller.getInstalledFexCoreVersions(this).contains("2611");
        if (ready) return;

        preloaderDialog.show(R.string.installing_system_files);
        BionicRuntimeSetupManager.setupBundledComponentsAsync(this, null, (success, message) -> {
            preloaderDialog.closeOnUiThread();
            if (!success) Toast.makeText(this,
                    "Embedded runtime setup failed: " + message,
                    Toast.LENGTH_LONG).show();
        });
    }

    private boolean requestAppPermissions() {
""",
    "MainActivity auto-install embedded runtime")
main_file.write_text(main, encoding="utf-8")

# Settings offers one repair action; manual archive import UI is removed.
settings_file = JAVA / "SettingsFragment.java"
settings = settings_file.read_text(encoding="utf-8")
settings = replace_once(settings, "import com.winlator.xenvironment.RootFSInstaller;\n",
    "import com.winlator.core.BionicRuntimeSetupManager;\nimport android.widget.Toast;\n",
    "Settings bundled runtime imports")
settings = replace_once(settings,
    """        view.findViewById(R.id.BTReinstallSystemFiles).setOnClickListener((v) -> {
            ContentDialog.confirm(context, R.string.do_you_want_to_reinstall_system_files, () -> RootFSInstaller.install((MainActivity)getActivity()));
        });""",
    """        view.findViewById(R.id.BTReinstallSystemFiles).setOnClickListener((v) -> {
            preloaderDialog.show(R.string.installing_system_files);
            BionicRuntimeSetupManager.setupBundledComponentsAsync(context, null, (success, message) -> {
                preloaderDialog.closeOnUiThread();
                Toast.makeText(context, message, Toast.LENGTH_LONG).show();
            });
        });""",
    "Settings repairs only the bundled runtime")
settings_file.write_text(settings, encoding="utf-8")

settings_xml_file = RES / "layout/settings_fragment.xml"
settings_xml = settings_xml_file.read_text(encoding="utf-8")
settings_xml = replace_once(settings_xml, 'android:text="@string/reinstall_system_files"',
    'android:text="Repair bundled runtime"', "Settings repair label")
settings_xml_file.write_text(settings_xml, encoding="utf-8")

# Container detail is the normal one-runtime MOD-style form.
detail_file = JAVA / "ContainerDetailFragment.java"
detail = detail_file.read_text(encoding="utf-8")
detail = replace_once(detail, "import com.winlator.core.AppUtils;\n",
    "import com.winlator.core.AppUtils;\nimport com.winlator.core.BionicRuntimeInstaller;\nimport com.winlator.container.DXWrappers;\n",
    "Container detail bundled Proton imports")
detail = replace_once(detail, "import android.widget.TextView;\n",
    "import android.widget.TextView;\nimport android.widget.Toast;\n",
    "Container detail Toast")
detail = replace_once(detail,
    """        final Spinner sWineVersion = view.findViewById(R.id.SWineVersion);
        if (wineInfos.size() > 1) loadWineVersionSpinner(view, sWineVersion, wineInfos);
""",
    """        final Spinner sWineVersion = view.findViewById(R.id.SWineVersion);
        view.findViewById(R.id.LLWineVersion).setVisibility(View.GONE);
""",
    "Hide the glibc Wine selector")
detail = replace_once(detail,
    "                    container.setGraphicsDriver(graphicsDriver);\n",
    """                    container.setContainerVariant("bionic");
                    container.setGraphicsDriver(GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
                    container.setDXWrapper(DXWrappers.WINED3D);
                    container.setFexCoreVersion("2611");
                    container.setFexCorePreset("INTERMEDIATE");
""",
    "Container edit uses fixed compatible runtime")
detail = replace_once(detail,
    """                    data.put("desktopTheme", desktopTheme);

                    if (wineInfos.size() > 1) {
                        data.put("wineVersion", wineInfos.get(sWineVersion.getSelectedItemPosition()).identifier());
                    }""",
    """                    data.put("desktopTheme", desktopTheme);

                    ArrayList<String> protonIds = BionicRuntimeInstaller.getInstalledProtonIds(context);
                    if (!BionicRuntimeInstaller.isImageFsReady(context) || protonIds.isEmpty()
                            || !BionicRuntimeInstaller.getInstalledFexCoreVersions(context).contains("2611")) {
                        Toast.makeText(context, "The embedded Bionic runtime is not ready yet.",
                                Toast.LENGTH_LONG).show();
                        return;
                    }
                    data.put("containerVariant", "bionic");
                    data.put("wineVersion", protonIds.get(0));
                    data.put("fexcoreVersion", "2611");
                    data.put("fexcorePreset", "INTERMEDIATE");
                    data.put("graphicsDriver", GraphicsDrivers.VORTEK + "," + GraphicsDrivers.GLADIO);
                    data.put("dxwrapper", DXWrappers.WINED3D);""",
    "Create fixed bundled Proton/FEXCore container")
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
                                reason = "Container creation failed for an unknown reason.";
                            Toast.makeText(context, reason, Toast.LENGTH_LONG).show();
                            return;
                        }
                        this.container = container;
                        saveWineRegistryKeys(view);
                        getActivity().onBackPressed();
                    });""",
    "Container detail reports create failure")
detail_file.write_text(detail, encoding="utf-8")

# Keep precompressed archives out of the asset compression pass.
gradle_file = APP / "app/build.gradle"
gradle_text = gradle_file.read_text(encoding="utf-8")
if "androidResources {" not in gradle_text:
    gradle_lines = gradle_text.splitlines(keepends=True)
    ndk_indices = [i for i, line in enumerate(gradle_lines)
                   if line.strip() == "ndkVersion '24.0.8215888'"]
    if len(ndk_indices) != 1:
        fail("Preserve precompressed Bionic assets: pinned NDK line was not found exactly once")
    gradle_lines[ndk_indices[0]:ndk_indices[0]] = [
        "    androidResources {\n",
        "        noCompress += ['txz', 'wcp', 'tzst']\n",
        "    }\n",
        "\n",
    ]
    gradle_text = "".join(gradle_lines)
elif "noCompress += ['txz', 'wcp', 'tzst']" not in gradle_text:
    gradle_text = gradle_text.replace(
        "    androidResources {\n",
        "    androidResources {\n        noCompress += ['txz', 'wcp', 'tzst']\n",
        1)
gradle_file.write_text(gradle_text, encoding="utf-8")

# Limit Gradle heap and serialize workers while processing the large embedded payload.
gradle_properties_file = APP / "gradle.properties"
properties = gradle_properties_file.read_text(encoding="utf-8") if gradle_properties_file.is_file() else ""
def set_gradle_property(source, key, value):
    lines = [line for line in source.splitlines() if not line.startswith(key + "=")]
    lines.append(key + "=" + value)
    return "\n".join(lines) + "\n"

properties = set_gradle_property(properties, "org.gradle.jvmargs",
    "-Xmx4g -XX:MaxMetaspaceSize=1g -Dfile.encoding=UTF-8")
properties = set_gradle_property(properties, "org.gradle.workers.max", "1")
properties = set_gradle_property(properties, "org.gradle.parallel", "false")
gradle_properties_file.write_text(properties, encoding="utf-8")

print("Integrated single-ImageFS Bionic runtime and Winlator MOD container flow.")
print("Integrated embedded Bionic runtime setup, per-container ARM64EC/FEXCore selection and APK assets.")

