#!/usr/bin/env python3
"""Integrate the pinned NLEE Box64 policy bridge into the pinned Winlator app."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "upstream/winlator/app"
SOURCE = ROOT / "nlee-integration"

required = [
    SOURCE / "native/CMakeLists.txt",
    SOURCE / "native/nlee_jni.cpp",
    SOURCE / "native/src/box64_controller.cpp",
    SOURCE / "native/src/execution_profile.cpp",
    SOURCE / "native/include/nlee/box64_controller.h",
    SOURCE / "native/include/nlee/execution_profile.h",
    SOURCE / "java/NleeNativeBridge.java",
]
for path in required:
    if not path.is_file():
        sys.exit(f"ERROR: missing NLEE source input: {path}")

cmake = APP / "app/src/main/cpp/CMakeLists.txt"
launcher = APP / "app/src/main/java/com/winlator/xenvironment/components/GuestProgramLauncherComponent.java"
if not cmake.is_file() or not launcher.is_file():
    sys.exit("ERROR: pinned Winlator app integration files are missing")

# Copy the native sources into the Android app module. They are compiled into
# the APK for arm64-v8a by the app's existing externalNativeBuild configuration.
native_dest = APP / "app/src/main/cpp/nlee"
for relative in ("CMakeLists.txt", "nlee_jni.cpp", "src/box64_controller.cpp",
                 "src/execution_profile.cpp", "include/nlee/box64_controller.h",
                 "include/nlee/execution_profile.h"):
    destination = native_dest / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE / "native" / relative, destination)

java_dest = APP / "app/src/main/java/com/winlator/nlee/NleeNativeBridge.java"
java_dest.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(SOURCE / "java/NleeNativeBridge.java", java_dest)

cmake_text = cmake.read_text(encoding="utf-8")
cmake_anchor = "add_subdirectory(gladiorenderer)\n"
if "add_subdirectory(nlee)" not in cmake_text:
    if cmake_text.count(cmake_anchor) != 1:
        sys.exit("ERROR: app CMakeLists anchor changed; refusing unsafe NLEE insertion")
    cmake_text = cmake_text.replace(cmake_anchor, cmake_anchor + "add_subdirectory(nlee)\n", 1)
    cmake.write_text(cmake_text, encoding="utf-8")

launcher_text = launcher.read_text(encoding="utf-8")
imports = [
    ("import com.winlator.box64.Box64PresetManager;\n", "import com.winlator.box64.Box64Utils;\n"),
    ("import com.winlator.core.ProcessHelper;\n", "import com.winlator.nlee.NleeNativeBridge;\n"),
    ("import java.util.List;\n", "import java.util.List;\nimport java.util.Map;\n"),
]
for anchor, addition in imports:
    if addition.strip() not in launcher_text:
        if launcher_text.count(anchor) != 1:
            sys.exit(f"ERROR: launcher import anchor changed: {anchor.strip()}")
        launcher_text = launcher_text.replace(anchor, anchor + addition, 1)

launch_anchor = "        EnvVars envVars = new EnvVars();\n        addBox64EnvVars(envVars);\n"
launch_replacement = launch_anchor + "        applyNleeBox64Profile(envVars);\n"
if "applyNleeBox64Profile(envVars);" not in launcher_text:
    if launcher_text.count(launch_anchor) != 1:
        sys.exit("ERROR: Box64 launch environment anchor changed; refusing unsafe insertion")
    launcher_text = launcher_text.replace(launch_anchor, launch_replacement, 1)

method_anchor = "    private void addBox64EnvVars(EnvVars envVars) {\n"
method = """    private void applyNleeBox64Profile(EnvVars envVars) {
        final int policy;
        if (Box64Preset.CONSERVATIVE.equals(box64Preset)) policy = 0;
        else if (Box64Preset.INTERMEDIATE.equals(box64Preset)) policy = 1;
        else if (Box64Preset.PERFORMANCE.equals(box64Preset)) policy = 2;
        else return; // Stability and custom presets remain entirely upstream-controlled.

        String detectedVersion = Box64Utils.extractBinVersion(environment.getContext());
        Map<String, String> nleeOptions = NleeNativeBridge.buildEnvironment(detectedVersion, policy);
        if (nleeOptions == null) return; // Unknown version/library: preserve Winlator preset.
        for (Map.Entry<String, String> option : nleeOptions.entrySet()) {
            envVars.put(option.getKey(), option.getValue());
        }
    }

"""
if "private void applyNleeBox64Profile(EnvVars envVars)" not in launcher_text:
    if launcher_text.count(method_anchor) != 1:
        sys.exit("ERROR: Box64 environment method anchor changed; refusing unsafe method insertion")
    launcher_text = launcher_text.replace(method_anchor, method + method_anchor, 1)
launcher.write_text(launcher_text, encoding="utf-8")

if "add_subdirectory(nlee)" not in cmake.read_text(encoding="utf-8"):
    sys.exit("ERROR: NLEE native CMake target was not registered")
if "applyNleeBox64Profile(envVars);" not in launcher.read_text(encoding="utf-8"):
    sys.exit("ERROR: NLEE policy is not connected to the Box64 launch path")
print("Integrated NLEE into the pinned Winlator Box64 launch path.")
print("Runtime mismatch, unavailable JNI, Stability, and Custom presets safely retain upstream behavior.")
