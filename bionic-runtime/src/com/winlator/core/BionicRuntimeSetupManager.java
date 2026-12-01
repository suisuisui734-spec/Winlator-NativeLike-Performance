package com.winlator.core;

import android.content.Context;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * First-run downloader for the experimental Bionic + Proton ARM64EC + FEXCore path.
 *
 * Large runtime payloads remain outside the APK. Proton/FEXCore are pinned by
 * byte size and SHA-256. The Bionic ImageFS publisher currently exposes no
 * verifiable digest, so it is accepted only after BionicRuntimeInstaller's
 * strict archive/path/layout checks complete.
 */
public final class BionicRuntimeSetupManager {
    public interface ProgressCallback {
        void onProgress(String component, long downloadedBytes, long totalBytes);
    }

    public interface ResultCallback {
        void onComplete(boolean success, String message);
    }

    private interface ImportAction {
        void start(Uri uri, BionicRuntimeInstaller.ResultCallback callback);
    }

    private static final String TAG = "BionicRuntimeSetup";
    private static final int BUFFER_SIZE = 64 * 1024;
    private static final long MAX_DOWNLOAD_BYTES = 4L * 1024L * 1024L * 1024L;
    private static final long IMPORT_TIMEOUT_MINUTES = 120L;

    private static final String[] IMAGEFS_URLS = {
            "https://downloads.gamenative.app/imagefs_bionic.txz",
            "https://pub-9fcd5294bd0d4b85a9d73615bf98f3b5.r2.dev/imagefs_bionic.txz"
    };
    private static final String IMAGEFS_FILE = "imagefs_bionic.txz";

    private static final String PROTON_URL =
            "https://github.com/The412Banner/winlator-contents/releases/download/"
            + "bionic-layers-20261129-v19/DroidDeck-proton-11.0-14.1-arm64ec.wcp";
    private static final String PROTON_FILE = "DroidDeck-proton-11.0-14.1-arm64ec.wcp";
    private static final long PROTON_SIZE = 119463787L;
    private static final String PROTON_SHA256 =
            "c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5";
    private static final String PROTON_VERSION_TOKEN = "11.0-14.1";

    private static final String FEXCORE_URL =
            "https://github.com/merkezekre2026/fexcore-wcp/releases/download/"
            + "fex-nightly-2611-ae495b971/FEXCore-2611-ae495b971.wcp";
    private static final String FEXCORE_FILE = "FEXCore-2611-ae495b971.wcp";
    private static final long FEXCORE_SIZE = 1105496L;
    private static final String FEXCORE_SHA256 =
            "fecfa1e86341185a91d6830371fcbc9f512a40b0fff7f3d8ed1ff0d4d55485e1";

    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private BionicRuntimeSetupManager() {}

    public static void setupRequiredComponentsAsync(
            Context context,
            ProgressCallback progressCallback,
            ResultCallback resultCallback) {
        if (context == null || resultCallback == null) return;
        final Context appContext = context.getApplicationContext();
        EXECUTOR.execute(() -> {
            try {
                installImageFsIfNeeded(appContext, progressCallback);
                installProtonIfNeeded(appContext, progressCallback);
                installFexCoreIfNeeded(appContext, progressCallback);
                postResult(resultCallback, true,
                        "Bionic ImageFS, Proton ARM64EC 11.0-14.1, and FEXCore 2611 are ready.");
            } catch (Exception e) {
                Log.e(TAG, "Automatic Bionic setup failed", e);
                postResult(resultCallback, false, errorMessage(e));
            }
        });
    }

    private static void installImageFsIfNeeded(Context context, ProgressCallback progress) throws Exception {
        if (BionicRuntimeInstaller.isImageFsReady(context)) {
            postProgress(progress, "Bionic ImageFS already installed", 1L, 1L);
            return;
        }

        File archive = new File(context.getCacheDir(), IMAGEFS_FILE);
        try {
            download(IMAGEFS_URLS, archive, 0L, null, "Bionic ImageFS", progress);
            awaitImport((uri, callback) -> BionicRuntimeInstaller.importImageFsAsync(context, uri, callback),
                    archive);
        } finally {
            archive.delete();
        }
        if (!BionicRuntimeInstaller.isImageFsReady(context))
            throw new IOException("Bionic ImageFS installation did not pass its readiness check");
    }

    private static void installProtonIfNeeded(Context context, ProgressCallback progress) throws Exception {
        if (containsVersion(BionicRuntimeInstaller.getInstalledProtonIds(context), PROTON_VERSION_TOKEN)) {
            postProgress(progress, "Proton ARM64EC already installed", 1L, 1L);
            return;
        }

        File archive = new File(context.getCacheDir(), PROTON_FILE);
        try {
            download(new String[]{PROTON_URL}, archive, PROTON_SIZE, PROTON_SHA256,
                    "Proton ARM64EC 11.0-14.1", progress);
            awaitImport((uri, callback) ->
                    BionicRuntimeInstaller.importProtonWcpAsync(context, uri, callback), archive);
        } finally {
            archive.delete();
        }
        if (!containsVersion(BionicRuntimeInstaller.getInstalledProtonIds(context), PROTON_VERSION_TOKEN))
            throw new IOException("Proton ARM64EC import completed but the installed runtime was not found");
    }

    private static void installFexCoreIfNeeded(Context context, ProgressCallback progress) throws Exception {
        if (containsVersion(BionicRuntimeInstaller.getInstalledFexCoreVersions(context), "2611")) {
            postProgress(progress, "FEXCore 2611 already installed", 1L, 1L);
            return;
        }

        File archive = new File(context.getCacheDir(), FEXCORE_FILE);
        try {
            download(new String[]{FEXCORE_URL}, archive, FEXCORE_SIZE, FEXCORE_SHA256,
                    "FEXCore 2611", progress);
            awaitImport((uri, callback) ->
                    BionicRuntimeInstaller.importFexCoreAsync(context, uri, "2611", callback), archive);
        } finally {
            archive.delete();
        }
        if (!containsVersion(BionicRuntimeInstaller.getInstalledFexCoreVersions(context), "2611"))
            throw new IOException("FEXCore import completed but version 2611 was not found");
    }

    private static boolean containsVersion(ArrayList<String> values, String token) {
        if (values == null) return false;
        for (String value : values) {
            if (value != null && value.toLowerCase().contains(token.toLowerCase())) return true;
        }
        return false;
    }

    private static void awaitImport(ImportAction action, File archive) throws Exception {
        if (archive == null || !archive.isFile() || archive.length() == 0L)
            throw new IOException("Downloaded runtime archive is missing or empty");

        CountDownLatch latch = new CountDownLatch(1);
        AtomicReference<Boolean> success = new AtomicReference<>(false);
        AtomicReference<String> message = new AtomicReference<>("Import did not return a result");
        action.start(Uri.fromFile(archive), (ok, detail) -> {
            success.set(ok);
            message.set(detail == null ? "" : detail);
            latch.countDown();
        });

        if (!latch.await(IMPORT_TIMEOUT_MINUTES, TimeUnit.MINUTES))
            throw new IOException("Timed out while installing " + archive.getName());
        if (!Boolean.TRUE.equals(success.get()))
            throw new IOException(message.get());
    }

    private static void download(
            String[] urls,
            File destination,
            long expectedSize,
            String expectedSha256,
            String component,
            ProgressCallback progress) throws Exception {
        if (urls == null || urls.length == 0) throw new IOException("No download source configured");
        File parent = destination.getParentFile();
        if (parent == null || (!parent.isDirectory() && !parent.mkdirs()))
            throw new IOException("Unable to prepare download directory");

        File part = new File(parent, destination.getName() + ".part");
        if (destination.exists() && destination.length() > 0L) {
            boolean sizeMatches = expectedSize <= 0L || destination.length() == expectedSize;
            boolean hashMatches = expectedSha256 == null
                    || expectedSha256.equalsIgnoreCase(sha256(destination));
            if (sizeMatches && hashMatches) {
                postProgress(progress, component + " download already cached", destination.length(),
                        expectedSize > 0L ? expectedSize : destination.length());
                return;
            }
            if (!destination.delete())
                throw new IOException("Unable to remove invalid cached " + component + " archive");
        }

        long resumeFrom = part.isFile() ? part.length() : 0L;
        if (expectedSize > 0L && resumeFrom > expectedSize) {
            part.delete();
            resumeFrom = 0L;
        }
        if (expectedSize > 0L && resumeFrom == expectedSize) {
            if (expectedSha256 == null || expectedSha256.equalsIgnoreCase(sha256(part))) {
                promoteDownload(part, destination, component);
                postProgress(progress, component + " download verified", resumeFrom, expectedSize);
                return;
            }
            part.delete();
            resumeFrom = 0L;
        }

        Exception lastError = null;
        for (String source : urls) {
            HttpURLConnection connection = null;
            try {
                URL sourceUrl = new URL(source);
                if (!"https".equalsIgnoreCase(sourceUrl.getProtocol()))
                    throw new IOException("Runtime downloads must use HTTPS");

                connection = (HttpURLConnection) sourceUrl.openConnection();
                connection.setConnectTimeout(25000);
                connection.setReadTimeout(300000);
                connection.setInstanceFollowRedirects(true);
                connection.setRequestProperty("User-Agent", "Winlator-NativeLike-Performance/1.0");
                connection.setRequestProperty("Accept", "application/octet-stream");
                if (resumeFrom > 0L) connection.setRequestProperty("Range", "bytes=" + resumeFrom + "-");

                int response = connection.getResponseCode();
                if (!"https".equalsIgnoreCase(connection.getURL().getProtocol()))
                    throw new IOException("Download redirected away from HTTPS");

                long appendOffset = resumeFrom;
                long totalBytes = expectedSize;
                if (response == HttpURLConnection.HTTP_PARTIAL) {
                    String contentRange = connection.getHeaderField("Content-Range");
                    java.util.regex.Matcher matcher = java.util.regex.Pattern
                            .compile("bytes ([0-9]+)-([0-9]+)/([0-9]+|\\*)")
                            .matcher(contentRange == null ? "" : contentRange);
                    if (!matcher.matches()) {
                        part.delete();
                        resumeFrom = 0L;
                        throw new IOException("Server returned an invalid Content-Range for " + component);
                    }
                    long rangeStart = Long.parseLong(matcher.group(1));
                    long rangeEnd = Long.parseLong(matcher.group(2));
                    if (rangeStart != resumeFrom || rangeEnd < rangeStart) {
                        part.delete();
                        resumeFrom = 0L;
                        throw new IOException("Server resumed " + component + " at an unexpected byte offset");
                    }
                    if (!"*".equals(matcher.group(3))) {
                        long advertisedTotal = Long.parseLong(matcher.group(3));
                        if (expectedSize > 0L && advertisedTotal != expectedSize) {
                            part.delete();
                            resumeFrom = 0L;
                            throw new IOException("Resumed " + component + " size differs from the pinned size");
                        }
                        totalBytes = advertisedTotal;
                    }
                } else if (response == HttpURLConnection.HTTP_OK) {
                    // The host ignored Range (some mirrors/CDNs do this): safely restart from byte zero.
                    appendOffset = 0L;
                    resumeFrom = 0L;
                    if (part.exists() && !part.delete())
                        throw new IOException("Unable to restart incomplete " + component + " download");
                } else {
                    throw new IOException("HTTP " + response + " while downloading " + component);
                }

                long contentLength = connection.getContentLengthLong();
                if (appendOffset == 0L && expectedSize > 0L && contentLength > 0L
                        && contentLength != expectedSize)
                    throw new IOException("Published size does not match the pinned " + component + " package");
                long maxBytes = expectedSize > 0L ? expectedSize : MAX_DOWNLOAD_BYTES;
                long received = appendOffset;
                try (InputStream input = new BufferedInputStream(connection.getInputStream(), BUFFER_SIZE);
                     FileOutputStream fileOutput = new FileOutputStream(part, appendOffset > 0L);
                     BufferedOutputStream output = new BufferedOutputStream(fileOutput, BUFFER_SIZE)) {
                    byte[] buffer = new byte[BUFFER_SIZE];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        received += count;
                        if (received > maxBytes)
                            throw new IOException(component + " download exceeded its size limit");
                        output.write(buffer, 0, count);
                        postProgress(progress, component, received,
                                totalBytes > 0L ? totalBytes : contentLength);
                    }
                    output.flush();
                    fileOutput.getFD().sync();
                }

                if (received == 0L) throw new IOException(component + " download was empty");
                if (expectedSize > 0L && received != expectedSize) {
                    resumeFrom = received;
                    throw new IOException("Download interrupted; " + component + " can resume from byte " + received);
                }
                if (totalBytes > 0L && received != totalBytes) {
                    resumeFrom = received;
                    throw new IOException("Download interrupted; " + component + " can resume from byte " + received);
                }
                if (expectedSha256 != null && !expectedSha256.equalsIgnoreCase(sha256(part))) {
                    part.delete();
                    resumeFrom = 0L;
                    throw new IOException("SHA-256 verification failed for " + component);
                }

                promoteDownload(part, destination, component);
                postProgress(progress, component + " download verified", received,
                        totalBytes > 0L ? totalBytes : received);
                return;
            } catch (Exception e) {
                lastError = e;
                Log.w(TAG, "Download source failed for " + component + ": " + source, e);
                // Keep a valid partial file so a later attempt can resume it. A bad digest
                // or invalid range was explicitly deleted above.
                if (part.isFile()) resumeFrom = part.length();
            } finally {
                if (connection != null) connection.disconnect();
            }
        }
        if (lastError != null) throw lastError;
        throw new IOException("Unable to download " + component);
    }

    private static void promoteDownload(File part, File destination, String component) throws IOException {
        if (destination.exists() && !destination.delete())
            throw new IOException("Unable to replace cached " + component + " archive");
        if (!part.renameTo(destination)) {
            copy(part, destination);
            if (destination.length() != part.length()) {
                destination.delete();
                throw new IOException("Unable to promote downloaded " + component + " archive");
            }
            part.delete();
        }
    }

    private static void copy(File source, File destination) throws IOException {
        try (InputStream input = new FileInputStream(source);
             FileOutputStream output = new FileOutputStream(destination)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            output.getFD().sync();
        }
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new BufferedInputStream(new FileInputStream(file), BUFFER_SIZE)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int count;
            while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest.digest()) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
        return hex.toString();
    }

    private static void postProgress(ProgressCallback callback, String component, long downloaded, long total) {
        if (callback != null) MAIN.post(() -> callback.onProgress(component, downloaded, total));
    }

    private static void postResult(ResultCallback callback, boolean success, String message) {
        MAIN.post(() -> callback.onComplete(success, message));
    }

    private static String errorMessage(Exception exception) {
        return exception.getMessage() == null
                ? exception.getClass().getSimpleName() : exception.getMessage();
    }
}