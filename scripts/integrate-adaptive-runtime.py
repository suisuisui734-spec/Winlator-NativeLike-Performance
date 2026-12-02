#!/usr/bin/env python3
"""Integrate bounded per-container Box64 DynaCache and engine-aware DynaRec selection."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream" / "winlator" / "app"
JAVA = APP / "app/src/main/java/com/winlator"


def fail(message: str) -> None:
    raise SystemExit(f"ERROR: {message}")


def read(path: Path) -> str:
    if not path.is_file():
        fail(f"required upstream source is missing: {path}")
    return path.read_text(encoding="utf-8")


def write(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8")


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source:
        return source
    count = source.count(old)
    if count != 1:
        fail(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)


# Keep the detector conservative: only positively identified Unity/JIT folders
# change BIGBLOCK. Unknown games keep the established NativeLike Balanced value.
detector_file = JAVA / "box64/GameRuntimeProfileDetector.java"
detector_source = r'''package com.winlator.box64;

import java.io.File;
import java.util.Locale;

/**
 * Conservative game-engine classifier for Box64 DynaRec.
 *
 * It only applies the Unity/JIT block policy when engine marker files are found
 * beside the selected executable. Unknown titles always retain the normal
 * NativeLike Balanced policy.
 */
public final class GameRuntimeProfileDetector {
    public enum Profile {
        DEFAULT,
        UNITY_JIT
    }

    private GameRuntimeProfileDetector() {}

    public static Profile detect(File executable) {
        if (executable == null) return Profile.DEFAULT;

        File directory = executable.isDirectory() ? executable : executable.getParentFile();
        if (directory == null || !directory.isDirectory()) return Profile.DEFAULT;

        if (hasFile(directory, "UnityPlayer.dll")
                || hasFile(directory, "GameAssembly.dll")
                || new File(directory, "MonoBleedingEdge").isDirectory()) {
            return Profile.UNITY_JIT;
        }
        return Profile.DEFAULT;
    }

    public static String bigBlockOverride(File executable) {
        return detect(executable) == Profile.UNITY_JIT ? "0" : null;
    }

    private static boolean hasFile(File directory, String name) {
        File[] files = directory.listFiles();
        if (files == null) return false;
        for (File file : files) {
            if (file.isFile() && file.getName().toLowerCase(Locale.ENGLISH)
                    .equals(name.toLowerCase(Locale.ENGLISH))) return true;
        }
        return false;
    }
}
'''
if detector_file.exists():
    existing = read(detector_file)
    if existing != detector_source:
        fail(f"refusing to overwrite an unexpected detector implementation: {detector_file}")
else:
    write(detector_file, detector_source)

# Build an explicit cache namespace. The container directory is supplied by the
# launch activity, while Box64 and Wine identities prevent cross-version reuse.
cache_layout_file = JAVA / "box64/Box64CacheLayout.java"
cache_layout_source = r'''package com.winlator.box64;

import java.io.File;

/** Builds a private DynaCache directory for one container and runtime pair. */
public final class Box64CacheLayout {
    private Box64CacheLayout() {}

    private static String safeSegment(String value) {
        if (value == null || value.trim().isEmpty()) return "default";
        String safe = value.replaceAll("[^A-Za-z0-9._-]", "_");
        if (safe.equals(".") || safe.equals("..")) return "default";
        return safe;
    }

    public static File directory(File containerRoot, String box64Version, String wineRuntime) {
        if (containerRoot == null) throw new IllegalArgumentException("containerRoot is required");
        return new File(new File(new File(new File(containerRoot, ".cache/box64"),
                safeSegment(box64Version)), safeSegment(wineRuntime)), "");
    }
}
'''
if cache_layout_file.exists():
    if read(cache_layout_file) != cache_layout_source:
        fail("refusing to overwrite unexpected Box64CacheLayout implementation")
else:
    write(cache_layout_file, cache_layout_source)

# Launcher: persist DynaCache separately for each container, Box64 and Wine runtime.
launcher_file = JAVA / "xenvironment/components/GuestProgramLauncherComponent.java"
value = read(launcher_file)
value = replace_once(
    value,
    "import com.winlator.box64.Box64PresetManager;",
    "import com.winlator.box64.Box64PresetManager;\nimport com.winlator.box64.Box64CacheLayout;\nimport com.winlator.box64.GameRuntimeProfileDetector;",
    "adaptive detector import",
)
value = replace_once(
    value,
    '''    private String box64Preset = Box64Preset.CONSERVATIVE;
    private Callback<Integer> terminationCallback;''',
    '''    private String box64Preset = Box64Preset.CONSERVATIVE;
    private String gameExecutablePath;
    private File dynaCacheContainerDir;
    private String dynaCacheWineRuntime;
    private Callback<Integer> terminationCallback;''',
    "launcher game executable field",
)
value = replace_once(
    value,
    '''    public void setBox64Preset(String box64Preset) {
        this.box64Preset = box64Preset;
    }

    private int execGuestProgram() {''',
    '''    public void setBox64Preset(String box64Preset) {
        this.box64Preset = box64Preset;
    }

    public void setGameExecutablePath(String gameExecutablePath) {
        this.gameExecutablePath = gameExecutablePath;
    }

    public void setDynaCacheIdentity(File containerDir, String wineRuntime) {
        this.dynaCacheContainerDir = containerDir;
        this.dynaCacheWineRuntime = wineRuntime;
    }

    private int execGuestProgram() {''',
    "launcher game executable setter",
)
value = replace_once(
    value,
    '''        envVars.put("BOX64_DYNACACHE", "0");''',
    '''        // DynaCache reuses translated native code on later launches. Keep it
        // bounded and isolated by container + Box64 version to avoid stale
        // cross-runtime cache reuse and unbounded storage growth.
        envVars.put("BOX64_DYNACACHE", "1");
        envVars.put("BOX64_DYNACACHE_LIMIT", "512");
        String box64Version = preferences.getString("box64_version", DefaultVersion.BOX64);
        if (dynaCacheContainerDir != null) {
            File dynacacheDir = Box64CacheLayout.directory(
                    dynaCacheContainerDir, box64Version, dynaCacheWineRuntime);
            if (dynacacheDir.isDirectory() || dynacacheDir.mkdirs()) {
                envVars.put("BOX64_DYNACACHE_FOLDER", dynacacheDir.getAbsolutePath());
            }
        }''',
    "enable bounded Box64 DynaCache",
)
value = replace_once(
    value,
    '''        envVars.putAll(Box64PresetManager.getEnvVars(context, box64Preset));

        File box64RCFile''',
    '''        envVars.putAll(Box64PresetManager.getEnvVars(context, box64Preset));

        // Unity is explicitly a BIGBLOCK=0 workload in Box64 guidance because
        // it commonly combines JIT and high thread counts. Do not change any
        // other dynarec flags; explicit per-container env vars are applied
        // after this method and remain able to override the automatic choice.
        if (Box64Preset.NATIVELIKE.equals(box64Preset) && gameExecutablePath != null) {
            String bigBlock = GameRuntimeProfileDetector.bigBlockOverride(new File(gameExecutablePath));
            if (bigBlock != null) envVars.put("BOX64_DYNAREC_BIGBLOCK", bigBlock);
        }

        File box64RCFile''',
    "engine-aware DynaRec override",
)
write(launcher_file, value)

# Pass a real executable path from the launch intent or installed shortcut.
activity_file = JAVA / "XServerDisplayActivity.java"
value = read(activity_file)
value = replace_once(
    value,
    '''            guestProgramLauncherComponent.setGuestExecutable(guestExecutable);

            envVars.putAll(container.getEnvVars());''',
    '''            guestProgramLauncherComponent.setGuestExecutable(guestExecutable);

            String gameExecutablePath = null;
            if (shortcut != null && !shortcut.isLinkPath()) {
                gameExecutablePath = WineUtils.dosToUnixPath(shortcut.path, container);
            }
            else if (getIntent().hasExtra("exec_path")) {
                gameExecutablePath = getIntent().getStringExtra("exec_path");
            }
            if (gameExecutablePath != null
                    && new File(gameExecutablePath).getName().toLowerCase(java.util.Locale.ENGLISH).endsWith(".exe")) {
                guestProgramLauncherComponent.setGameExecutablePath(gameExecutablePath);
            }

            envVars.putAll(container.getEnvVars());''',
    "pass selected game executable into adaptive launcher",
)
value = replace_once(
    value,
    '''            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra("box64Preset", container.getBox64Preset()) : container.getBox64Preset());''',
    '''            guestProgramLauncherComponent.setBox64Preset(shortcut != null ? shortcut.getExtra("box64Preset", container.getBox64Preset()) : container.getBox64Preset());
            guestProgramLauncherComponent.setDynaCacheIdentity(container.getRootDir(), container.getWineVersion());''',
    "pass active container and Wine identity to DynaCache",
)
write(activity_file, value)

# Verify DynaCache is no longer disabled and AUTO detection is gated by the
# NativeLike preset, real executable path and exact Unity marker files.
launcher = read(launcher_file)
activity = read(activity_file)
detector = read(detector_file)
checks = {
    "DynaCache is enabled": 'envVars.put("BOX64_DYNACACHE", "1");' in launcher,
    "DynaCache storage is bounded": 'envVars.put("BOX64_DYNACACHE_LIMIT", "512");' in launcher,
    "DynaCache uses explicit container identity": 'setDynaCacheIdentity(File containerDir, String wineRuntime)' in launcher,
    "DynaCache directory uses container, Box64 and Wine identity": 'Box64CacheLayout.directory(' in launcher and 'dynaCacheContainerDir, box64Version, dynaCacheWineRuntime' in launcher,
    "DynaCache is no longer hard-disabled": 'envVars.put("BOX64_DYNACACHE", "0");' not in launcher,
    "Unity marker detection is conservative": 'hasFile(directory, "UnityPlayer.dll")' in detector and 'hasFile(directory, "GameAssembly.dll")' in detector,
    "Unity profile changes only BIGBLOCK": 'envVars.put("BOX64_DYNAREC_BIGBLOCK", bigBlock);' in launcher,
    "engine override gated to NativeLike": 'Box64Preset.NATIVELIKE.equals(box64Preset)' in launcher,
    "selected executable is passed to launcher": 'setGameExecutablePath(gameExecutablePath)' in activity,
    "active container and Wine runtime are passed to launcher": 'setDynaCacheIdentity(container.getRootDir(), container.getWineVersion())' in activity,
    "explicit container env vars still override automatic choice": launcher.index('envVars.putAll(this.envVars)') > launcher.index('addBox64EnvVars(envVars)'),
}
for name, passed in checks.items():
    if not passed:
        fail(f"adaptive runtime integration verification failed: {name}")

print("Integrated bounded DynaCache isolated by container, Box64 version and Wine runtime.")
print("Integrated conservative Unity/JIT DynaRec BIGBLOCK selection.")
print("Unknown games retain NativeLike Balanced; custom container env vars retain final precedence.")
