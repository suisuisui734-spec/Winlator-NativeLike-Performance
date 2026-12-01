package com.winlator.runtime;

import android.content.res.AssetManager;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.security.MessageDigest;

/**
 * Safe staging helper for a bundled Wine runtime.
 *
 * Integration is intentionally opt-in until a complete, licensed Wine 11 bundle
 * is supplied and the runtime lifecycle integration has been tested.
 */
public final class BundledRuntimeInstaller {
    private BundledRuntimeInstaller() {}

    public static boolean stageAsset(
            AssetManager assets,
            String assetPath,
            File destination,
            String expectedSha256) {
        if (assets == null || assetPath == null || destination == null
                || expectedSha256 == null
                || !expectedSha256.matches("(?i)[0-9a-f]{64}")) {
            return false;
        }

        File parent = destination.getParentFile();
        if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) {
            return false;
        }

        File temporary = new File(parent, destination.getName() + ".staging");
        File backup = new File(parent, destination.getName() + ".previous");
        if (temporary.exists() && !temporary.delete()) return false;

        try (InputStream input = assets.open(assetPath);
             FileOutputStream output = new FileOutputStream(temporary)) {
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) {
                output.write(buffer, 0, count);
            }
            output.getFD().sync();

            if (!expectedSha256.equalsIgnoreCase(sha256(temporary))) {
                temporary.delete();
                return false;
            }

            if (backup.exists() && !backup.delete()) {
                temporary.delete();
                return false;
            }
            if (destination.exists() && !destination.renameTo(backup)) {
                temporary.delete();
                return false;
            }
            if (!temporary.renameTo(destination)) {
                if (backup.exists()) backup.renameTo(destination);
                temporary.delete();
                return false;
            }

            // Keep the previous validated file until the caller confirms runtime startup.
            return true;
        } catch (Exception exception) {
            temporary.delete();
            return false;
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new FileInputStream(file)) {
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) {
                digest.update(buffer, 0, count);
            }
        }

        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest.digest()) {
            hex.append(String.format("%02x", value & 0xff));
        }
        return hex.toString();
    }
}
