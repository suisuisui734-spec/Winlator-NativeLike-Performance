package com.winlator.core;

import android.app.Activity;
import android.net.Uri;
import android.view.View;

import com.winlator.R;
import com.winlator.contentdialog.ContentDialog;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.URL;
import java.net.URLDecoder;
import java.net.URLEncoder;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * Online catalogue for compatible x86-64 Wine/Proton runtimes.
 *
 * The catalogue is maintained separately from the APK. Packages are downloaded
 * from GitHub Releases, their published SHA-256 digest is checked, and then
 * they pass through Winlator's existing Wine extraction/version-probe/prefix
 * generation flow. A runtime gets a stable per-package identifier so two
 * packages reporting the same Wine version do not overwrite each other.
 */
public final class OnlineWineRuntimeManager {
    private static final String CATALOG_URL =
            "https://raw.githubusercontent.com/The412Banner/winlator-contents/main/contents.json";
    private static final String CATALOG_SOURCE = "The412Banner / Winlator Contents";
    private static final long MAX_CATALOG_BYTES = 2L * 1024L * 1024L;

    private OnlineWineRuntimeManager() {}

    public static void show(Activity activity, Callback<WineInfo> callback) {
        if (activity == null || activity.isFinishing()) return;

        HttpUtils.download(CATALOG_URL, body -> {
            ArrayList<RuntimePackage> packages = parseCatalog(body);
            activity.runOnUiThread(() -> {
                if (activity.isFinishing()) return;
                if (body == null || packages.isEmpty()) {
                    showMessage(activity, "Online runtime catalogue",
                            "The online catalogue could not be loaded or contains no supported x86-64 Wine/Proton packages. Check the internet connection and try again.");
                    return;
                }

                String[] labels = new String[packages.size()];
                for (int i = 0; i < packages.size(); i++) {
                    RuntimePackage item = packages.get(i);
                    labels[i] = item.displayName + "  ·  " + item.fileName;
                }

                ContentDialog.showSelectionList(activity,
                        "Online Wine / Proton runtimes (" + packages.size() + ")",
                        labels, false, selected -> {
                            if (selected == null || selected.isEmpty()) return;
                            RuntimePackage item = packages.get(selected.get(0));
                            confirmInstall(activity, item, callback);
                        });
            });
        });
    }

    private static ArrayList<RuntimePackage> parseCatalog(String body) {
        ArrayList<RuntimePackage> packages = new ArrayList<>();
        if (body == null || body.length() > MAX_CATALOG_BYTES) return packages;

        try {
            JSONArray entries = new JSONArray(body);
            Set<String> ids = new HashSet<>();
            for (int i = 0; i < entries.length(); i++) {
                JSONObject entry = entries.optJSONObject(i);
                if (entry == null) continue;

                String type = entry.optString("type", "").trim();
                if (!"Wine".equalsIgnoreCase(type) && !"Proton".equalsIgnoreCase(type)) continue;

                String versionName = entry.optString("verName", "").trim();
                String remoteUrl = entry.optString("remoteUrl", "").trim();
                String lower = versionName.toLowerCase(Locale.ROOT);
                String lowerUrl = remoteUrl.toLowerCase(Locale.ROOT);

                // This app uses the official Winlator RootFS and runs Linux
                // x86-64 Wine through Box64. Do not mix in ARM64EC/FEX packages
                // or packages published specifically for Winlator-Bionic.
                boolean x86_64 = lower.contains("x86_64")
                        || lower.contains("x86-64")
                        || lower.contains("_ref");
                boolean bionicPackage = lower.contains("bionic")
                        || lowerUrl.contains("/bionic-layers-")
                        || lowerUrl.contains("/box64-bionic/")
                        || lowerUrl.contains("/bionic/");
                if (!x86_64 || bionicPackage || lower.contains("arm64ec")
                        || lower.contains("arm64") || lower.contains("aarch64")) {
                    continue;
                }

                if (!isSupportedReleaseUrl(remoteUrl)) continue;
                String fileName = getLastPathSegment(remoteUrl);
                if (!fileName.toLowerCase(Locale.ROOT).endsWith(".wcp")) continue;

                String runtimeKey = makeRuntimeKey(type + "-" + versionName);
                if (runtimeKey.isEmpty() || !ids.add(runtimeKey)) continue;

                RuntimePackage item = new RuntimePackage();
                item.type = type;
                item.versionName = versionName;
                item.displayName = type + " · " + versionName;
                item.remoteUrl = remoteUrl;
                item.fileName = fileName;
                item.runtimeKey = runtimeKey;
                packages.add(item);
            }

            Collections.sort(packages, Comparator.comparing(item -> item.displayName.toLowerCase(Locale.ROOT)));
        }
        catch (Exception ignored) {
            packages.clear();
        }
        return packages;
    }

    private static boolean isSupportedReleaseUrl(String value) {
        try {
            URL url = new URL(value);
            String path = url.getPath();
            return "https".equalsIgnoreCase(url.getProtocol())
                    && "github.com".equalsIgnoreCase(url.getHost())
                    && path.contains("/releases/download/");
        }
        catch (Exception e) {
            return false;
        }
    }

    private static String getLastPathSegment(String value) {
        try {
            String path = new URL(value).getPath();
            int slash = path.lastIndexOf('/');
            return slash >= 0 ? URLDecoder.decode(path.substring(slash + 1), "UTF-8") : "";
        }
        catch (Exception e) {
            return "";
        }
    }

    private static String makeRuntimeKey(String value) {
        String result = ("community-" + value).toLowerCase(Locale.ROOT)
                .replaceAll("[^a-z0-9._-]", "-")
                .replaceAll("-{2,}", "-");
        while (result.startsWith("-")) result = result.substring(1);
        while (result.endsWith("-")) result = result.substring(0, result.length() - 1);
        if (result.length() > 72) result = result.substring(0, 72);
        return result;
    }

    private static void confirmInstall(Activity activity, RuntimePackage item, Callback<WineInfo> callback) {
        ContentDialog dialog = new ContentDialog(activity);
        dialog.setTitle("Install online runtime");
        dialog.setMessage(item.displayName + "\n\n"
                + "Source: " + CATALOG_SOURCE + "\n"
                + "Package: " + item.fileName + "\n\n"
                + "Only x86-64 Linux Wine/Proton packages are listed. The package will be checked against the SHA-256 digest published by its GitHub release, then tested through Box64 before it can be installed as a container runtime.");
        dialog.setOnConfirmCallback(() -> fetchPublishedDigest(activity, item, digest -> {
            if (digest == null || digest.isEmpty()) {
                activity.runOnUiThread(() -> showMessage(activity, "Runtime verification failed",
                        "GitHub did not provide a SHA-256 digest for this package. It was not installed."));
                return;
            }
            activity.runOnUiThread(() -> downloadAndProbe(activity, item, digest, callback));
        }));
        dialog.show();
    }

    private static void fetchPublishedDigest(Activity activity, RuntimePackage item, Callback<String> callback) {
        try {
            URL downloadUrl = new URL(item.remoteUrl);
            String[] parts = downloadUrl.getPath().split("/");
            int downloadIndex = -1;
            for (int i = 0; i < parts.length; i++) {
                if ("download".equals(parts[i])) {
                    downloadIndex = i;
                    break;
                }
            }
            if (downloadIndex < 4 || parts.length < downloadIndex + 3) {
                callback.call(null);
                return;
            }

            String owner = URLDecoder.decode(parts[1], "UTF-8");
            String repository = URLDecoder.decode(parts[2], "UTF-8");
            StringBuilder tag = new StringBuilder();
            for (int i = downloadIndex + 1; i < parts.length - 1; i++) {
                if (tag.length() > 0) tag.append('/');
                tag.append(URLDecoder.decode(parts[i], "UTF-8"));
            }
            String encodedTag = URLEncoder.encode(tag.toString(), "UTF-8").replace("+", "%20");
            String apiUrl = "https://api.github.com/repos/" + owner + "/" + repository
                    + "/releases/tags/" + encodedTag;

            final String expectedTag = tag.toString();
            HttpUtils.download(apiUrl, body -> {
                String digest = findAssetSha256(body, item.fileName);
                if (digest != null) {
                    callback.call(digest);
                    return;
                }

                // GitHub's release-by-tag route can be awkward for tags that
                // contain '/'. Fall back to the release list and match the
                // exact tag and asset name rather than accepting an unverified
                // download.
                String releasesUrl = "https://api.github.com/repos/" + owner + "/" + repository
                        + "/releases?per_page=100";
                HttpUtils.download(releasesUrl, releasesBody -> {
                    String fallbackDigest = findAssetSha256ForTag(releasesBody, expectedTag, item.fileName);
                    callback.call(fallbackDigest);
                });
            });
        }
        catch (Exception e) {
            callback.call(null);
        }
    }

    private static String findAssetSha256(String body, String assetName) {
        try {
            JSONObject release = new JSONObject(body);
            return findDigestInAssets(release.optJSONArray("assets"), assetName);
        }
        catch (Exception ignored) {
            return null;
        }
    }

    private static String findAssetSha256ForTag(String body, String tagName, String assetName) {
        try {
            JSONArray releases = new JSONArray(body);
            for (int i = 0; i < releases.length(); i++) {
                JSONObject release = releases.optJSONObject(i);
                if (release == null || !tagName.equals(release.optString("tag_name", ""))) continue;
                return findDigestInAssets(release.optJSONArray("assets"), assetName);
            }
        }
        catch (Exception ignored) {}
        return null;
    }

    private static String findDigestInAssets(JSONArray assets, String assetName) {
        if (assets == null) return null;
        for (int i = 0; i < assets.length(); i++) {
            JSONObject asset = assets.optJSONObject(i);
            if (asset == null || !assetName.equals(asset.optString("name", ""))) continue;
            String value = asset.optString("digest", "").toLowerCase(Locale.ROOT);
            if (value.startsWith("sha256:")) {
                String digest = value.substring("sha256:".length());
                return digest.matches("[0-9a-f]{64}") ? digest : null;
            }
            return null;
        }
        return null;
    }

    private static void downloadAndProbe(Activity activity, RuntimePackage item, String expectedSha256,
                                         Callback<WineInfo> callback) {
        File packageFile = new File(activity.getCacheDir(), "online-runtime-" + item.runtimeKey + ".wcp");
        FileUtils.delete(packageFile);

        HttpUtils.download(activity, item.remoteUrl, packageFile, success -> {
            if (!success || !packageFile.isFile()) {
                FileUtils.delete(packageFile);
                showMessage(activity, "Runtime download failed", "The selected runtime package could not be downloaded.");
                return;
            }

            String actualSha256 = sha256(packageFile);
            if (actualSha256 == null || !expectedSha256.equals(actualSha256)) {
                FileUtils.delete(packageFile);
                showMessage(activity, "Runtime verification failed",
                        "The downloaded package SHA-256 does not match the GitHub release. The package was discarded.");
                return;
            }

            WineInstaller.extractWineFileForInstallAsync(activity, Uri.fromFile(packageFile), wineDir -> {
                FileUtils.delete(packageFile);
                if (wineDir == null) {
                    showMessage(activity, "Runtime extraction failed",
                            "The downloaded .wcp package is not a supported XZ/Zstandard Wine runtime archive.");
                    return;
                }

                WineInstaller.findWineVersionAsync(activity, wineDir, detected -> {
                    if (detected == null) {
                        FileUtils.delete(wineDir);
                        showMessage(activity, "Runtime is not compatible",
                                "Box64 could not start this package's Wine executable. It will not be added to the container runtime list.");
                        return;
                    }

                    WineInfo onlineRuntime = new WineInfo(detected.version, detected.subversion,
                            detected.path, item.runtimeKey, item.displayName);
                    activity.runOnUiThread(() -> {
                        if (!activity.isFinishing() && callback != null) callback.call(onlineRuntime);
                    });
                });
            });
        });
    }

    private static String sha256(File file) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (BufferedInputStream input = new BufferedInputStream(new FileInputStream(file))) {
                byte[] buffer = new byte[64 * 1024];
                int count;
                while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
            }
            StringBuilder result = new StringBuilder(64);
            for (byte value : digest.digest()) result.append(String.format(Locale.ROOT, "%02x", value & 0xff));
            return result.toString();
        }
        catch (Exception e) {
            return null;
        }
    }

    private static void showMessage(Activity activity, String title, String message) {
        if (activity == null) return;
        activity.runOnUiThread(() -> {
            if (activity.isFinishing()) return;
            ContentDialog dialog = new ContentDialog(activity);
            dialog.setTitle(title);
            dialog.setMessage(message);
            dialog.findViewById(R.id.BTCancel).setVisibility(View.GONE);
            dialog.show();
        });
    }

    private static final class RuntimePackage {
        String type;
        String versionName;
        String displayName;
        String remoteUrl;
        String fileName;
        String runtimeKey;
    }
}
