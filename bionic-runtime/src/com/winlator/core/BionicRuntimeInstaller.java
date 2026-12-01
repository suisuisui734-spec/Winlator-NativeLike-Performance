package com.winlator.core;

import android.content.Context;
import android.net.Uri;
import android.util.Log;

import org.apache.commons.compress.archivers.tar.TarArchiveEntry;
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream;
import org.apache.commons.compress.compressors.xz.XZCompressorInputStream;
import org.apache.commons.compress.compressors.zstandard.ZstdCompressorInputStream;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Locale;
import java.util.concurrent.Executors;

public final class BionicRuntimeInstaller {
    public interface ResultCallback {
        void onComplete(boolean success, String result);
    }

    public static final String IMAGEFS_DIR = "bionic-imagefs";
    public static final String FEXCORE_DEFAULT_VERSION = "2611";
    private static final int BUFFER_SIZE = 64 * 1024;
    private static final long MAX_ARCHIVE_BYTES = 12L * 1024L * 1024L * 1024L;

    private BionicRuntimeInstaller() {}

    public static File getImageFsDir(Context context) {
        return new File(context.getFilesDir(), IMAGEFS_DIR);
    }

    public static boolean isImageFsReady(Context context) {
        File root = getImageFsDir(context);
        File marker = new File(root, ".winlator/.variant");
        return root.isDirectory() && marker.isFile()
                && "bionic".equals(FileUtils.readString(marker).trim())
                && new File(root, "usr/bin").isDirectory()
                && new File(root, "usr/lib").isDirectory();
    }

    public static void importImageFsAsync(Context context, Uri uri, ResultCallback callback) {
        Executors.newSingleThreadExecutor().execute(() -> {
            File archive = null;
            File staging = new File(context.getCacheDir(), "bionic-imagefs-import");
            try {
                archive = copyUri(context, uri, "bionic-imagefs");
                FileUtils.delete(staging);
                if (!extractSafe(detectType(archive), archive, staging))
                    throw new IOException("ImageFS archive could not be extracted");
                File usr = new File(staging, "usr");
                File bin = new File(usr, "bin");
                File lib = new File(usr, "lib");
                if (!bin.isDirectory() || !lib.isDirectory())
                    throw new IOException("Not a Bionic ImageFS: usr/bin or usr/lib is missing");
                if (firstExisting(new File(lib, "libX11.so"), new File(lib, "libXau.so"),
                        new File(lib, "libvulkan.so"), new File(lib, "libc.so")) == null)
                    throw new IOException("ImageFS is missing expected Bionic userland libraries");

                File metadata = new File(staging, ".winlator");
                if (!metadata.mkdirs() && !metadata.isDirectory())
                    throw new IOException("Unable to create ImageFS metadata directory");
                if (!FileUtils.writeString(new File(metadata, ".variant"), "bionic")
                        || !FileUtils.writeString(new File(metadata, ".rfs_version"), "1")
                        || !FileUtils.writeString(new File(metadata, ".sha256"), sha256(archive)))
                    throw new IOException("Unable to write Bionic ImageFS validation markers");
                new File(staging, "home").mkdirs();
                new File(staging, "tmp").mkdirs();
                new File(staging, "var/tmp").mkdirs();
                FileUtils.chmod(new File(staging, "tmp"), 0771);
                FileUtils.chmod(new File(staging, "var/tmp"), 0771);

                File destination = getImageFsDir(context);
                if (hasContainerDirectories(new File(destination, "home")))
                    throw new IOException("Bionic ImageFS already contains containers; migrate them before replacing it");
                File backup = new File(context.getFilesDir(), "bionic-imagefs-import-backup");
                FileUtils.delete(backup);
                if (destination.exists() && !destination.renameTo(backup))
                    throw new IOException("Unable to safely back up the previous Bionic ImageFS");
                boolean installed = staging.renameTo(destination) || copyDirectory(staging, destination);
                if (!installed) {
                    FileUtils.delete(destination);
                    if (backup.exists() && !backup.renameTo(destination))
                        throw new IOException("Install failed and previous ImageFS backup could not be restored");
                    throw new IOException("Unable to install Bionic ImageFS; previous version restored");
                }
                FileUtils.delete(backup);
                callback.onComplete(true, "Bionic ImageFS imported");
            } catch (Exception e) {
                Log.e("BionicRuntimeInstaller", "ImageFS import failed", e);
                callback.onComplete(false, message(e));
            } finally {
                if (archive != null) archive.delete();
                FileUtils.delete(staging);
            }
        });
    }

    public static void importProtonWcpAsync(Context context, Uri uri, ResultCallback callback) {
        Executors.newSingleThreadExecutor().execute(() -> {
            File archive = null;
            File staging = new File(context.getCacheDir(), "arm64ec-proton-import");
            try {
                if (!isImageFsReady(context)) throw new IOException("Import a Bionic ImageFS first");
                archive = copyUri(context, uri, "proton-arm64ec");
                if (detectType(archive) != TarCompressorUtils.Type.ZSTD)
                    throw new IOException("Proton .wcp must be a Zstandard-compressed TAR archive");
                FileUtils.delete(staging);
                if (!extractSafe(TarCompressorUtils.Type.ZSTD, archive, staging))
                    throw new IOException("Proton .wcp extraction failed");

                File profileFile = new File(staging, "profile.json");
                if (!profileFile.isFile()) throw new IOException("WCP profile.json is missing");
                JSONObject profile = new JSONObject(FileUtils.readString(profileFile));
                String type = profile.optString("type", "");
                String versionName = profile.optString("versionName", "").trim();
                if (!"proton".equalsIgnoreCase(type)) throw new IOException("Package profile type is not Proton");
                if (!versionName.toLowerCase(Locale.ROOT).contains("arm64ec"))
                    throw new IOException("This Proton package is not marked ARM64EC");

                JSONObject proton = profile.optJSONObject("proton");
                if (proton == null) throw new IOException("Proton profile section is missing");
                String binPath = safeRelativePath(proton.optString("binPath", "bin"));
                String libPath = safeRelativePath(proton.optString("libPath", "lib"));
                String prefixPack = safeRelativePath(proton.optString("prefixPack", "prefixPack.txz"));
                File runtimeWine = new File(new File(staging, binPath), "wine");
                File runtimeLib = new File(staging, libPath);
                if (!isAarch64Elf(runtimeWine)) throw new IOException("bin/wine is not a native AArch64 ELF executable");
                if (!new File(runtimeLib, "wine/aarch64-unix/ntdll.so").isFile())
                    throw new IOException("ARM64EC ntdll.so is missing");
                if (!new File(runtimeLib, "wine/aarch64-windows").isDirectory())
                    throw new IOException("ARM64 Windows DLL directory is missing");
                if (!new File(staging, prefixPack).isFile()) throw new IOException("Proton prefixPack is missing");

                String runtimeId = "proton-" + safeId(versionName);
                File installedRoot = new File(getImageFsDir(context), "opt/installed-wine");
                File destination = new File(installedRoot, runtimeId);
                if (destination.exists()) throw new IOException("This Proton runtime is already installed");
                if (!installedRoot.isDirectory() && !installedRoot.mkdirs())
                    throw new IOException("Unable to create runtime store");
                JSONObject installManifest = new JSONObject();
                installManifest.put("id", runtimeId);
                installManifest.put("type", "Proton");
                installManifest.put("versionName", versionName);
                installManifest.put("architecture", "arm64ec");
                installManifest.put("sha256", sha256(archive));
                installManifest.put("sourceFormat", "wcp");
                if (!FileUtils.writeString(new File(staging, ".winlator-runtime.json"), installManifest.toString()))
                    throw new IOException("Unable to write Proton runtime manifest");
                boolean installed = staging.renameTo(destination) || copyDirectory(staging, destination);
                if (!installed) {
                    FileUtils.delete(destination);
                    throw new IOException("Unable to install Proton runtime");
                }
                callback.onComplete(true, runtimeId);
            } catch (Exception e) {
                Log.e("BionicRuntimeInstaller", "Proton import failed", e);
                callback.onComplete(false, message(e));
            } finally {
                if (archive != null) archive.delete();
                FileUtils.delete(staging);
            }
        });
    }

    public static void importFexCoreAsync(Context context, Uri uri, String version, ResultCallback callback) {
        Executors.newSingleThreadExecutor().execute(() -> {
            File archive = null;
            File staging = new File(context.getCacheDir(), "fexcore-import");
            try {
                if (!isImageFsReady(context)) throw new IOException("Import a Bionic ImageFS first");
                String safeVersion = safeId(version);
                if (!safeVersion.matches("[0-9]{4}"))
                    throw new IOException("FEXCore version must be four digits, for example 2611");
                archive = copyUri(context, uri, "fexcore-" + safeVersion);
                // FEXCore WCP releases are XZ-compressed TAR archives. Keep accepting
                // Zstandard packages too, because other compatible Winlator feeds use it.
                TarCompressorUtils.Type archiveType = detectType(archive);
                FileUtils.delete(staging);
                if (!extractSafe(archiveType, archive, staging))
                    throw new IOException("FEXCore extraction failed (expected XZ or Zstandard TAR)");
                File profileFile = findNamedFile(staging, "profile.json");
                if (profileFile == null) throw new IOException("FEXCore package is missing profile.json");
                JSONObject profile = new JSONObject(FileUtils.readString(profileFile));
                if (!"FEXCore".equalsIgnoreCase(profile.optString("type")))
                    throw new IOException("Package profile type is not FEXCore");
                String profileVersion = profile.optString("versionName", profile.optString("verName", profile.optString("version", "")));
                java.util.regex.Matcher versionMatcher = java.util.regex.Pattern.compile("26[0-9]{2}(?:\\.[0-9]+)?").matcher(profileVersion);
                if (!versionMatcher.find() || !versionMatcher.group().startsWith(safeVersion))
                    throw new IOException("FEXCore package version does not match the selected 2611 component");
                String installVersion = versionMatcher.group();
                if (!installVersion.matches("[0-9]{4}(?:\\.[0-9]+)?"))
                    throw new IOException("FEXCore profile has an invalid version string");

                File wow64Dll = findNamedFile(staging, "libwow64fex.dll");
                File arm64ecDll = findNamedFile(staging, "libarm64ecfex.dll");
                if (wow64Dll == null || arm64ecDll == null || wow64Dll.length() == 0 || arm64ecDll.length() == 0)
                    throw new IOException("FEXCore package must contain both libwow64fex.dll and libarm64ecfex.dll");

                File destination = new File(new File(getImageFsDir(context), "opt/fexcore"), installVersion);
                if (destination.exists()) throw new IOException("FEXCore " + installVersion + " is already installed");
                if (!destination.getParentFile().isDirectory() && !destination.getParentFile().mkdirs())
                    throw new IOException("Unable to create FEXCore store");
                if (!destination.mkdirs()) throw new IOException("Unable to create FEXCore version directory");
                if (!copyFile(wow64Dll, new File(destination, "libwow64fex.dll"))
                        || !copyFile(arm64ecDll, new File(destination, "libarm64ecfex.dll"))) {
                    FileUtils.delete(destination);
                    throw new IOException("Unable to stage FEXCore DLLs");
                }
                JSONObject metadata = new JSONObject();
                metadata.put("version", installVersion);
                metadata.put("profileVersion", profileVersion);
                metadata.put("sha256", sha256(archive));
                if (!FileUtils.writeString(new File(destination, ".winlator-fexcore.json"), metadata.toString())) {
                    FileUtils.delete(destination);
                    throw new IOException("Unable to write FEXCore import manifest");
                }
                callback.onComplete(true, "FEXCore " + installVersion + " imported");
            } catch (Exception e) {
                Log.e("BionicRuntimeInstaller", "FEXCore import failed", e);
                callback.onComplete(false, message(e));
            } finally {
                if (archive != null) archive.delete();
                FileUtils.delete(staging);
            }
        });
    }

    public static ArrayList<String> getInstalledProtonIds(Context context) {
        ArrayList<String> result = new ArrayList<>();
        File directory = new File(getImageFsDir(context), "opt/installed-wine");
        File[] files = directory.listFiles();
        if (files != null) for (File file : files) {
            File manifest = new File(file, ".winlator-runtime.json");
            if (!file.isDirectory() || !manifest.isFile()) continue;
            try {
                JSONObject data = new JSONObject(FileUtils.readString(manifest));
                if ("arm64ec".equalsIgnoreCase(data.optString("architecture")))
                    result.add(data.optString("id", file.getName()));
            } catch (Exception ignored) {}
        }
        result.sort((left, right) -> compareVersionIds(right, left));
        return result;
    }

    private static int compareVersionIds(String left, String right) {
        String[] a = left.split("[^0-9]+");
        String[] b = right.split("[^0-9]+");
        int length = Math.max(a.length, b.length);
        for (int i = 0; i < length; i++) {
            long av = i < a.length && !a[i].isEmpty() ? Long.parseLong(a[i]) : 0;
            long bv = i < b.length && !b[i].isEmpty() ? Long.parseLong(b[i]) : 0;
            if (av != bv) return Long.compare(av, bv);
        }
        return left.compareToIgnoreCase(right);
    }

    public static ArrayList<String> getInstalledFexCoreVersions(Context context) {
        ArrayList<String> result = new ArrayList<>();
        File directory = new File(getImageFsDir(context), "opt/fexcore");
        File[] files = directory.listFiles();
        if (files != null) for (File file : files) {
            if (file.isDirectory() && new File(file, ".winlator-fexcore.json").isFile())
                result.add(file.getName());
        }
        result.sort(Comparator.reverseOrder());
        return result;
    }

    public static File getRuntimeDir(Context context, String runtimeId) {
        if (runtimeId == null || !runtimeId.matches("proton-[a-zA-Z0-9._-]*arm64ec")) return null;
        return new File(new File(getImageFsDir(context), "opt/installed-wine"), runtimeId);
    }

    public static File getRuntimeWine(Context context, String runtimeId) {
        File dir = getRuntimeDir(context, runtimeId);
        if (dir == null) return null;
        try {
            JSONObject p = new JSONObject(FileUtils.readString(new File(dir, "profile.json"))).getJSONObject("proton");
            return new File(new File(dir, safeRelativePath(p.optString("binPath", "bin"))), "wine");
        } catch (Exception e) { return null; }
    }

    public static File getRuntimeUnixLibDir(Context context, String runtimeId) {
        File dir = getRuntimeDir(context, runtimeId);
        if (dir == null) return null;
        try {
            JSONObject p = new JSONObject(FileUtils.readString(new File(dir, "profile.json"))).getJSONObject("proton");
            return new File(new File(dir, safeRelativePath(p.optString("libPath", "lib"))), "wine/aarch64-unix");
        } catch (Exception e) { return null; }
    }

    public static boolean extractPrefixPack(Context context, String runtimeId, File containerDir) {
        File dir = getRuntimeDir(context, runtimeId);
        if (dir == null) return false;
        File staging = null;
        try {
            staging = new File(context.getCacheDir(), "prefix-" + safeId(runtimeId));
            JSONObject p = new JSONObject(FileUtils.readString(new File(dir, "profile.json"))).getJSONObject("proton");
            File pack = new File(dir, safeRelativePath(p.optString("prefixPack", "prefixPack.txz")));
            FileUtils.delete(staging);
            if (!extractSafe(TarCompressorUtils.Type.XZ, pack, staging)) return false;
            File source = findPrefixRoot(staging);
            File destination = new File(containerDir, ".wine");
            if (source == null) return false;

            // Keep Winlator's own WFM/WinHandler binaries from the app's container pattern.
            File preserve = new File(context.getCacheDir(), "bionic-prefix-preserve");
            FileUtils.delete(preserve);
            String[] appFiles = {
                    "drive_c/windows/winhandler.exe",
                    "drive_c/windows/wfm.exe"
            };
            for (String relative : appFiles) {
                File oldFile = new File(destination, relative);
                if (oldFile.isFile()) copyFile(oldFile, new File(preserve, relative));
            }

            FileUtils.delete(destination);
            if (!copyDirectory(source, destination)) {
                FileUtils.delete(destination);
                return false;
            }
            for (String relative : appFiles) {
                File saved = new File(preserve, relative);
                File target = new File(destination, relative);
                if (saved.isFile() && !target.isFile()) copyFile(saved, target);
            }
            FileUtils.delete(preserve);
            return new File(destination, "drive_c/windows").isDirectory()
                    && new File(destination, "drive_c/windows/winhandler.exe").isFile()
                    && new File(destination, "drive_c/windows/wfm.exe").isFile();
        } catch (Exception e) {
            Log.e("BionicRuntimeInstaller", "Prefix import failed", e);
            return false;
        } finally {
            if (staging != null) FileUtils.delete(staging);
        }
    }

    public static boolean stageFexCore(Context context, String version, File containerRoot) {
        File source = new File(new File(getImageFsDir(context), "opt/fexcore"), version);
        if (!new File(source, ".winlator-fexcore.json").isFile()) return false;
        File target = new File(containerRoot, ".wine/drive_c/windows/system32");
        if (!target.isDirectory() && !target.mkdirs()) return false;
        File marker = new File(target, ".winlator-fexcore-" + version);
        if (marker.isFile() && new File(target, "libwow64fex.dll").isFile()) return true;
        return copyFile(new File(source, "libwow64fex.dll"), new File(target, "libwow64fex.dll"))
                && copyFile(new File(source, "libarm64ecfex.dll"), new File(target, "libarm64ecfex.dll"))
                && FileUtils.writeString(marker, "installed");
    }

    private static File copyUri(Context context, Uri uri, String prefix) throws IOException {
        if (uri == null) throw new IOException("No archive was supplied");
        File destination = new File(context.getCacheDir(), prefix + "-" + System.nanoTime() + ".archive");
        InputStream source = null;
        try {
            if ("file".equalsIgnoreCase(uri.getScheme())) {
                File localFile = new File(uri.getPath());
                String cacheRoot = context.getCacheDir().getCanonicalPath() + File.separator;
                String localPath = localFile.getCanonicalPath();
                if (!localPath.startsWith(cacheRoot) || !localFile.isFile())
                    throw new IOException("Local archive URI must point to an app-private cache file");
                source = new BufferedInputStream(new FileInputStream(localFile), BUFFER_SIZE);
            } else {
                source = context.getContentResolver().openInputStream(uri);
            }

            if (source == null) throw new IOException("Unable to open selected file");
            try (InputStream input = source;
                 OutputStream output = new BufferedOutputStream(new FileOutputStream(destination), BUFFER_SIZE)) {
                byte[] buffer = new byte[BUFFER_SIZE];
                int count;
                long total = 0;
                while ((count = input.read(buffer)) >= 0) {
                    total += count;
                    if (total > MAX_ARCHIVE_BYTES) throw new IOException("Archive exceeds 12 GiB safety limit");
                    output.write(buffer, 0, count);
                }
            }
        } catch (IOException e) {
            destination.delete();
            throw e;
        } catch (RuntimeException e) {
            destination.delete();
            throw new IOException("Unable to read selected archive", e);
        }
        return destination;
    }

    private static TarCompressorUtils.Type detectType(File file) throws IOException {
        try (InputStream in = new FileInputStream(file)) {
            byte[] b = new byte[6];
            int n = in.read(b);
            if (n >= 4 && (b[0] & 0xff) == 0x28 && (b[1] & 0xff) == 0xb5
                    && (b[2] & 0xff) == 0x2f && (b[3] & 0xff) == 0xfd)
                return TarCompressorUtils.Type.ZSTD;
            if (n >= 6 && (b[0] & 0xff) == 0xfd && b[1] == 0x37 && b[2] == 0x7a
                    && b[3] == 0x58 && b[4] == 0x5a && b[5] == 0)
                return TarCompressorUtils.Type.XZ;
        }
        throw new IOException("Unsupported archive; expected XZ or Zstandard TAR");
    }

    private static boolean extractSafe(TarCompressorUtils.Type type, File archive, File destination) {
        if (archive == null || !archive.isFile()) return false;
        if (!destination.mkdirs() && !destination.isDirectory()) return false;
        try (InputStream raw = new BufferedInputStream(new FileInputStream(archive), BUFFER_SIZE);
             InputStream compressed = type == TarCompressorUtils.Type.ZSTD
                     ? new ZstdCompressorInputStream(raw) : new XZCompressorInputStream(raw);
             TarArchiveInputStream tar = new TarArchiveInputStream(compressed)) {
            String root = destination.getCanonicalPath();
            String prefix = root.endsWith(File.separator) ? root : root + File.separator;
            TarArchiveEntry entry;
            long expandedBytes = 0;
            int countEntries = 0;
            while ((entry = tar.getNextTarEntry()) != null) {
                if (++countEntries > 500000) throw new IOException("Archive contains too many entries");
                File output = new File(destination, entry.getName());
                String canonical = output.getCanonicalPath();
                if (!canonical.equals(root) && !canonical.startsWith(prefix))
                    throw new IOException("Archive contains an unsafe path");
                if (entry.isSymbolicLink()) {
                    File target = new File(output.getParentFile(), entry.getLinkName());
                    String targetCanonical = target.getCanonicalPath();
                    if (!targetCanonical.equals(root) && !targetCanonical.startsWith(prefix))
                        throw new IOException("Archive contains an unsafe symbolic link");
                    File parent = output.getParentFile();
                    if (parent != null) parent.mkdirs();
                    FileUtils.symlink(entry.getLinkName(), output.getAbsolutePath());
                    continue;
                }
                if (entry.isLink()) throw new IOException("Hard links are not accepted in runtime archives");
                if (entry.isDirectory()) {
                    if (!output.isDirectory() && !output.mkdirs())
                        throw new IOException("Unable to create archive directory");
                    continue;
                }
                File parent = output.getParentFile();
                if (parent != null && !parent.isDirectory() && !parent.mkdirs())
                    throw new IOException("Unable to create archive parent directory");
                try (OutputStream out = new BufferedOutputStream(new FileOutputStream(output), BUFFER_SIZE)) {
                    byte[] buffer = new byte[BUFFER_SIZE];
                    int n;
                    while ((n = tar.read(buffer)) >= 0) {
                        expandedBytes += n;
                        if (expandedBytes > MAX_ARCHIVE_BYTES) throw new IOException("Expanded archive exceeds 12 GiB safety limit");
                        out.write(buffer, 0, n);
                    }
                }
                FileUtils.chmod(output, 0771);
            }
            return true;
        } catch (Exception e) {
            Log.e("BionicRuntimeInstaller", "Safe extraction failed", e);
            FileUtils.delete(destination);
            return false;
        }
    }

    private static boolean isAarch64Elf(File file) {
        if (file == null || !file.isFile()) return false;
        try (InputStream input = new FileInputStream(file)) {
            byte[] h = new byte[20];
            int offset = 0;
            while (offset < h.length) {
                int n = input.read(h, offset, h.length - offset);
                if (n < 0) return false;
                offset += n;
            }
            return h[0] == 0x7f && h[1] == 'E' && h[2] == 'L' && h[3] == 'F'
                    && h[4] == 2 && h[5] == 1 && (h[18] & 0xff) == 0xb7 && h[19] == 0;
        } catch (IOException e) { return false; }
    }

    private static File findNamedFile(File root, String name) {
        File[] children = root.listFiles();
        if (children == null) return null;
        for (File child : children) {
            if (child.isFile() && child.getName().equalsIgnoreCase(name)) return child;
            if (child.isDirectory()) {
                File found = findNamedFile(child, name);
                if (found != null) return found;
            }
        }
        return null;
    }

    private static File findPrefixRoot(File staging) {
        File direct = new File(staging, ".wine");
        if (new File(direct, "drive_c/windows").isDirectory()) return direct;
        if (new File(staging, "drive_c/windows").isDirectory()) return staging;
        File[] children = staging.listFiles();
        if (children != null) for (File child : children) {
            File candidate = new File(child, ".wine");
            if (new File(candidate, "drive_c/windows").isDirectory()) return candidate;
            if (new File(child, "drive_c/windows").isDirectory()) return child;
        }
        return null;
    }

    private static boolean copyFile(File source, File destination) {
        if (source == null || !source.isFile()) return false;
        File parent = destination.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) return false;
        try (InputStream in = new BufferedInputStream(new FileInputStream(source), BUFFER_SIZE);
             OutputStream out = new BufferedOutputStream(new FileOutputStream(destination), BUFFER_SIZE)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int n;
            while ((n = in.read(buffer)) >= 0) out.write(buffer, 0, n);
            FileUtils.chmod(destination, 0771);
            return destination.isFile() && destination.length() == source.length();
        } catch (IOException e) {
            return false;
        }
    }

    private static boolean copyDirectory(File source, File destination) {
        if (!source.isDirectory()) return false;
        if (!destination.isDirectory() && !destination.mkdirs()) return false;
        return copyDirectoryContents(source, destination);
    }

    private static boolean copyDirectoryContents(File source, File destination) {
        File[] files = source.listFiles();
        if (files == null) return false;
        for (File file : files) {
            if (file.getName().equals(".winlator-fexcore.json")) continue;
            File target = new File(destination, file.getName());
            if (FileUtils.isSymlink(file)) {
                FileUtils.symlink(FileUtils.readSymlink(file), target.getAbsolutePath());
            } else if (file.isDirectory()) {
                if (!copyDirectory(file, target)) return false;
            } else {
                try (InputStream in = new BufferedInputStream(new FileInputStream(file), BUFFER_SIZE);
                     OutputStream out = new BufferedOutputStream(new FileOutputStream(target), BUFFER_SIZE)) {
                    byte[] buffer = new byte[BUFFER_SIZE];
                    int n;
                    while ((n = in.read(buffer)) >= 0) out.write(buffer, 0, n);
                } catch (IOException e) { return false; }
                FileUtils.chmod(target, 0771);
            }
        }
        return true;
    }

    private static File firstExisting(File... candidates) {
        for (File file : candidates) if (file.isFile()) return file;
        return null;
    }

    private static boolean hasContainerDirectories(File home) {
        File[] files = home.listFiles();
        if (files == null) return false;
        for (File file : files) if (file.isDirectory() && file.getName().startsWith("xuser-")) return true;
        return false;
    }

    private static String safeRelativePath(String value) throws IOException {
        if (value == null || value.trim().isEmpty()) throw new IOException("Required package path is empty");
        String path = value.replace('\\', '/').trim();
        while (path.startsWith("./")) path = path.substring(2);
        if (path.startsWith("/") || path.equals("..") || path.contains("../") || path.contains("/.."))
            throw new IOException("Package contains an unsafe path");
        return path;
    }

    private static String safeId(String value) throws IOException {
        if (value == null) throw new IOException("Package version is missing");
        String result = value.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9._-]", "-");
        if (result.isEmpty() || result.contains("..")) throw new IOException("Invalid package identifier");
        return result;
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream in = new BufferedInputStream(new FileInputStream(file), BUFFER_SIZE)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int n;
            while ((n = in.read(buffer)) >= 0) digest.update(buffer, 0, n);
        }
        StringBuilder result = new StringBuilder();
        for (byte b : digest.digest()) result.append(String.format(Locale.ROOT, "%02x", b));
        return result.toString();
    }

    private static String message(Exception e) {
        return e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
    }
}
