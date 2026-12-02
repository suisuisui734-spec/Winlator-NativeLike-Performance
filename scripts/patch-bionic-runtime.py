#!/usr/bin/env python3
"""Patch Winlator Mali Bionic with a verified latest Proton ARM64EC downloader."""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1]).resolve()
JAVA = ROOT / "app/src/main/java/com/winlator/cmod"

def replace(path: str, old: str, new: str, label: str) -> None:
    file = JAVA / path
    text = file.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        if new in text:
            return
        raise SystemExit(f"ERROR {label}: expected source anchor not found")
    if count != 1:
        raise SystemExit(f"ERROR {label}: expected one anchor, found {count}")
    file.write_text(text.replace(old, new, 1), encoding="utf-8")

# Online Wine downloader: keep the existing community catalogs and add a
# separate GameNative latest-release feed for the Bionic-compatible WCP.XZ.
W = "contents/WineDownloader.java"
replace(W, 'import java.nio.charset.StandardCharsets;\n',
        'import java.nio.charset.StandardCharsets;\nimport java.security.MessageDigest;\nimport java.util.regex.Matcher;\nimport java.util.regex.Pattern;\n',
        "Downloader SHA imports")
replace(W, '    private static final String TAG = "WineDownloader";\n',
        '    private static final String TAG = "WineDownloader";\n    private static final String GAMENATIVE_ARM64EC_RELEASES = "https://api.github.com/repos/GameNative/proton-wine/releases/latest";\n',
        "Downloader latest release URL")
replace(W, '''        public String description;
        public String patternUrl;

        public CloudWineOption(String title, String targetVersionName, String runtimeUrl, String description) {
            this(title, targetVersionName, runtimeUrl, description, null);
        }

        public CloudWineOption(String title, String targetVersionName, String runtimeUrl, String description, String patternUrl) {
            this.title = title;
            this.targetVersionName = targetVersionName;
            this.runtimeUrl = runtimeUrl;
            this.description = description;
            this.patternUrl = patternUrl;
        }''',
'''        public String description;
        public String patternUrl;
        public String expectedSha256;

        public CloudWineOption(String title, String targetVersionName, String runtimeUrl, String description) {
            this(title, targetVersionName, runtimeUrl, description, null, null);
        }

        public CloudWineOption(String title, String targetVersionName, String runtimeUrl, String description, String patternUrl) {
            this(title, targetVersionName, runtimeUrl, description, patternUrl, null);
        }

        public CloudWineOption(String title, String targetVersionName, String runtimeUrl, String description, String patternUrl, String expectedSha256) {
            this.title = title;
            this.targetVersionName = targetVersionName;
            this.runtimeUrl = runtimeUrl;
            this.description = description;
            this.patternUrl = patternUrl;
            this.expectedSha256 = expectedSha256;
        }''',
        "Downloader model stores published digest")
replace(W, '''        return installed;
    }

    private static AlertDialog sActiveWelcomeDialog = null;''',
'''        installed.sort((left, right) -> {
            boolean leftArm64Ec = left.toLowerCase(Locale.US).startsWith("proton-") && left.toLowerCase(Locale.US).endsWith("-arm64ec");
            boolean rightArm64Ec = right.toLowerCase(Locale.US).startsWith("proton-") && right.toLowerCase(Locale.US).endsWith("-arm64ec");
            if (leftArm64Ec != rightArm64Ec) return leftArm64Ec ? -1 : 1;
            return compareRuntimeVersions(right, left);
        });
        return installed;
    }

    private static int compareRuntimeVersions(String left, String right) {
        Matcher a = Pattern.compile("(\\\\d+)").matcher(left);
        Matcher b = Pattern.compile("(\\\\d+)").matcher(right);
        while (a.find() && b.find()) {
            int x;
            int y;
            try { x = Integer.parseInt(a.group(1)); } catch (NumberFormatException e) { x = 0; }
            try { y = Integer.parseInt(b.group(1)); } catch (NumberFormatException e) { y = 0; }
            if (x != y) return Integer.compare(x, y);
        }
        return left.compareToIgnoreCase(right);
    }

    private static AlertDialog sActiveWelcomeDialog = null;''',
        "Installed runtime list prioritizes newest ARM64EC")
replace(W, '''            "🌐 Custom Catalog URL...",
            "📁 Installed on Device"''',
'''            "🌐 Custom Catalog URL...",
            "📁 Installed on Device",
            "⭐ GameNative Latest Proton ARM64EC"''',
        "Downloader adds GameNative latest feed")
replace(W, '''                } else if (position == 4) {
                    loaderHolder[0].run();
                }''',
'''                } else if (position == 4) {
                    loaderHolder[0].run();
                } else if (position == 5) {
                    activeCatalogUrl[0] = GAMENATIVE_ARM64EC_RELEASES;
                    loaderHolder[0].run();
                }''',
        "Downloader selects GameNative latest feed")
replace(W, '''                JSONArray array = new JSONArray(sb.toString());
                for (int i = 0; i < array.length(); i++) {''',
'''                String response = sb.toString();
                if (GAMENATIVE_ARM64EC_RELEASES.equals(repoUrl)) {
                    JSONObject release = new JSONObject(response);
                    JSONArray assets = release.optJSONArray("assets");
                    if (assets != null) {
                        for (int i = 0; i < assets.length(); i++) {
                            JSONObject asset = assets.optJSONObject(i);
                            if (asset == null) continue;
                            String assetName = asset.optString("name", "");
                            if (!assetName.startsWith("proton-wine-") || !assetName.endsWith("-arm64ec.wcp.xz")) continue;
                            String digest = asset.optString("digest", "");
                            if (!digest.matches("(?i)^sha256:[0-9a-f]{64}$")) continue;
                            String suffix = assetName.substring("proton-wine-".length(), assetName.length() - ".wcp.xz".length());
                            String runtimeId = "proton-" + suffix;
                            String downloadUrl = asset.optString("browser_download_url", "");
                            if (downloadUrl.isEmpty()) continue;
                            String releaseTag = release.optString("tag_name", "latest");
                            list.add(new CloudWineOption(
                                    "Proton " + suffix.replace("-arm64ec", "") + " ARM64EC",
                                    runtimeId,
                                    downloadUrl,
                                    "GameNative latest release • " + releaseTag + " • SHA-256 verified",
                                    null,
                                    digest.substring("sha256:".length())
                            ));
                        }
                    }
                    return list;
                }

                JSONArray array = new JSONArray(response);
                for (int i = 0; i < array.length(); i++) {''',
        "Downloader parses GitHub release and ARM64EC asset")

replace(W, '''                downloadFileWithDetailedProgress(urlStr, wcpFile, (progress, readBytes, totalBytes) -> {
                    activity.runOnUiThread(() -> {
                        pbDownload.setProgress(progress);
                        tvProgressPercent.setText(progress + "%");
                        String statusStr = String.format(Locale.US, "%.1f MB / %.1f MB", (readBytes / (1024.0 * 1024.0)), (totalBytes / (1024.0 * 1024.0)));
                        tvProgressStatus.setText("Downloading runtime: " + statusStr);
                    });
                });

                // Download container pattern if URL provided''',
'''                downloadFileWithDetailedProgress(urlStr, wcpFile, (progress, readBytes, totalBytes) -> {
                    activity.runOnUiThread(() -> {
                        pbDownload.setProgress(progress);
                        tvProgressPercent.setText(progress + "%");
                        String statusStr = String.format(Locale.US, "%.1f MB / %.1f MB", (readBytes / (1024.0 * 1024.0)), (totalBytes / (1024.0 * 1024.0)));
                        tvProgressStatus.setText("Downloading runtime: " + statusStr);
                    });
                });
                if (option.expectedSha256 != null && !option.expectedSha256.isEmpty()) {
                    String actual = sha256(wcpFile);
                    if (!actual.equalsIgnoreCase(option.expectedSha256))
                        throw new java.io.IOException("Proton SHA-256 mismatch; downloaded package rejected.");
                }

                // Download container pattern if URL provided''',
        "Downloader verifies SHA-256 before extraction")
replace(W, '''                File finalSavedPatternFile = patternFile;

                activity.runOnUiThread(() -> {''',
'''                File finalSavedPatternFile = patternFile;
                File stagingDir = new File(cacheDir, "runtime-staging-" + versionName + "-" + System.currentTimeMillis());
                File finalStagingDir = stagingDir;

                activity.runOnUiThread(() -> {''',
        "Downloader isolated staging directory")
replace(W, '                contentsManager.extraContentFile(Uri.fromFile(wcpFile), new ContentsManager.OnInstallFinishedCallback() {',
        '                contentsManager.extraContentFile(Uri.fromFile(wcpFile), finalStagingDir, versionName, new ContentsManager.OnInstallFinishedCallback() {',
        "Downloader installs using canonical Wine identifier and stage directory")
replace(W, '''                        if (finalSavedPatternFile != null) FileUtils.delete(finalSavedPatternFile);
                        activity.runOnUiThread(() -> {
                            llProgress.setVisibility(View.GONE);
                            AppUtils.showToast(activity, "Installation failed: " + reason);''',
'''                        if (finalSavedPatternFile != null) FileUtils.delete(finalSavedPatternFile);
                        FileUtils.delete(finalStagingDir);
                        activity.runOnUiThread(() -> {
                            llProgress.setVisibility(View.GONE);
                            AppUtils.showToast(activity, "Installation failed: " + reason);''',
        "Downloader clears failed staging directory")
replace(W, '                        contentsManager.finishInstallContent(profile, new ContentsManager.OnInstallFinishedCallback() {',
        '                        contentsManager.finishInstallContent(profile, finalStagingDir, new ContentsManager.OnInstallFinishedCallback() {',
        "Downloader finalizes its own staging directory")
replace(W, '''                                contentsManager.syncContents();
                                activity.runOnUiThread(() -> {''',
'''                                if (versionName.toLowerCase(Locale.US).endsWith("-arm64ec")) {
                                    File runtimeDir = profile.installedDirect
                                            ? new File(activity.getFilesDir(), "imagefs/opt/" + versionName)
                                            : ContentsManager.getInstallDir(activity, profile);
                                    File wineExecutable = new File(runtimeDir, "bin/wine");
                                    boolean hasPrefixPack = new File(runtimeDir, "prefixPack.txz").isFile()
                                            || new File(runtimeDir, "prefixPack.tzst").isFile()
                                            || new File(runtimeDir, "container_pattern.tzst").isFile();
                                    if (!wineExecutable.isFile() || !hasPrefixPack) {
                                        FileUtils.delete(runtimeDir);
                                        activity.runOnUiThread(() -> {
                                            llProgress.setVisibility(View.GONE);
                                            AppUtils.showToast(activity, "ARM64EC package incomplete: bin/wine or its matching prefix pack is missing.");
                                        });
                                        return;
                                    }
                                }

                                contentsManager.syncContents();
                                activity.runOnUiThread(() -> {''',
        "Downloader verifies installed Wine executable and its own prefix")
replace(W, '    private static void deleteWineVersion(Context context, String verName) {',
'''    private static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new java.io.FileInputStream(file)) {
            byte[] buffer = new byte[64 * 1024];
            int read;
            while ((read = input.read(buffer)) != -1) digest.update(buffer, 0, read);
        }
        StringBuilder result = new StringBuilder(64);
        for (byte b : digest.digest()) result.append(String.format(Locale.US, "%02x", b & 0xff));
        return result.toString();
    }

    private static void deleteWineVersion(Context context, String verName) {''',
        "Downloader SHA-256 implementation")


# ContentsManager must preserve the requested identifier in both direct /opt
# installs and manifest-based installs. Direct installs must not be moved twice.
C = "contents/ContentsManager.java"
replace(C,
'''    public void extraContentFile(Uri uri, OnInstallFinishedCallback callback) {
        extraContentFile(uri, getTmpDir(context), callback);
    }

    // Extracts into the given staging directory, so several packages can be installed at the same time.
    public void extraContentFile(Uri uri, File file, OnInstallFinishedCallback callback) {
        FileUtils.delete(file);''',
'''    public void extraContentFile(Uri uri, OnInstallFinishedCallback callback) {
        extraContentFile(uri, getTmpDir(context), null, callback);
    }

    // Extracts into the given staging directory, preserving a canonical runtime ID when supplied.
    public void extraContentFile(Uri uri, File file, OnInstallFinishedCallback callback) {
        extraContentFile(uri, file, null, callback);
    }

    public void extraContentFile(Uri uri, File file, String canonicalWineVersion, OnInstallFinishedCallback callback) {
        FileUtils.delete(file);''',
    "ContentsManager canonical install overload")
replace(C,
'''                String name = new File(uri.getPath()).getName().replace(".tzst", "").replace(".wcp", "").replace(".tar.xz", "");
                ContentProfile autoProfile = new ContentProfile();
                autoProfile.type = name.contains("proton") ? ContentProfile.ContentType.CONTENT_TYPE_PROTON : ContentProfile.ContentType.CONTENT_TYPE_WINE;
                autoProfile.verName = name;''',
'''                String name = canonicalWineVersion != null && !canonicalWineVersion.isEmpty()
                        ? canonicalWineVersion
                        : new File(uri.getPath()).getName().replace(".tzst", "").replace(".wcp", "").replace(".tar.xz", "");
                ContentProfile autoProfile = new ContentProfile();
                autoProfile.type = name.toLowerCase(java.util.Locale.US).contains("proton")
                        ? ContentProfile.ContentType.CONTENT_TYPE_PROTON : ContentProfile.ContentType.CONTENT_TYPE_WINE;
                autoProfile.verName = name;''',
    "ContentsManager names direct Proton installs correctly")
replace(C,
'''        ContentProfile profile = readProfile(proFile);
        if (profile == null) {
            callback.onFailed(InstallFailedReason.ERROR_BADPROFILE, null);
            return;
        }

        callback.onSucceed(profile);''',
'''        ContentProfile profile = readProfile(proFile);
        if (profile == null) {
            callback.onFailed(InstallFailedReason.ERROR_BADPROFILE, null);
            return;
        }
        if (canonicalWineVersion != null && !canonicalWineVersion.isEmpty()
                && canonicalWineVersion.toLowerCase(java.util.Locale.US).endsWith("-arm64ec")) {
            profile.type = ContentProfile.ContentType.CONTENT_TYPE_PROTON;
            profile.verName = canonicalWineVersion;
            if (profile.verCode <= 0) profile.verCode = 1;
        }

        callback.onSucceed(profile);''',
    "ContentsManager canonicalizes manifest Proton profile")
replace(C,
'''    public void finishInstallContent(ContentProfile profile, File stagingDir, OnInstallFinishedCallback callback) {
        File installPath = getInstallDir(context, profile);''',
'''    public void finishInstallContent(ContentProfile profile, File stagingDir, OnInstallFinishedCallback callback) {
        if (profile != null && profile.installedDirect) {
            callback.onSucceed(profile);
            return;
        }
        File installPath = getInstallDir(context, profile);''',
    "ContentsManager does not double-move a direct /opt install")


# ContainerManager makes a missing runtime/prefix reason visible to the editor.
M = "container/ContainerManager.java"
replace(M, '''    private final File homeDir;
    private final Context context;''',
'''    private final File homeDir;
    private final Context context;
    private volatile String lastCreateError = "";''',
    "ContainerManager stores the last creation error")
replace(M, '''    public ArrayList<Container> getContainers() {
        return containers;
    }
''',
'''    public ArrayList<Container> getContainers() {
        return containers;
    }

    public String getLastCreateError() {
        return lastCreateError;
    }
''',
    "ContainerManager exposes creation diagnostics")
replace(M,
'''    private Container createContainer(JSONObject data, ContentsManager contentsManager) {
        try {
            int id = getNextContainerId();''',
'''    private Container createContainer(JSONObject data, ContentsManager contentsManager) {
        lastCreateError = "";
        File containerDir = null;
        try {
            int id = getNextContainerId();''',
    "ContainerManager clears previous creation error")
replace(M,
'''            File containerDir = new File(homeDir, ImageFs.USER+"-"+id);
            if (!containerDir.exists() && !containerDir.mkdirs()) return null;

            Container container = new Container(id, this);''',
'''            containerDir = new File(homeDir, ImageFs.USER+ "-"+id);
            if (!containerDir.exists() && !containerDir.mkdirs()) {
                lastCreateError = "Unable to create the container directory. Check available storage.";
                return null;
            }

            Container container = new Container(id, this);''',
    "ContainerManager reports directory failure")
replace(M,
'''            container.setWineVersion(data.getString("wineVersion"));

            if (!extractContainerPatternFile(container, container.getWineVersion(), contentsManager, containerDir, null)) {
                FileUtils.delete(containerDir);
                return null;
            }''',
'''            container.setWineVersion(data.getString("wineVersion"));
            WineInfo selectedWine = WineInfo.fromIdentifier(context, contentsManager, container.getWineVersion());
            if (selectedWine.isArm64EC()) {
                File wineExecutable = new File(selectedWine.path, "bin/wine");
                boolean hasPrefixPack = new File(selectedWine.path, "prefixPack.txz").isFile()
                        || new File(selectedWine.path, "prefixPack.tzst").isFile()
                        || new File(selectedWine.path, "container_pattern.tzst").isFile();
                if (!wineExecutable.isFile() || !hasPrefixPack) {
                    lastCreateError = "The selected Proton ARM64EC runtime is incomplete. Reinstall it from Online Runtime Manager.";
                    FileUtils.delete(containerDir);
                    return null;
                }
            }

            if (!extractContainerPatternFile(container, container.getWineVersion(), contentsManager, containerDir, null)) {
                lastCreateError = "The selected Wine/Proton prefix pack could not be extracted.";
                FileUtils.delete(containerDir);
                return null;
            }''',
    "ContainerManager validates selected ARM64EC runtime and prefix")
replace(M,
'''            container.saveData();
            loadContainers();
            return container;
        } catch (JSONException e) {
            e.printStackTrace();
        }
        return null;''',
'''            container.saveData();
            loadContainers();
            return container;
        } catch (JSONException e) {
            lastCreateError = "Invalid container settings: " + e.getMessage();
            Log.e("ContainerManager", "Container creation failed", e);
        } catch (Exception e) {
            lastCreateError = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
            Log.e("ContainerManager", "Container creation failed", e);
        }
        if (containerDir != null && containerDir.exists()) FileUtils.delete(containerDir);
        if (lastCreateError.isEmpty()) lastCreateError = "Container creation failed. Check Wine runtime and storage.";
        return null;''',
    "ContainerManager reports all creation failures")


# Refresh the list when returning from the detail page. The editor creates its
# own ContainerManager, so the list fragment must reload persisted ImageFs data.
L = "ContainersFragment.java"
replace(L,
'''    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();''',
'''    @Override
    public void onResume() {
        super.onResume();
        if (getContext() != null && recyclerView != null && emptyTextView != null) {
            manager = new ContainerManager(getContext());
            loadContainersList();
        }
    }

    private void loadContainersList() {
        ArrayList<Container> containers = manager.getContainers();''',
    "ContainersFragment reloads containers on resume")
replace(L,
'''Would you like to download Proton 10 arm64ec (Recommended) now?''',
'''Would you like to download the latest Proton ARM64EC runtime now?''',
    "ContainersFragment offers latest ARM64EC Proton")

# The editor stays open on failure instead of returning to an empty container list.
D = "ContainerDetailFragment.java"
replace(D,
'''                    manager.createContainerAsync(data, contentsManager, (container) -> {
                        if (container != null) {
                            this.container = container;
                            container.putExtra("fullscreenMode", String.valueOf(fullscreenMode));
                            container.putExtra("screenAlignment", String.valueOf(screenAlignment));
                            container.saveData();
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();
                    });''',
'''                    manager.createContainerAsync(data, contentsManager, (container) -> {
                        preloaderDialog.close();
                        if (container == null) {
                            String reason = manager.getLastCreateError();
                            if (reason == null || reason.trim().isEmpty())
                                reason = "Container creation failed. Check the Proton runtime and prefix pack.";
                            Toast.makeText(context, reason, Toast.LENGTH_LONG).show();
                            return;
                        }
                        this.container = container;
                        container.putExtra("fullscreenMode", String.valueOf(fullscreenMode));
                        container.putExtra("screenAlignment", String.valueOf(screenAlignment));
                        container.saveData();
                        saveWineRegistryKeys(view);
                        getActivity().onBackPressed();
                    });''',
    "ContainerDetailFragment keeps editor open on failure")

# Keep the distributable identity owned by this project. The Bionic source
# reference may have its own upstream branding, but the standard APK must not.
G = ROOT / "app/build.gradle"
gradle = G.read_text(encoding="utf-8")
old_identity = '            applicationId "com.winlator.mali"\n            resValue "string", "app_name", "Winlator Mali"'
new_identity = '            applicationId "com.winlator.nativelikeperformance"\n            resValue "string", "app_name", "Winlator NativeLike Performance"'
if old_identity in gradle:
    if gradle.count(old_identity) != 1:
        raise SystemExit("ERROR app identity: expected exactly one standard Mali flavor block")
    G.write_text(gradle.replace(old_identity, new_identity, 1), encoding="utf-8")
elif new_identity not in gradle:
    raise SystemExit("ERROR app identity: expected standard flavor block not found")

print("Applied Bionic Proton ARM64EC runtime integration and project-owned app identity.")
