package dev.stone.photorotator;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Public GitHub release metadata only; never sends photos or credentials. */
final class UpdateChecker {
    static final String RELEASES = "https://api.github.com/repos/w8y56f/photo-rotator/releases/latest";
    static final class Update {
        long code;
        int minSdk;
        String version, notes, page;
    }

    static Update fetch() throws Exception {
        JSONObject release = get(RELEASES);
        if (release.optBoolean("draft") || release.optBoolean("prerelease")) {
            throw new IOException("没有正式发布版本");
        }
        JSONArray assets = release.getJSONArray("assets");
        String metadata = null;
        for (int i = 0; i < assets.length(); i++) {
            JSONObject asset = assets.getJSONObject(i);
            if ("update.json".equals(asset.getString("name"))) {
                metadata = asset.getString("browser_download_url");
            }
        }
        if (metadata == null) throw new IOException("此版本尚未提供更新信息");
        JSONObject info = get(metadata);
        Update update = new Update();
        update.code = info.getLong("versionCode");
        update.version = info.getString("versionName");
        update.minSdk = info.getInt("minSdk");
        String apk = info.getString("apkName");
        if (update.code <= 0 || update.minSdk <= 0 || update.version.isEmpty()
                || !apk.endsWith(".apk") || !info.getString("sha256").matches("[a-fA-F0-9]{64}")) {
            throw new IOException("更新信息格式无效");
        }
        boolean found = false;
        for (int i = 0; i < assets.length(); i++) {
            if (apk.equals(assets.getJSONObject(i).getString("name"))) found = true;
        }
        if (!found) throw new IOException("新版安装包尚未就绪");
        update.page = release.getString("html_url");
        if (!update.page.startsWith("https://github.com/w8y56f/photo-rotator/releases/")) {
            throw new IOException("发布地址无效");
        }
        update.notes = release.optString("body", "");
        return update;
    }

    private static JSONObject get(String address) throws Exception {
        if (!address.startsWith("https://")) throw new IOException("更新地址必须使用 HTTPS");
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(10000);
        connection.setUseCaches(false);
        connection.setRequestProperty("User-Agent", "PhotoRotator-UpdateChecker");
        connection.setRequestProperty("Accept", "application/json");
        try {
            int status = connection.getResponseCode();
            if (status != 200) throw new IOException(status == 404 ? "没有可用的正式发布版本"
                    : status == 403 || status == 429 ? "GitHub 请求受限，请稍后重试" : "服务器返回 HTTP " + status);
            try (InputStream input = connection.getInputStream();
                 ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[4096];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (output.size() + count > 1024 * 1024) throw new IOException("更新信息过大");
                    output.write(buffer, 0, count);
                }
                return new JSONObject(output.toString("UTF-8"));
            }
        } finally {
            connection.disconnect();
        }
    }
}
