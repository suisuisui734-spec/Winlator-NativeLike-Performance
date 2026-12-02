import com.winlator.box64.GameRuntimeProfileDetector;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;

public final class GameRuntimeProfileDetectorTest {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    private static File createExecutable(Path directory, String name) throws Exception {
        Files.createDirectories(directory);
        Path executable = directory.resolve(name);
        Files.createFile(executable);
        return executable.toFile();
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("nativelike-profile-test");

        File unknownGame = createExecutable(root.resolve("UnknownGame"), "game.exe");
        check(
            GameRuntimeProfileDetector.detect(unknownGame) == GameRuntimeProfileDetector.Profile.DEFAULT,
            "Unknown games must keep the default profile"
        );
        check(
            GameRuntimeProfileDetector.bigBlockOverride(unknownGame) == null,
            "Unknown games must not receive a BIGBLOCK override"
        );

        Path unityDir = root.resolve("UnityGame");
        File unityGame = createExecutable(unityDir, "game.exe");
        Files.createFile(unityDir.resolve("unityplayer.DLL"));
        check(
            GameRuntimeProfileDetector.detect(unityGame) == GameRuntimeProfileDetector.Profile.UNITY_JIT,
            "UnityPlayer marker must select the Unity/JIT profile case-insensitively"
        );
        check(
            "0".equals(GameRuntimeProfileDetector.bigBlockOverride(unityGame)),
            "Unity/JIT profile must select BIGBLOCK=0"
        );

        Path il2cppDir = root.resolve("Il2CppGame");
        File il2cppGame = createExecutable(il2cppDir, "game.exe");
        Files.createFile(il2cppDir.resolve("GameAssembly.dll"));
        check(
            GameRuntimeProfileDetector.detect(il2cppGame) == GameRuntimeProfileDetector.Profile.UNITY_JIT,
            "GameAssembly marker must select the Unity/JIT profile"
        );

        Path monoDir = root.resolve("MonoGame");
        File monoGame = createExecutable(monoDir, "game.exe");
        Files.createDirectory(monoDir.resolve("MonoBleedingEdge"));
        check(
            GameRuntimeProfileDetector.detect(monoGame) == GameRuntimeProfileDetector.Profile.UNITY_JIT,
            "MonoBleedingEdge marker must select the Unity/JIT profile"
        );

        check(
            GameRuntimeProfileDetector.detect(null) == GameRuntimeProfileDetector.Profile.DEFAULT,
            "Null executable must safely fall back to the default profile"
        );

        System.out.println("PASS: unknown, UnityPlayer, GameAssembly, MonoBleedingEdge and null-path cases");
    }
}
