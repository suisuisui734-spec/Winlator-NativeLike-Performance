package com.winlator.xenvironment.components;

import android.os.Process;
import android.util.Log;

import com.winlator.container.Container;
import com.winlator.core.BionicFexCoreManager;
import com.winlator.core.BionicRuntimeInstaller;
import com.winlator.core.Callback;
import com.winlator.core.EnvVars;
import com.winlator.core.FileUtils;
import com.winlator.core.ProcessHelper;
import com.winlator.xconnector.UnixSocketConfig;
import com.winlator.xenvironment.EnvironmentComponent;
import com.winlator.xenvironment.RootFS;

import java.io.File;
import java.util.List;

/**
 * Native Android/Bionic launcher for ARM64EC Proton.
 * Deliberately does not inherit GuestProgramLauncherComponent and never invokes Box64.
 */
public final class BionicProgramLauncherComponent extends EnvironmentComponent {
    private static final String TAG = "BionicProgramLauncher";
    private static final Object LOCK = new Object();

    private final Container container;
    private String guestExecutable = "wine explorer";
    private EnvVars extraEnvVars = new EnvVars();
    private Callback<Integer> terminationCallback;
    private int pid = -1;

    public BionicProgramLauncherComponent(Container container) {
        this.container = container;
    }

    public void setGuestExecutable(String command) {
        if (command != null && !command.trim().isEmpty()) guestExecutable = command.trim();
    }

    public void setEnvVars(EnvVars vars) {
        extraEnvVars = vars != null ? vars : new EnvVars();
    }

    public void setTerminationCallback(Callback<Integer> callback) {
        terminationCallback = callback;
    }

    @Override
    public void start() {
        synchronized (LOCK) {
            stop();
            RootFS rootFS = environment.getRootFS();
            if (container == null || !container.isBionic() || rootFS == null || !rootFS.isBionic()) {
                fail("Bionic launch requested for a non-Bionic container");
                return;
            }
            if (!BionicRuntimeInstaller.isImageFsReady(environment.getContext())) {
                fail("Bionic ImageFS is not installed");
                return;
            }

            String runtimeId = container.getWineVersion();
            File runtimeDir = BionicRuntimeInstaller.getRuntimeDir(environment.getContext(), runtimeId);
            File wine = BionicRuntimeInstaller.getRuntimeWine(environment.getContext(), runtimeId);
            File unixLib = BionicRuntimeInstaller.getRuntimeUnixLibDir(environment.getContext(), runtimeId);
            if (runtimeDir == null || !runtimeDir.isDirectory() || wine == null || !wine.isFile()
                    || unixLib == null || !new File(unixLib, "ntdll.so").isFile()) {
                fail("Selected ARM64EC Proton runtime is incomplete or not installed");
                return;
            }

            String fexVersion = container.getFexCoreVersion();
            if (!BionicRuntimeInstaller.stageFexCore(environment.getContext(), fexVersion, container.getRootDir())) {
                fail("FEXCore " + fexVersion + " is missing or its WoW64 DLL could not be staged");
                return;
            }

            EnvVars fexConfig = BionicFexCoreManager.getEnvVars(container.getFexCorePreset());
            if (!BionicFexCoreManager.writeContainerConfig(container.getRootDir(), fexConfig)) {
                fail("Unable to write the per-container FEXCore configuration");
                return;
            }

            File rootDir = rootFS.getRootDir();
            File prefix = new File(container.getRootDir(), ".wine");
            if (!new File(prefix, "drive_c/windows").isDirectory()) {
                fail("ARM64EC prefix is missing. Recreate the container from its Proton prefix pack.");
                return;
            }

            EnvVars vars = new EnvVars();
            vars.putAll(extraEnvVars);
            vars.putAll(fexConfig);
            vars.put("HOME", new File(rootDir, RootFS.HOME_PATH).getPath());
            vars.put("USER", RootFS.USER);
            vars.put("TMPDIR", rootFS.getTmpDir().getPath());
            vars.put("DISPLAY", extraEnvVars.has("DISPLAY") ? extraEnvVars.get("DISPLAY") : ":0");
            vars.put("WINEPREFIX", prefix.getAbsolutePath());
            vars.put("WINEARCH", "win64");
            if (!extraEnvVars.has("WINEDEBUG")) vars.put("WINEDEBUG", "-all");
            if (!vars.has("WINEESYNC")) vars.put("WINEESYNC", "1");
            vars.put("PATH", wine.getParentFile().getAbsolutePath() + ":"
                    + new File(rootDir, "usr/bin").getAbsolutePath() + ":/system/bin");
            vars.put("LD_LIBRARY_PATH", unixLib.getAbsolutePath() + ":"
                    + new File(runtimeDir, "lib").getAbsolutePath() + ":"
                    + new File(rootDir, "usr/lib").getAbsolutePath() + ":/system/lib64");
            vars.put("WINEDLLPATH", new File(runtimeDir, "lib/wine/aarch64-windows").getAbsolutePath());
            vars.put("HODLL", "libwow64fex.dll");
            vars.put("ANDROID_SYSVSHM_SERVER", rootDir.getPath() + UnixSocketConfig.SYSVSHM_SERVER_PATH);
            vars.put("WINE_DISABLE_FULLSCREEN_HACK", "1");

            File sysvshm = new File(rootDir, "usr/lib/libandroid-sysvshm.so");
            if (sysvshm.isFile()) {
                String existingPreload = extraEnvVars.get("LD_PRELOAD");
                vars.put("LD_PRELOAD", (existingPreload.isEmpty() ? "" : existingPreload + ":") + sysvshm.getAbsolutePath());
            }

            String guestArgs = guestExecutable.replaceFirst("^(wine|wine64)\\s*", "").trim();
            String command = quote(wine.getAbsolutePath()) + (guestArgs.isEmpty() ? "" : " " + guestArgs);
            File workDir = new File(container.getRootDir(), ".wine/drive_c");
            Log.i(TAG, "Starting ARM64EC Proton without Box64: " + runtimeId + " / FEXCore " + fexVersion);
            pid = ProcessHelper.exec(command, vars, workDir.isDirectory() ? workDir : container.getRootDir(),
                    status -> {
                        synchronized (LOCK) { pid = -1; }
                        if (terminationCallback != null) terminationCallback.call(status);
                    });
            if (pid <= 0) fail("Android could not start the Bionic Proton executable");
        }
    }

    private void fail(String message) {
        Log.e(TAG, message);
        if (terminationCallback != null) terminationCallback.call(1);
    }

    private static String quote(String value) {
        return "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    @Override
    public void stop() {
        synchronized (LOCK) {
            if (pid > 0) {
                ProcessHelper.killProcess(pid);
                pid = -1;
            }
        }
    }

    @Override
    public void onPause() {
        synchronized (LOCK) {
            if (pid <= 0) return;
            List<ProcessHelper.PStat> children = ProcessHelper.getChildProcesses();
            for (int i = children.size() - 1; i >= 0; i--) {
                ProcessHelper.PStat process = children.get(i);
                if (process.guestProcess && process.state != ProcessHelper.PState.STOPPED)
                    ProcessHelper.suspendProcess(process.pid);
            }
        }
    }

    @Override
    public void onResume() {
        synchronized (LOCK) {
            if (pid <= 0) return;
            List<ProcessHelper.PStat> children = ProcessHelper.getChildProcesses();
            for (ProcessHelper.PStat process : children) {
                if (process.guestProcess && process.state == ProcessHelper.PState.STOPPED)
                    ProcessHelper.resumeProcess(process.pid);
            }
        }
    }
}
