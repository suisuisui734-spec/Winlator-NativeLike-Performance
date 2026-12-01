package com.winlator.core;

import android.content.Context;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Installs the Bionic runtime exclusively from archives embedded in the APK.
 * No network access or runtime download is performed by this class.
 */
public final class BionicRuntimeSetupManager {
    public interface ProgressCallback {
        void onProgress(String component, long completedBytes, long totalBytes);
    }

    public interface ResultCallback {
        void onComplete(boolean success, String message);
    }

    private interface ImportAction {
        void start(Uri uri, BionicRuntimeInstaller.ResultCallback callback);
    }

    private static final String TAG = "BionicRuntimeSetup";
    private static final String ASSET_DIRECTORY = "bionic-runtime/";
    private static final int BUFFER_SIZE = 64 * 1024;
    private static final long IMPORT_TIMEOUT_MINUTES = 120L;
    private static final long MAX_ASSET_BYTES = 2L * 1024L * 1024L * 1024L;

    private static final String PROTON_FILE = "DroidDeck-proton-11.0-14.1-arm64ec.wcp";
    private static final long PROTON_SIZE = 119463787L;
    private static final String PROTON_SHA256 =
            "c968d9c66c2923ad9761f6bfb754e02e1dfe188222777f807a7425607b2f2ea5";
    private static final String PROTON_VERSION_TOKEN = "11.0-14.1";

    private static final String FEXCORE_FILE = "FEXCore-2611-ae495b971.wcp";
    private static final long FEXCORE_SIZE = 1105496L;
    private static final String FEXCORE_SHA256 =
            "fecfa1e86341185a91d6830371fcbc9f512a40b0fff7f3d8ed1ff0d4d55485e1";

    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private BionicRuntimeSetupManager() {}

    /** Compatibility entry point retained for the Settings action; it is offline-only. */
    public static void setupRequiredComponentsAsync(
            Context context,
            ProgressCallback progressCallback,
            ResultCallback resultCallback) {
        setupBundledComponentsAsync(context, progressCallback, resultCallback);
    }

    public static boolean hasBundledPayloads(Context context) {
        if (context == null) return false;
        try {
            JSONObject manifest = readManifest(context);
            return findAsset(manifest, "bionic-imagefs") != null
                    && findAsset(manifest, "proton-arm64ec") != null
                    && findAsset(manifest, "fexcore-2611") != null;
        } catch (Exception e) {
            Log.w(TAG, "Embedded Bionic runtime manifest is unavailable", e);
            return false;
        }
    }

    /**
     * Copies and verifies APK assets, then imports them into app-private storage.
     * It is safe to call repeatedly; already-installed components are skipped.
     */
    public static void setupBundledComponentsAsync(
            Context context,
            ProgressCallback progressCallback,
            ResultCallback resultCallback) {
        if (context == null || resultCallback == null) return;
        final Context appContext = context.getApplicationContext();
        EXECUTOR.execute(() -> {
            try {
                JSONObject manifest = readManifest(appContext);
                if (!hasRequiredEntries(manifest))
                    throw new IOException("The APK does not contain all required Bionic runtime assets");

                installImageFsIfNeeded(appContext, manifest, progressCallback);
                installProtonIfNeeded(appContext, manifest, progressCallback);
                installFexCoreIfNeeded(appContext, manifest, progressCallback);

                postProgress(progressCallback, "Embedded Bionic runtime ready", 1L, 1L);
                postResult(resultCallback, true,
                        "Embedded Bionic ImageFS, Proton ARM64EC 11.0-14.1 and FEXCore 2611 are installed.");
            } catch (Exception e) {
                Log.e(TAG, "Embedded Bionic setup failed", e);
                postResult(resultCallback, false, errorMessage(e));
            }
        });
    }

    private static void installImageFsIfNeeded(
            Context context, JSONObject manifest, ProgressCallback progress) throws Exception {
        if (BionicRuntimeInstaller.isImageFsReady(context)) {
            postProgress(progress, "Bionic ImageFS already installed", 1L, 1L);
            return;
        }

        JSONObject entry = requireAsset(manifest, "bionic-imagefs");
        File archive = copyBundledAsset(context, entry, progress, "Bionic ImageFS");
        try {
            awaitImport((uri, callback) ->
                    BionicRuntimeInstaller.importImageFsAsync(context, uri, callback), archive);
        } finally {
            archive.delete();
        }
        if (!BionicRuntimeInstaller.isImageFsReady(context))
            throw new IOException("Embedded Bionic ImageFS did not pass its readiness check");
    }

    private static void installProtonIfNeeded(
            Context context, JSONObject manifest, ProgressCallback progress) throws Exception {
        if (containsVersion(BionicRuntimeInstaller.getInstalledProtonIds(context), PROTON_VERSION_TOKEN)) {
            postProgress(progress, "Proton ARM64EC already installed", 1L, 1L);
            return;
        }

        JSONObject entry = requireAsset(manifest, "proton-arm64ec");
        if (entry.optLong("size_bytes", -1L) != PROTON_SIZE
                || !PROTON_SHA256.equalsIgnoreCase(entry.optString("sha256", "")))
            throw new IOException("The Proton asset manifest does not match the pinned package digest");

        File archive = copyBundledAsset(context, entry, progress, "Proton ARM64EC 11.0-14.1");
        try {
            awaitImport((uri, callback) ->
                    BionicRuntimeInstaller.importProtonWcpAsync(context, uri, callback), archive);
        } finally {
            archive.delete();
        }
        if (!containsVersion(BionicRuntimeInstaller.getInstalledProtonIds(context), PROTON_VERSION_TOKEN))
            throw new IOException("Embedded Proton import completed but the runtime was not found");
    }

    private static void installFexCoreIfNeeded(
            Context context, JSONObject manifest, ProgressCallback progress) throws Exception {
        if (containsVersion(BionicRuntimeInstaller.getInstalledFexCoreVersions(context), "2611")) {
            postProgress(progress, "FEXCore 2611 already installed", 1L, 1L);
            return;
        }

        JSONObject entry = requireAsset(manifest, "fexcore-2611");
        if (entry.optLong("size_bytes", -1L) != FEXCORE_SIZE
                || !FEXCORE_SHA256.equalsIgnoreCase(entry.optString("sha256", "")))
            throw new IOException("The FEXCore asset manifest does not match the pinned package digest");

        File archive = copyBundledAsset(context, entry, progress, "FEXCore 2611");
        try {
            awaitImport((uri, callback) ->
                    BionicRuntimeInstaller.importFexCoreAsync(context, uri, "2611", callback), archive);
        } finally {
            archive.delete();
        }
        if (!containsVersion(BionicRuntimeInstaller.getInstalledFexCoreVersions(context), "2611"))
            throw new IOException("Embedded FEXCore import completed but version 2611 was not found");
    }

    private static JSONObject readManifest(Context context) throws Exception {
        try (InputStream input = context.getAssets().open(ASSET_DIRECTORY + "manifest.json")) {
            byte[] buffer = new byte[16 * 1024];
            StringBuilder json = new StringBuilder();
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (json.length() + count > 1024 * 1024)
                    throw new IOException("Embedded runtime manifest is too large");
                json.append(new String(buffer, 0, count, java.nio.charset.StandardCharsets.UTF_8));
            }
            return new JSONObject(json.toString());
        }
    }

    private static boolean hasRequiredEntries(JSONObject manifest) {
        try {
            return findAsset(manifest, "bionic-imagefs") != null
                    && findAsset(manifest, "proton-arm64ec") != null
                    && findAsset(manifest, "fexcore-2611") != null;
        } catch (Exception e) {
            return false;
        }
    }

    private static JSONObject requireAsset(JSONObject manifest, String id) throws IOException {
        try {
            JSONObject entry = findAsset(manifest, id);
            if (entry == null) throw new IOException("Missing embedded runtime asset: " + id);
            String file = entry.optString("file", "");
            long size = entry.optLong("size_bytes", -1L);
            String sha = entry.optString("sha256", "");
            if (file.isEmpty() || file.contains("/") || file.contains("\\")
                    || size <= 0L || size > MAX_ASSET_BYTES || !sha.matches("(?i)[0-9a-f]{64}"))
                throw new IOException("Invalid embedded asset manifest entry: " + id);
            return entry;
        } catch (IOException e) {
            throw e;
        } catch (Exception e) {
            throw new IOException("Unable to parse embedded asset metadata for " + id, e);
        }
    }

    private static JSONObject findAsset(JSONObject manifest, String id) throws Exception {
        JSONArray assets = manifest.optJSONArray("assets");
        if (assets == null) return null;
        for (int i = 0; i < assets.length(); i++) {
            JSONObject entry = assets.optJSONObject(i);
            if (entry != null && id.equals(entry.optString("id"))) return entry;
        }
        return null;
    }

    private static File copyBundledAsset(
            Context context, JSONObject entry, ProgressCallback progress, String label) throws Exception {
        String fileName = entry.getString("file");
        long expectedSize = entry.getLong("size_bytes");
        String expectedHash = entry.getString("sha256").toLowerCase(java.util.Locale.ROOT);
        File destination = new File(context.getCacheDir(), "embedded-" + fileName);
        File temporary = new File(context.getCacheDir(), "embedded-" + fileName + ".part");
        temporary.delete();

        try (InputStream input = new BufferedInputStream(
                     context.getAssets().open(ASSET_DIRECTORY + fileName), BUFFER_SIZE);
             FileOutputStream output = new FileOutputStream(temporary)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            long copied = 0L;
            int count;
            while ((count = input.read(buffer)) != -1) {
                copied += count;
                if (copied > expectedSize)
                    throw new IOException(label + " embedded asset exceeded its declared size");
                output.write(buffer, 0, count);
                postProgress(progress, "Copying " + label, copied, expectedSize);
            }
            output.flush();
            output.getFD().sync();
            if (copied != expectedSize)
                throw new IOException(label + " embedded asset size does not match its manifest");
        } catch (Exception e) {
            temporary.delete();
            throw e;
        }

        String actualHash = sha256(temporary);
        if (!expectedHash.equals(actualHash)) {
            temporary.delete();
            throw new IOException(label + " embedded asset SHA-256 verification failed");
        }
        if (destination.exists() && !destination.delete()) {
            temporary.delete();
            throw new IOException("Unable to replace temporary copy of " + label);
        }
        if (!temporary.renameTo(destination)) {
            temporary.delete();
            throw new IOException("Unable to stage embedded " + label);
        }
        return destination;
    }

    private static void awaitImport(ImportAction action, File archive) throws Exception {
        if (archive == null || !archive.isFile() || archive.length() == 0L)
            throw new IOException("Embedded runtime archive is missing or empty");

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

    private static boolean containsVersion(ArrayList<String> values, String token) {
        if (values == null) return false;
        for (String value : values) {
            if (value != null && value.toLowerCase(java.util.Locale.ROOT)
                    .contains(token.toLowerCase(java.util.Locale.ROOT))) return true;
        }
        return false;
    }

    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new BufferedInputStream(new FileInputStream(file), BUFFER_SIZE)) {
            byte[] buffer = new byte[BUFFER_SIZE];
            int count;
            while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest.digest())
            hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 0xff));
        return hex.toString();
    }

    private static void postProgress(
            ProgressCallback callback, String component, long completed, long total) {
        if (callback != null) MAIN.post(() -> callback.onProgress(component, completed, total));
    }

    private static void postResult(ResultCallback callback, boolean success, String message) {
        MAIN.post(() -> callback.onComplete(success, message));
    }

    private static String errorMessage(Exception exception) {
        return exception.getMessage() == null
                ? exception.getClass().getSimpleName() : exception.getMessage();
    }
}