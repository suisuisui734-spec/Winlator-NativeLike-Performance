package com.winlator.core;

import android.content.Context;
import android.net.Uri;
import android.util.Log;

import com.winlator.xenvironment.RootFS;

import org.apache.commons.compress.archivers.tar.TarArchiveEntry;
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream;
import org.apache.commons.compress.compressors.zstandard.ZstdCompressorInputStream;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Imports a separately distributed Wine 11 ZIP package.
 *
 * The package contains exactly:
 *   manifest.json
 *   wine11-runtime.tzst
 *
 * The runtime archive is never copied into APK assets. It is verified, safely
 * extracted to a private staging directory, then passed to Winlator's existing
 * WineInstaller version-detection and prefix-generation flow.
 */
public final class Wine11RuntimeImporter {
    private static final String TAG = "Wine11RuntimeImport";
    private static final String EXPECTED_SOURCE_COMMIT = "db11d0fe6a169c457e23d007e20404643d067aa8";
    private static final String MANIFEST_NAME = "manifest.json";
    private static final String ARCHIVE_NAME = "wine11-runtime.tzst";
    private static final long MAX_MANIFEST_BYTES = 64L * 1024L;
    private static final long MAX_ARCHIVE_BYTES = 2L * 1024L * 1024L * 1024L;
    private static final long MAX_EXPANDED_BYTES = 8L * 1024L * 1024L * 1024L;
    private static final int MAX_TAR_ENTRIES = 250000;
    private static final AtomicBoolean IMPORTING = new AtomicBoolean(false);
    private static volatile String lastError = "No import attempt has run.";

    public static String getLastError() {
        return lastError;
    }

    private static void setLastError(String message) {
        lastError = message == null || message.trim().isEmpty() ? "Unknown import error" : message;
        Log.e(TAG, lastError);
    }

    private Wine11RuntimeImporter() {}

    public static void importPackageAsync(Context context, Uri packageUri, Callback<WineInfo> callback) {
        if (context == null) {
            setLastError("Android context is unavailable.");
            deliver(callback, null);
            return;
        }
        if (packageUri == null) {
            setLastError("No package file was selected.");
            deliver(callback, null);
            return;
        }
        if (!IMPORTING.compareAndSet(false, true)) {
            setLastError("Another Wine 11 import is already running.");
            deliver(callback, null);
            return;
        }

        lastError = "Preparing Wine 11 import...";
        Context appContext = context.getApplicationContext();
        if (appContext == null) appContext = context;
        final Context safeAppContext = appContext;
        ExecutorService importExecutor = Executors.newSingleThreadExecutor();
        importExecutor.execute(() -> {
            File archiveFile = new File(safeAppContext.getCacheDir(), "wine11-runtime-import.tzst");
            File stagingDir = null;
            String stage = "checking Winlator system files";
            try {
                RootFS rootFS = RootFS.find(safeAppContext);
                if (rootFS == null || !rootFS.isValid()) {
                    throw new IOException("Winlator system files are not installed or RootFS is invalid");
                }

                File installedWineDir = rootFS.getInstalledWineDir();
                if (installedWineDir == null) throw new IOException("Winlator installed-Wine directory is unavailable");
                File preinstallDir = new File(installedWineDir, "preinstall");
                if (!preinstallDir.isDirectory() && !preinstallDir.mkdirs()) {
                    throw new IOException("Cannot create Winlator preinstall directory: " + preinstallDir);
                }
                // Keep staging inside WineInstaller's preinstall area so its normal
                // success/failure cleanup also owns this directory.
                stagingDir = new File(preinstallDir, "wine11-import-staging");

                FileUtils.delete(archiveFile);
                FileUtils.delete(stagingDir);
                if (!stagingDir.mkdirs()) throw new IOException("Cannot create staging directory: " + stagingDir);

                stage = "reading the selected ZIP package";
                JSONObject manifest = readPackageAndArchive(safeAppContext, packageUri, archiveFile);

                stage = "checking Wine 11 manifest and SHA-256";
                validateManifest(manifest, archiveFile);

                stage = "extracting the Zstandard runtime archive";
                extractSafely(archiveFile, stagingDir);
                FileUtils.delete(archiveFile);

                stage = "checking extracted Wine files and architecture";
                validateExtractedRuntime(stagingDir);

                // Capture a stable path for the asynchronous Wine version probe.
                final File runtimeStagingDir = stagingDir;
                stage = "starting Wine 11 version detection through Box64";
                WineInstaller.findWineVersionAsync(context, runtimeStagingDir, wineInfo -> {
                    IMPORTING.set(false);
                    if (wineInfo == null) {
                        int exitCode = WineInstaller.getLastWineVersionProbeExitCode();
                        String probeOutput = WineInstaller.getLastWineVersionProbeOutput();
                        if (probeOutput == null || probeOutput.trim().isEmpty()) {
                            probeOutput = "Box64 produced no captured stdout/stderr. Check Logcat tag Wine11RuntimeImport and Box64.";
                        }
                        else {
                            probeOutput = probeOutput.trim();
                            if (probeOutput.length() > 1800) probeOutput = probeOutput.substring(probeOutput.length() - 1800);
                        }
                        setLastError("Wine 11 was extracted, but Box64 could not detect its version (exit="
                                + exitCode + "). Check Wine 11 library paths/dependencies. Box64 output: " + probeOutput);
                        FileUtils.delete(runtimeStagingDir);
                        deliver(callback, null);
                        return;
                    }
                    if (!"11.0".equals(wineInfo.fullVersion())) {
                        setLastError("The runtime started but reported Wine " + wineInfo.fullVersion() + " instead of Wine 11.0.");
                        FileUtils.delete(runtimeStagingDir);
                        deliver(callback, null);
                        return;
                    }
                    lastError = "";
                    deliver(callback, wineInfo);
                });
            }
            catch (Exception exception) {
                FileUtils.delete(archiveFile);
                FileUtils.delete(stagingDir);
                String detail = exception.getMessage();
                if (detail == null || detail.trim().isEmpty()) detail = exception.getClass().getSimpleName();
                setLastError("Failed while " + stage + ": " + detail);
                Log.e(TAG, "Wine 11 manual import failed", exception);
                IMPORTING.set(false);
                deliver(callback, null);
            }
            finally {
                importExecutor.shutdown();
            }
        });
    }

    private static JSONObject readPackageAndArchive(Context context, Uri packageUri, File archiveFile) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        InputStream opened = context.getContentResolver().openInputStream(packageUri);
        if (opened == null) throw new IOException("Unable to open selected package");
        try (InputStream source = opened;
             ZipInputStream zip = new ZipInputStream(new BufferedInputStream(source))) {

            ZipEntry manifestEntry = zip.getNextEntry();
            if (manifestEntry == null || manifestEntry.isDirectory() || !MANIFEST_NAME.equals(manifestEntry.getName())) {
                throw new IOException("Package must start with manifest.json");
            }

            byte[] manifestBytes = readLimited(zip, MAX_MANIFEST_BYTES);
            zip.closeEntry();
            JSONObject manifest = new JSONObject(new String(manifestBytes, "UTF-8"));

            ZipEntry archiveEntry = zip.getNextEntry();
            if (archiveEntry == null || archiveEntry.isDirectory() || !ARCHIVE_NAME.equals(archiveEntry.getName())) {
                throw new IOException("Package is missing wine11-runtime.tzst");
            }

            long expectedSize = manifest.optLong("archive_size_bytes", -1L);
            if (expectedSize <= 0L || expectedSize > MAX_ARCHIVE_BYTES) {
                throw new IOException("Invalid runtime archive size in manifest");
            }

            File parent = archiveFile.getParentFile();
            if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) {
                throw new IOException("Unable to create runtime cache directory");
            }

            long written = 0L;
            try (FileOutputStream output = new FileOutputStream(archiveFile)) {
                byte[] buffer = new byte[64 * 1024];
                int count;
                while ((count = zip.read(buffer)) != -1) {
                    written += count;
                    if (written > expectedSize || written > MAX_ARCHIVE_BYTES) {
                        throw new IOException("Runtime archive exceeds its declared size");
                    }
                    digest.update(buffer, 0, count);
                    output.write(buffer, 0, count);
                }
                output.getFD().sync();
            }
            zip.closeEntry();

            if (written != expectedSize) throw new IOException("Runtime archive size does not match manifest");
            ZipEntry extraEntry = zip.getNextEntry();
            if (extraEntry != null) throw new IOException("Unexpected extra file in Wine 11 package");
            manifest.put("_actual_sha256", toHex(digest.digest()));
            return manifest;
        }
    }

    private static byte[] readLimited(InputStream input, long limit) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        long total = 0L;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > limit) throw new IOException("Runtime manifest is too large");
            output.write(buffer, 0, count);
        }
        return output.toByteArray();
    }

    private static void validateManifest(JSONObject manifest, File archiveFile) throws IOException {
        if (manifest.optInt("schema", -1) != 1
                || !"ready".equals(manifest.optString("bundle_state", ""))
                || !"wine-11.0-box64-x86_64".equals(manifest.optString("runtime_id", ""))
                || !"11.0".equals(manifest.optString("runtime_version", ""))
                || !"wine11-runtime.tzst".equals(manifest.optString("archive", ""))
                || !"zstd".equalsIgnoreCase(manifest.optString("compression", ""))
                || !"x86_64-linux-gnu".equals(manifest.optString("host_abi", ""))
                || !"arm64-v8a".equals(manifest.optString("device_abi", ""))
                || !"box64".equalsIgnoreCase(manifest.optString("execution_layer", ""))
                || !EXPECTED_SOURCE_COMMIT.equals(manifest.optString("source_commit", ""))) {
            throw new IOException("Wine 11 package metadata does not match this build");
        }

        JSONArray guests = manifest.optJSONArray("guest_architectures");
        boolean hasX64 = false;
        boolean hasI386 = false;
        boolean hasArm64ec = false;
        if (guests != null) {
            for (int i = 0; i < guests.length(); i++) {
                String guest = guests.optString(i, "");
                if ("x86_64".equals(guest)) hasX64 = true;
                else if ("i386".equals(guest)) hasI386 = true;
                else if ("arm64ec".equalsIgnoreCase(guest)) hasArm64ec = true;
            }
        }
        if (!hasX64 || !hasI386 || hasArm64ec) throw new IOException("Unsupported Wine guest architecture list");

        String expectedHash = manifest.optString("sha256", "").toLowerCase(Locale.ROOT);
        if (!expectedHash.matches("[0-9a-f]{64}")) throw new IOException("Invalid SHA-256 in Wine 11 manifest");
        if (!expectedHash.equals(manifest.optString("_actual_sha256", ""))) {
            throw new IOException("Wine 11 runtime SHA-256 verification failed");
        }
        if (!archiveFile.isFile() || archiveFile.length() != manifest.optLong("archive_size_bytes", -1L)) {
            throw new IOException("Wine 11 runtime archive is incomplete");
        }
    }

    private static void extractSafely(File archiveFile, File destination) throws IOException {
        final String rootPath = destination.getCanonicalPath();
        long expandedBytes = 0L;
        int entryCount = 0;

        try (InputStream fileInput = new BufferedInputStream(new FileInputStream(archiveFile));
             ZstdCompressorInputStream zstdInput = new ZstdCompressorInputStream(fileInput);
             TarArchiveInputStream tar = new TarArchiveInputStream(zstdInput)) {
            TarArchiveEntry entry;
            while ((entry = tar.getNextTarEntry()) != null) {
                if (++entryCount > MAX_TAR_ENTRIES) throw new IOException("Runtime archive contains too many entries");
                if (!tar.canReadEntryData(entry)) throw new IOException("Unsupported tar entry encoding");

                File output = resolveSafeEntry(destination, rootPath, entry.getName());
                if (entry.isDirectory()) {
                    if (!output.isDirectory() && !output.mkdirs()) throw new IOException("Unable to create runtime directory");
                    FileUtils.chmod(output, entry.getMode() & 0777);
                }
                else if (entry.isSymbolicLink()) {
                    String linkName = entry.getLinkName();
                    if (linkName == null || linkName.isEmpty() || linkName.startsWith("/") || linkName.indexOf('\\') >= 0) {
                        throw new IOException("Unsafe symbolic link in runtime archive");
                    }
                    File parent = output.getParentFile();
                    if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) throw new IOException("Unable to create link parent");
                    String targetPath = new File(parent, linkName).getCanonicalPath();
                    ensureInsideRoot(rootPath, targetPath);
                    FileUtils.symlink(linkName, output.getAbsolutePath());
                    if (!FileUtils.isSymlink(output)) throw new IOException("Unable to create runtime symbolic link");
                }
                else if (entry.isFile()) {
                    File parent = output.getParentFile();
                    if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) throw new IOException("Unable to create runtime file parent");
                    long fileBytes = 0L;
                    try (BufferedOutputStream out = new BufferedOutputStream(new FileOutputStream(output))) {
                        byte[] buffer = new byte[64 * 1024];
                        int count;
                        while ((count = tar.read(buffer)) != -1) {
                            fileBytes += count;
                            expandedBytes += count;
                            if (expandedBytes > MAX_EXPANDED_BYTES) throw new IOException("Expanded Wine runtime exceeds safety limit");
                            out.write(buffer, 0, count);
                        }
                    }
                    int mode = entry.getMode() & 0777;
                    FileUtils.chmod(output, mode == 0 ? 0644 : mode);
                }
                else {
                    // Devices, FIFOs, hard links and other special tar entries are not needed by this runtime.
                    throw new IOException("Unsupported special file in Wine 11 archive");
                }
            }
        }
    }

    private static File resolveSafeEntry(File root, String rootPath, String entryName) throws IOException {
        if (entryName == null || entryName.isEmpty() || entryName.startsWith("/") || entryName.indexOf('\\') >= 0) {
            throw new IOException("Unsafe path in Wine 11 archive");
        }

        String normalized = entryName;
        while (normalized.startsWith("./")) normalized = normalized.substring(2);
        if (normalized.equals(".") || normalized.isEmpty()) return root;

        File output = root;
        String[] parts = normalized.split("/");
        for (String part : parts) {
            if (part.isEmpty() || part.equals(".")) continue;
            if (part.equals("..")) throw new IOException("Path traversal in Wine 11 archive");
            output = new File(output, part);
        }
        ensureInsideRoot(rootPath, output.getCanonicalPath());
        return output;
    }

    private static void ensureInsideRoot(String rootPath, String candidatePath) throws IOException {
        if (!candidatePath.equals(rootPath) && !candidatePath.startsWith(rootPath + File.separator)) {
            throw new IOException("Runtime archive attempted to write outside its staging directory");
        }
    }

    private static void validateExtractedRuntime(File stagingDir) throws IOException {
        File wineBinary = new File(stagingDir, "bin/wine");
        if (!isX86_64Elf(wineBinary)) throw new IOException("Wine loader is not an x86-64 Linux ELF executable");
        requireDirectory(stagingDir, "lib/wine/x86_64-unix");
        requireDirectory(stagingDir, "lib/wine/x86_64-windows");
        requireDirectory(stagingDir, "lib/wine/i386-windows");

        // Wine dynamically dlopens ntdll.so immediately after starting its
        // host loader. A missing or wrong-architecture file must be rejected
        // before Box64 is launched, not reported as a generic version-probe
        // failure after the archive has already been extracted.
        File ntdll = new File(stagingDir, "lib/wine/x86_64-unix/ntdll.so");
        if (!isX86_64Elf(ntdll)) {
            throw new IOException("Wine runtime is missing a valid x86-64 lib/wine/x86_64-unix/ntdll.so");
        }
    }

    private static boolean isX86_64Elf(File file) {
        if (!file.isFile() || file.length() < 20) return false;
        try (InputStream input = new FileInputStream(file)) {
            byte[] header = new byte[20];
            int offset = 0;
            while (offset < header.length) {
                int count = input.read(header, offset, header.length - offset);
                if (count < 0) return false;
                offset += count;
            }
            int machine = (header[18] & 0xff) | ((header[19] & 0xff) << 8);
            return header[0] == 0x7f && header[1] == 'E' && header[2] == 'L' && header[3] == 'F'
                    && header[4] == 2 && header[5] == 1 && machine == 62;
        }
        catch (IOException exception) {
            return false;
        }
    }

    private static void requireDirectory(File root, String relativePath) throws IOException {
        File directory = new File(root, relativePath);
        if (!directory.isDirectory()) throw new IOException("Wine runtime is missing " + relativePath);
    }

    private static String toHex(byte[] bytes) {
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) result.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        return result.toString();
    }

    private static void deliver(Callback<WineInfo> callback, WineInfo wineInfo) {
        if (callback != null) callback.call(wineInfo);
    }
}
