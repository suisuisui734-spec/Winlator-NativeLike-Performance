#!/usr/bin/env python3
"""Adapt the Pipetto Bionic CMod source for NativeLike Performance."""
from pathlib import Path
import re
import sys

ROOT = Path(sys.argv[1]).resolve()
JAVA = ROOT / "app/src/main/java/com/winlator/cmod"
RES = ROOT / "app/src/main/res"

def read(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"ERROR: missing upstream source: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")

def write(path: Path, value: str) -> None:
    path.write_text(value, encoding="utf-8")

def replace_once(path: Path, old: str, new: str, label: str) -> None:
    value = read(path)
    count = value.count(old)
    if count == 0:
        if new in value:
            return
        raise SystemExit(f"ERROR {label}: expected source anchor not found")
    if count != 1:
        raise SystemExit(f"ERROR {label}: expected one anchor, found {count}")
    write(path, value.replace(old, new, 1))

# Application identity belongs to this project. Keep the upstream Java package
# namespace intact, but use a unique installed package ID and project label.
gradle = ROOT / "app/build.gradle"
value = read(gradle)
value = re.sub(
    r'applicationId\s+["\']com\.winlator\.cmod["\']',
    'applicationId "com.winlator.nativelikeperformance"',
    value,
    count=1,
)
if 'applicationId "com.winlator.nativelikeperformance"' not in value:
    raise SystemExit("ERROR app identity: Gradle applicationId not updated")
# The old build task embedded Proton 9.0 ARM64EC and x86_64 into the APK.
# Retain the Bionic ImageFs download/checksum task, and install Proton on demand.
start = value.find('tasks.register("downloadProton")')
if start >= 0:
    marker = 'tasks.register("prepareKotlinBuildScriptModel"){}'
    end = value.find(marker, start)
    if end < 0:
        raise SystemExit("ERROR Gradle: could not locate end of bundled Proton task")
    after = end + len(marker)
    android = value.find("\nandroid {", after)
    if android < 0:
        raise SystemExit("ERROR Gradle: android block not found after Proton task")
    value = value[:start] + marker + "\npreBuild.dependsOn(downloadImageFS)\n" + value[android:]
elif "downloadProton" in value or "proton-9.0-arm64ec" in value:
    raise SystemExit("ERROR Gradle: legacy bundled Proton 9.0 task remains")
else:
    if "preBuild.dependsOn(downloadImageFS)" not in value:
        marker = 'tasks.register("prepareKotlinBuildScriptModel"){}'
        if marker not in value:
            raise SystemExit("ERROR Gradle: prepareKotlinBuildScriptModel anchor missing")
        value = value.replace(marker, marker + "\npreBuild.dependsOn(downloadImageFS)", 1)
write(gradle, value)

manifest = ROOT / "app/src/main/AndroidManifest.xml"
replace_once(
    manifest,
    'android:label="Winlator CMOD"',
    'android:label="@string/app_name"',
    "launcher label",
)
strings = RES / "values/strings.xml"
value = read(strings)
old_label = '<string name="app_name">Winlator</string>'
new_label = '<string name="app_name">Winlator NativeLike Performance</string>'
if old_label in value:
    value = value.replace(old_label, new_label, 1)
elif new_label not in value:
    raise SystemExit("ERROR app label: app_name string anchor missing")
if 'name="download_latest_proton_arm64ec"' not in value:
    value = value.replace(
        new_label,
        new_label + '\n    <string name="download_latest_proton_arm64ec">Download Latest Proton ARM64EC</string>'
        + '\n    <string name="downloading_latest_proton_arm64ec">Downloading latest Proton ARM64EC…</string>',
        1,
    )
write(strings, value)

# Add the online-runtime action next to the existing manual WCP import button.
layout = RES / "layout/contents_fragment.xml"
value = read(layout)
button = '''        <Button
            android:id="@+id/BTLatestProtonARM64EC"
            style="@style/ButtonNeutral"
            android:layout_width="0dp"
            android:layout_height="wrap_content"
            android:layout_weight="1"
            android:text="@string/download_latest_proton_arm64ec" />'''
if "BTLatestProtonARM64EC" not in value:
    anchor = '''            android:layout_weight="1"
            android:text="@string/install_content" />'''
    if value.count(anchor) != 1:
        raise SystemExit("ERROR contents layout: install button anchor missing")
    value = value.replace(anchor, anchor + "\n\n" + button, 1)
write(layout, value)

# The current official GameNative feed publishes CMOD/Ludashi .wcp.xz assets.
# Use GitHub's latest-release API and verify the API-published SHA-256 digest
# before handing the archive to the existing, profile-aware ContentsManager.
downloader = JAVA / "contents/ProtonArm64EcDownloader.java"
downloader.parent.mkdir(parents=True, exist_ok=True)
write(downloader, r'''package com.winlator.cmod.contents;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;

public final class ProtonArm64EcDownloader {
    private static final String RELEASE_API =
            "https://api.github.com/repos/GameNative/proton-wine/releases/latest";
    private static final String USER_AGENT = "Winlator-NativeLike-Performance";

    public interface Callback {
        void onDownloaded(File archive, String releaseTag);
        void onFailed(String message, Exception error);
    }

    private ProtonArm64EcDownloader() {}

    public static void downloadLatestArm64Ec(Context context, Callback callback) {
        Context appContext = context.getApplicationContext();
        Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            File part = null;
            try {
                JSONObject release = getJson(RELEASE_API);
                String tag = release.optString("tag_name", "latest");
                JSONArray assets = release.optJSONArray("assets");
                if (assets == null) throw new IllegalStateException("Release has no assets");

                JSONObject selected = null;
                for (int i = 0; i < assets.length(); i++) {
                    JSONObject candidate = assets.optJSONObject(i);
                    if (candidate == null) continue;
                    String name = candidate.optString("name", "");
                    if (name.startsWith("proton-wine-") && name.endsWith("-arm64ec.wcp.xz")) {
                        selected = candidate;
                        break;
                    }
                }
                if (selected == null)
                    throw new IllegalStateException("Latest release has no CMOD ARM64EC WCP.XZ asset");

                String assetName = selected.getString("name");
                String downloadUrl = selected.getString("browser_download_url");
                String digest = selected.optString("digest", "");
                if (!digest.matches("(?i)^sha256:[0-9a-f]{64}$"))
                    throw new IllegalStateException("GitHub release does not publish a valid SHA-256 digest");

                long expectedSize = selected.optLong("size", -1);
                File output = new File(appContext.getCacheDir(), assetName);
                part = new File(appContext.getCacheDir(), assetName + ".part");
                downloadAndVerify(downloadUrl, part, expectedSize, digest.substring(7));
                if (output.exists() && !output.delete())
                    throw new IllegalStateException("Unable to replace cached runtime archive");
                if (!part.renameTo(output))
                    throw new IllegalStateException("Unable to finalize downloaded runtime archive");

                File completed = output;
                main.post(() -> callback.onDownloaded(completed, tag));
            } catch (Exception e) {
                if (part != null) part.delete();
                String message = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
                main.post(() -> callback.onFailed(message, e));
            }
        }, "proton-arm64ec-downloader").start();
    }

    private static JSONObject getJson(String address) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setRequestMethod("GET");
        connection.setRequestProperty("Accept", "application/vnd.github+json");
        connection.setRequestProperty("User-Agent", USER_AGENT);
        connection.setConnectTimeout(30000);
        connection.setReadTimeout(30000);
        try (InputStream input = connection.getInputStream();
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int read;
            while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
            return new JSONObject(output.toString("UTF-8"));
        } finally {
            connection.disconnect();
        }
    }

    private static void downloadAndVerify(String address, File destination,
                                          long expectedSize, String expectedSha256) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setRequestMethod("GET");
        connection.setRequestProperty("User-Agent", USER_AGENT);
        connection.setConnectTimeout(30000);
        connection.setReadTimeout(120000);
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        long total = 0;
        try (InputStream input = connection.getInputStream();
             FileOutputStream output = new FileOutputStream(destination, false)) {
            byte[] buffer = new byte[128 * 1024];
            int read;
            while ((read = input.read(buffer)) != -1) {
                output.write(buffer, 0, read);
                digest.update(buffer, 0, read);
                total += read;
            }
            output.getFD().sync();
        } finally {
            connection.disconnect();
        }
        if (expectedSize > 0 && total != expectedSize)
            throw new IllegalStateException("Downloaded archive size does not match GitHub release metadata");
        StringBuilder actual = new StringBuilder(64);
        for (byte value : digest.digest()) actual.append(String.format(Locale.US, "%02x", value & 0xff));
        if (!actual.toString().equalsIgnoreCase(expectedSha256))
            throw new SecurityException("Proton ARM64EC SHA-256 mismatch; archive rejected");
    }
}
''')

# Wire the button into the existing WCP import/validation/installation flow.
contentsFragment = JAVA / "ContentsFragment.java"
value = read(contentsFragment)
if "ProtonArm64EcDownloader" not in value:
    anchor = 'import com.winlator.cmod.contents.Downloader;'
    if anchor not in value:
        raise SystemExit("ERROR ContentsFragment: Downloader import anchor missing")
    value = value.replace(anchor, anchor + "\nimport com.winlator.cmod.contents.ProtonArm64EcDownloader;", 1)
anchor = '''        recyclerView = layout.findViewById(R.id.RecyclerView);'''
insert = '''        android.widget.Button btLatestProton = layout.findViewById(R.id.BTLatestProtonARM64EC);
        btLatestProton.setOnClickListener(v -> {
            btLatestProton.setEnabled(false);
            btLatestProton.setAlpha(0.65f);
            btLatestProton.setText(R.string.downloading_latest_proton_arm64ec);
            ProtonArm64EcDownloader.downloadLatestArm64Ec(requireContext(), new ProtonArm64EcDownloader.Callback() {
                @Override
                public void onDownloaded(File archive, String releaseTag) {
                    if (!isAdded()) {
                        archive.delete();
                        return;
                    }
                    btLatestProton.setEnabled(true);
                    btLatestProton.setAlpha(1.0f);
                    btLatestProton.setText(R.string.download_latest_proton_arm64ec);
                    Intent importIntent = new Intent();
                    importIntent.setData(Uri.fromFile(archive));
                    onActivityResult(MainActivity.OPEN_FILE_REQUEST_CODE, Activity.RESULT_OK, importIntent);
                    AppUtils.showToast(requireContext(), "Downloaded " + releaseTag + "; verifying and installing ARM64EC runtime");
                }

                @Override
                public void onFailed(String message, Exception error) {
                    if (!isAdded()) return;
                    btLatestProton.setEnabled(true);
                    btLatestProton.setAlpha(1.0f);
                    btLatestProton.setText(R.string.download_latest_proton_arm64ec);
                    android.widget.Toast.makeText(requireContext(),
                            "Proton ARM64EC download failed: " + message,
                            android.widget.Toast.LENGTH_LONG).show();
                }
            });
        });

'''
if "BTLatestProtonARM64EC" not in value:
    if value.count(anchor) != 1:
        raise SystemExit("ERROR ContentsFragment: RecyclerView anchor missing")
    value = value.replace(anchor, insert + anchor, 1)
# Remove the downloaded cache copy after ContentsManager has extracted it.
if "deleteDownloadedRuntimeArchive" not in value:
    value = value.replace(
        '''                    public void onFailed(ContentsManager.InstallFailedReason reason, Exception e) {
                        int msgId = switch (reason) {''',
        '''                    public void onFailed(ContentsManager.InstallFailedReason reason, Exception e) {
                        deleteDownloadedRuntimeArchive(data.getData());
                        int msgId = switch (reason) {''',
        1,
    )
    value = value.replace(
        '''                    public void onSucceed(ContentProfile profile) {
                        if (isExtracting) {''',
        '''                    public void onSucceed(ContentProfile profile) {
                        deleteDownloadedRuntimeArchive(data.getData());
                        if (isExtracting) {''',
        1,
    )
    close = '''    private void loadContentList() {'''
    helper = '''    private void deleteDownloadedRuntimeArchive(Uri uri) {
        if (uri == null || !"file".equals(uri.getScheme()) || uri.getPath() == null) return;
        try {
            File archive = new File(uri.getPath()).getCanonicalFile();
            File cache = requireContext().getCacheDir().getCanonicalFile();
            if (archive.getParentFile() != null && archive.getParentFile().equals(cache))
                archive.delete();
        } catch (Exception ignored) {
        }
    }

'''
    if close not in value:
        raise SystemExit("ERROR ContentsFragment: loadContentList anchor missing")
    value = value.replace(close, helper + close, 1)
write(contentsFragment, value)

# Do not signal success when promotion of the validated runtime package failed.
contentsManager = JAVA / "contents/ContentsManager.java"
value = read(contentsManager)
old_rename = """        if (!getTmpDir(context).renameTo(installPath)) {
            callback.onFailed(InstallFailedReason.ERROR_UNKNOWN, null);
        }

        callback.onSucceed(profile);"""
new_rename = """        if (!getTmpDir(context).renameTo(installPath)) {
            callback.onFailed(InstallFailedReason.ERROR_UNKNOWN, null);
            return;
        }

        callback.onSucceed(profile);"""
if old_rename in value:
    value = value.replace(old_rename, new_rename, 1)
elif new_rename not in value:
    raise SystemExit("ERROR ContentsManager: install promotion anchor missing")
write(contentsManager, value)

# Keep the container editor open and surface a useful error when runtime/prefix
# extraction fails; the original code silently navigated away on a null result.
detail = JAVA / "ContainerDetailFragment.java"
value = read(detail)
old_callback = """                        if (container != null) {
                            this.container = container;
                            saveWineRegistryKeys(view);
                        }
                        preloaderDialog.close();
                        getActivity().onBackPressed();"""
new_callback = """                        if (container == null) {
                            preloaderDialog.close();
                            ContentDialog.alert(context, R.string.unable_to_create_container, null);
                            return;
                        }
                        this.container = container;
                        saveWineRegistryKeys(view);
                        preloaderDialog.close();
                        getActivity().onBackPressed();"""
if old_callback in value:
    value = value.replace(old_callback, new_callback, 1)
elif new_callback not in value:
    raise SystemExit("ERROR ContainerDetailFragment: create callback anchor missing")
write(detail, value)
strings = RES / "values/strings.xml"
value = read(strings)
if 'name="unable_to_create_container"' not in value:
    label = '<string name="downloading_latest_proton_arm64ec">Downloading latest Proton ARM64EC…</string>'
    if label not in value:
        raise SystemExit("ERROR strings: download label anchor missing")
    value = value.replace(label, label + '\n    <string name="unable_to_create_container">Unable to create container. Check that the selected Wine/Proton runtime and its prefix pack are installed correctly, then try again.</string>', 1)
write(strings, value)

# Refresh the persistent container directory after returning to the tab.
containersFragment = JAVA / "ContainersFragment.java"
value = read(containersFragment)
if "public void onResume()" not in value:
    anchor = '''    private void loadContainersList() {'''
    method = '''    @Override
    public void onResume() {
        super.onResume();
        if (getContext() != null && recyclerView != null && emptyTextView != null) {
            manager = new ContainerManager(getContext());
            loadContainersList();
        }
    }

'''
    if anchor not in value:
        raise SystemExit("ERROR ContainersFragment: list reload anchor missing")
    value = value.replace(anchor, method + anchor, 1)
# Make empty-state visibility correct after container creation/removal.
value = value.replace(
    '''        recyclerView.setAdapter(new ContainersAdapter(containers));
        if (containers.isEmpty()) emptyTextView.setVisibility(View.VISIBLE);''',
    '''        recyclerView.setAdapter(new ContainersAdapter(containers));
        emptyTextView.setVisibility(containers.isEmpty() ? View.VISIBLE : View.GONE);''',
    1,
)
write(containersFragment, value)

print("Prepared Pipetto Bionic CMod with NativeLike branding, online Proton ARM64EC download, SHA-256 verification and container-list refresh.")
