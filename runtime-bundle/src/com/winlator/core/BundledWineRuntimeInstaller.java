package com.winlator.core;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.util.Log;

import com.winlator.MainActivity;
import com.winlator.XServerDisplayActivity;
import com.winlator.xenvironment.RootFS;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Installs the Wine 11 archive shipped in app assets and delegates prefix creation
 * to Winlator's existing XServerDisplayActivity -> WineInstaller lifecycle.
 *
 * The installer intentionally does nothing while the manifest says that no
 * runtime payload is included. Never ship a "ready" manifest with a placeholder
 * checksum.
 */
public final class BundledWineRuntimeInstaller {
    private static final String TAG = "BundledWine11";
    private static final String MANIFEST_ASSET = "runtime/wine11/manifest.json";
    private static final String ASSET_PREFIX = "runtime/wine11/";
    private static final String PREFERENCES = "bundled_runtime";
    private static final String STATE_KEY = "wine11_state";
    private static final String HASH_KEY = "wine11_manifest_sha256";
    private static final String STATE_STAGING = "staging";
    private static final String STATE_PREFIX_PENDING = "prefix_pending";
    private static final String STATE_DONE = "done";
    private static final String STATE_FAILED = "failed";
    private static final AtomicBoolean RUNNING = new AtomicBoolean(false);

    private BundledWineRuntimeInstaller() {}

    /** Called after RootFS has been installed or when an existing RootFS is ready. */
    public static void installIfAvailable(final MainActivity activity) {
        if (activity == null || activity.isFinishing()) return;

        final RootFS rootFS = RootFS.find(activity);
        if (!rootFS.isValid()) return;

        final JSONObject manifest = readManifest(activity);
        if (!isReadyManifest(manifest)) {
            Log.i(TAG, "Bundled Wine 11 payload is not present; keeping upstream Wine.");
            return;
        }

        final String assetPath = manifest.optString("archive", "");
        final String expectedSha256 = manifest.optString("sha256", "").toLowerCase();
        final String runtimeVersion = manifest.optString("runtime_version", "11.0");

        final SharedPreferences preferences = activity.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE);
        final String state = preferences.getString(STATE_KEY, "");
        final String previousHash = preferences.getString(HASH_KEY, "");

        if (hasInstalledWineVersion(activity, runtimeVersion)) {
            preferences.edit().putString(STATE_KEY, STATE_DONE).putString(HASH_KEY, expectedSha256).apply();
            return;
        }

        // WineInstaller restarts the app after prefix creation. On that restart,
        // verify that both the runtime directory and its versioned pattern exist.
        if (STATE_PREFIX_PENDING.equals(state)) {
            preferences.edit().putString(STATE_KEY, STATE_FAILED).apply();
            FileUtils.delete(new File(rootFS.getInstalledWineDir(), ".wine11-staging"));
            Log.w(TAG, "Wine 11 prefix generation did not produce an installed runtime; fallback remains active.");
            return;
        }
        if (STATE_FAILED.equals(state) && expectedSha256.equals(previousHash)) return;
        if (!RUNNING.compareAndSet(false, true)) return;

        preferences.edit()
                .putString(STATE_KEY, STATE_STAGING)
                .putString(HASH_KEY, expectedSha256)
                .commit();

        Thread worker = new Thread(() -> {
            File installedWineDir = rootFS.getInstalledWineDir();
            File stagingDir = new File(installedWineDir, ".wine11-staging");
            File archiveFile = new File(activity.getCacheDir(), "wine11-runtime.tzst");

            try {
                FileUtils.delete(stagingDir);
                if (!stagingDir.mkdirs()) throw new IllegalStateException("Unable to create Wine 11 staging directory");

                if (!copyAssetAndVerify(activity, assetPath, archiveFile, expectedSha256)) {
                    throw new IllegalStateException("Wine 11 archive missing or SHA-256 mismatch");
                }

                boolean extracted = TarCompressorUtils.extract(TarCompressorUtils.Type.ZSTD, archiveFile, stagingDir);
                FileUtils.delete(archiveFile);
                if (!extracted) throw new IllegalStateException("Unable to extract Wine 11 archive");

                // Reuse Winlator's own version detection and execution environment.
                WineInstaller.findWineVersionAsync(activity, stagingDir, wineInfo -> {
                    if (!isTargetWineVersion(wineInfo, runtimeVersion)) {
                        FileUtils.delete(stagingDir);
                        preferences.edit().putString(STATE_KEY, STATE_FAILED).apply();
                        Log.e(TAG, "Bundled runtime did not identify itself as Wine 11.");
                        RUNNING.set(false);
                        return;
                    }

                    preferences.edit()
                            .putString(STATE_KEY, STATE_PREFIX_PENDING)
                            .putString(HASH_KEY, expectedSha256)
                            .commit();

                    activity.runOnUiThread(() -> {
                        try {
                            if (activity.isFinishing()) {
                                preferences.edit().putString(STATE_KEY, STATE_STAGING).apply();
                                FileUtils.delete(stagingDir);
                                return;
                            }
                            Intent intent = new Intent(activity, XServerDisplayActivity.class);
                            intent.putExtra("generate_wineprefix", true);
                            intent.putExtra("wine_info", wineInfo);
                            activity.startActivity(intent);
                        }
                        catch (RuntimeException exception) {
                            preferences.edit().putString(STATE_KEY, STATE_FAILED).apply();
                            FileUtils.delete(stagingDir);
                            Log.e(TAG, "Unable to start Winlator Wine prefix generation", exception);
                        }
                        finally {
                            RUNNING.set(false);
                        }
                    });
                });
            }
            catch (Exception exception) {
                FileUtils.delete(archiveFile);
                FileUtils.delete(stagingDir);
                preferences.edit().putString(STATE_KEY, STATE_FAILED).apply();
                Log.e(TAG, "Bundled Wine 11 installation failed; upstream Wine remains available.", exception);
                RUNNING.set(false);
            }
        }, "Wine11BundleInstaller");
        worker.start();
    }

    private static JSONObject readManifest(Context context) {
        try (InputStream input = context.getAssets().open(MANIFEST_ASSET);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            return new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
        }
        catch (Exception exception) {
            return null;
        }
    }

    private static boolean isReadyManifest(JSONObject manifest) {
        if (manifest == null) return false;
        String state = manifest.optString("bundle_state", "");
        String asset = manifest.optString("archive", "");
        String hash = manifest.optString("sha256", "");
        String compression = manifest.optString("compression", "");
        String hostAbi = manifest.optString("host_abi", "");
        String deviceAbi = manifest.optString("device_abi", "");
        String executionLayer = manifest.optString("execution_layer", "");
        String runtimeVersion = manifest.optString("runtime_version", "");
        org.json.JSONArray guests = manifest.optJSONArray("guest_architectures");
        boolean hasX86_64 = false;
        boolean hasI386 = false;
        boolean hasArm64ec = false;
        if (guests != null) {
            for (int i = 0; i < guests.length(); i++) {
                String guest = guests.optString(i, "");
                if ("x86_64".equals(guest)) hasX86_64 = true;
                else if ("i386".equals(guest)) hasI386 = true;
                else if ("arm64ec".equalsIgnoreCase(guest)) hasArm64ec = true;
            }
        }
        return "ready".equals(state)
                && "zstd".equalsIgnoreCase(compression)
                && asset.startsWith(ASSET_PREFIX)
                && asset.endsWith(".tzst")
                && !asset.contains("..")
                && hash.matches("(?i)[0-9a-f]{64}")
                && "x86_64-linux-gnu".equals(hostAbi)
                && "arm64-v8a".equals(deviceAbi)
                && "box64".equalsIgnoreCase(executionLayer)
                && "11.0".equals(runtimeVersion)
                && hasX86_64 && hasI386 && !hasArm64ec;
    }

    private static boolean copyAssetAndVerify(Context context, String assetPath, File destination, String expectedHash) {
        File parent = destination.getParentFile();
        if (parent == null || (!parent.isDirectory() && !parent.mkdirs())) return false;
        File temporary = new File(parent, destination.getName() + ".staging");
        FileUtils.delete(temporary);

        try (InputStream input = context.getAssets().open(assetPath);
             FileOutputStream output = new FileOutputStream(temporary)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) {
                digest.update(buffer, 0, count);
                output.write(buffer, 0, count);
            }
            output.getFD().sync();

            String actualHash = toHex(digest.digest());
            if (!actualHash.equalsIgnoreCase(expectedHash)) {
                FileUtils.delete(temporary);
                return false;
            }

            FileUtils.delete(destination);
            if (!temporary.renameTo(destination)) {
                FileUtils.delete(temporary);
                return false;
            }
            return true;
        }
        catch (Exception exception) {
            FileUtils.delete(temporary);
            Log.e(TAG, "Unable to stage bundled Wine 11 asset", exception);
            return false;
        }
    }

    private static String toHex(byte[] bytes) {
        StringBuilder result = new StringBuilder(bytes.length * 2);
        for (byte value : bytes) result.append(String.format("%02x", value & 0xff));
        return result.toString();
    }

    private static boolean isTargetWineVersion(WineInfo wineInfo, String runtimeVersion) {
        return wineInfo != null
                && wineInfo != WineInfo.MAIN_WINE_INFO
                && runtimeVersion != null
                && runtimeVersion.equals(wineInfo.fullVersion());
    }

    private static boolean hasInstalledWineVersion(Context context, String runtimeVersion) {
        RootFS rootFS = RootFS.find(context);
        File installedWineDir = rootFS.getInstalledWineDir();
        ArrayList<WineInfo> wineInfos = WineInstaller.getInstalledWineInfos(context);
        for (WineInfo wineInfo : wineInfos) {
            if (!isTargetWineVersion(wineInfo, runtimeVersion)) continue;
            File runtimeDir = new File(installedWineDir, wineInfo.identifier());
            File patternFile = new File(installedWineDir, "container-pattern-" + wineInfo.fullVersion() + ".tzst");
            if (runtimeDir.isDirectory() && patternFile.isFile()) return true;
        }
        return false;
    }
}
