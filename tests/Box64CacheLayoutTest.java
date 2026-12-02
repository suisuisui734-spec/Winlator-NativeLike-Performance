import com.winlator.box64.Box64CacheLayout;

import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;

public final class Box64CacheLayoutTest {
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createTempDirectory("nativelike-cache-layout");
        File containerA = root.resolve("container-1").toFile();
        File containerB = root.resolve("container-2").toFile();

        File aWine10 = Box64CacheLayout.directory(containerA, "0.3.4", "wine-10.10");
        File aWine11 = Box64CacheLayout.directory(containerA, "0.3.4", "wine-11.0");
        File aBox64Next = Box64CacheLayout.directory(containerA, "0.3.5", "wine-10.10");
        File bWine10 = Box64CacheLayout.directory(containerB, "0.3.4", "wine-10.10");

        check(!aWine10.equals(aWine11), "different Wine runtimes must never share DynaCache");
        check(!aWine10.equals(aBox64Next), "different Box64 versions must never share DynaCache");
        check(!aWine10.equals(bWine10), "different containers must never share DynaCache");
        check(aWine10.toPath().startsWith(containerA.toPath()), "cache must remain under its container root");

        File hostile = Box64CacheLayout.directory(containerA, "../../outside", "wine/../../other");
        check(hostile.toPath().startsWith(containerA.toPath()), "runtime identifiers must not escape container root");
        check(!hostile.getPath().contains("/../../"), "path traversal segments must be neutralized");

        boolean nullRejected = false;
        try {
            Box64CacheLayout.directory(null, "0.3.4", "wine-10.10");
        }
        catch (IllegalArgumentException expected) {
            nullRejected = true;
        }
        check(nullRejected, "missing container root must fail closed");

        System.out.println("PASS: container, Box64 version, Wine runtime isolation and path safety");
    }
}
