package com.kirxt.simmu.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import com.kirxt.simmu.BuildConfig
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.URL
import java.security.MessageDigest
import javax.net.ssl.HttpsURLConnection
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class SimmuRelease(
    val versionCode: Int,
    val versionName: String,
    val changelog: String,
    val apkUrl: String,
    val sha256: String
)

object UpdateManager {
    private const val MANIFEST_URL = "https://updates.kirxt.xyz/simmu/update.json"
    private const val GITHUB_LATEST_URL = "https://api.github.com/repos/Itsraj3600/SIMMU/releases/latest"
    private val TRUSTED_PREFIXES = listOf(
        "https://updates.kirxt.xyz/simmu/",
        "https://github.com/Itsraj3600/SIMMU/releases/download/",
        "https://objects.githubusercontent.com/",
        "https://release-assets.githubusercontent.com/"
    )
    private const val MAX_APK_BYTES = 150L * 1024L * 1024L
    private const val MAX_REDIRECTS = 5

    private fun isTrustedDownloadUrl(url: String): Boolean {
        val parsed = Uri.parse(url)
        return parsed.scheme == "https" && TRUSTED_PREFIXES.any { url.startsWith(it) }
    }

    private fun parseSemver(version: String): List<Int> {
        val clean = version.trim().removePrefix("v").removePrefix("V").substringBefore("-")
        return clean.split(".").map { it.toIntOrNull() ?: 0 }
    }

    private fun isNewerVersion(candidateName: String, currentName: String): Boolean {
        val a = parseSemver(candidateName)
        val b = parseSemver(currentName)
        val maxLen = maxOf(a.size, b.size)
        for (i in 0 until maxLen) {
            val av = a.getOrElse(i) { 0 }
            val bv = b.getOrElse(i) { 0 }
            if (av != bv) return av > bv
        }
        return false
    }

    suspend fun check(
        currentVersionCode: Int,
        currentVersionName: String = BuildConfig.VERSION_NAME
    ): SimmuRelease? = withContext(Dispatchers.IO) {
        val primary = runCatching { checkPrimaryManifest(currentVersionCode, currentVersionName) }.getOrNull()
        if (primary != null) return@withContext primary
        checkGitHubLatest(currentVersionCode, currentVersionName)
    }

    private fun checkPrimaryManifest(currentVersionCode: Int, currentVersionName: String): SimmuRelease? {
        val url = URL("$MANIFEST_URL?t=${System.currentTimeMillis()}")
        val connection = url.openConnection() as? HttpsURLConnection
            ?: throw IOException("The update server must use HTTPS.")
        connection.instanceFollowRedirects = true
        connection.useCaches = false
        connection.setRequestProperty("Cache-Control", "no-cache")
        connection.connectTimeout = 10000
        connection.readTimeout = 10000
        connection.requestMethod = "GET"
        try {
            val status = connection.responseCode
            if (status !in 200..299) throw IOException("Update server returned HTTP $status.")
            val json = connection.inputStream.bufferedReader().use { it.readText() }
            require(json.length <= 32 * 1024) { "Update manifest is too large." }
            val obj = JSONObject(json)
            val release = SimmuRelease(
                versionCode = obj.optInt("versionCode", 0),
                versionName = obj.getString("versionName").take(32),
                changelog = obj.optString("changelog", "").take(2000),
                apkUrl = obj.getString("apkUrl"),
                sha256 = obj.optString("sha256", "").lowercase()
            )
            require(isTrustedDownloadUrl(release.apkUrl)) { "Update download host is not trusted." }
            if (release.sha256.isNotBlank()) {
                require(release.sha256.matches(Regex("[a-f0-9]{64}"))) { "Invalid update checksum." }
            }
            val newer = (release.versionCode > currentVersionCode) ||
                isNewerVersion(release.versionName, currentVersionName)
            return if (newer) release else null
        } finally {
            connection.disconnect()
        }
    }

    private fun checkGitHubLatest(currentVersionCode: Int, currentVersionName: String): SimmuRelease? {
        val url = URL(GITHUB_LATEST_URL)
        val connection = url.openConnection() as? HttpsURLConnection
            ?: throw IOException("GitHub API must use HTTPS.")
        connection.instanceFollowRedirects = true
        connection.useCaches = false
        connection.setRequestProperty("Accept", "application/vnd.github+json")
        connection.setRequestProperty("User-Agent", "Simmu-Android/$currentVersionName")
        connection.connectTimeout = 10000
        connection.readTimeout = 10000
        connection.requestMethod = "GET"
        try {
            val status = connection.responseCode
            if (status !in 200..299) throw IOException("GitHub Releases returned HTTP $status.")
            val json = connection.inputStream.bufferedReader().use { it.readText() }
            val obj = JSONObject(json)
            val tagName = obj.optString("tag_name", "").trim()
            val versionName = tagName.removePrefix("v").removePrefix("V")
            if (versionName.isBlank()) return null
            if (!isNewerVersion(versionName, currentVersionName)) return null

            val assets = obj.optJSONArray("assets") ?: return null
            var apkUrl = ""
            for (i in 0 until assets.length()) {
                val asset = assets.optJSONObject(i) ?: continue
                val name = asset.optString("name", "")
                if (name.startsWith("simmu-") && name.endsWith(".apk")) {
                    apkUrl = asset.optString("browser_download_url", "")
                    break
                }
            }
            if (apkUrl.isBlank() || !isTrustedDownloadUrl(apkUrl)) return null

            val body = obj.optString("body", "").take(2000)
            val shaMatch = Regex("(?i)sha-?256\\s*[:=]\\s*`?([a-f0-9]{64})`?").find(body)
            val sha256 = shaMatch?.groupValues?.getOrNull(1)?.lowercase().orEmpty()

            return SimmuRelease(
                versionCode = currentVersionCode + 1,
                versionName = versionName.take(32),
                changelog = body.ifBlank { obj.optString("name", "Simmu Android v$versionName") },
                apkUrl = apkUrl,
                sha256 = sha256
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun openTrustedDownloadConnection(initialUrl: String): HttpsURLConnection {
        var currentUrl = initialUrl
        repeat(MAX_REDIRECTS + 1) {
            require(isTrustedDownloadUrl(currentUrl)) {
                "Update download host is not trusted."
            }
            val conn = URL(currentUrl).openConnection() as? HttpsURLConnection
                ?: throw IOException("The update download must use HTTPS.")
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.setRequestProperty("User-Agent", "Simmu-Android/${BuildConfig.VERSION_NAME}")
            conn.connectTimeout = 15000
            conn.readTimeout = 60000
            conn.requestMethod = "GET"
            val code = conn.responseCode
            if (code in 300..399) {
                val location = conn.getHeaderField("Location")
                conn.disconnect()
                if (location.isNullOrBlank()) throw IOException("Redirect without Location header.")
                currentUrl = URL(URL(currentUrl), location).toString()
            } else {
                return conn
            }
        }
        throw IOException("Too many redirects while downloading update.")
    }

    suspend fun downloadVerifyAndInstall(
        context: Context,
        release: SimmuRelease,
        onProgress: (Float) -> Unit = {}
    ): String =
        withContext(Dispatchers.IO) {
            require(isTrustedDownloadUrl(release.apkUrl)) {
                "Update download host is not trusted."
            }
            if (release.sha256.isNotBlank()) {
                require(release.sha256.matches(Regex("[a-f0-9]{64}"))) { "Invalid update checksum." }
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                !context.packageManager.canRequestPackageInstalls()
            ) {
                withContext(Dispatchers.Main) {
                    context.startActivity(
                        Intent(
                            Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + context.packageName)
                        ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                }
                return@withContext "Allow SIMMU to install updates, then tap Install update again."
            }

            // Clean up any older cached update APKs before downloading
            context.cacheDir.listFiles { f ->
                f.name.startsWith("simmu-update-") && f.name.endsWith(".apk")
            }?.forEach { it.delete() }

            val connection = openTrustedDownloadConnection(release.apkUrl)
            val target = File(context.cacheDir, "simmu-update-${release.versionName.replace(Regex("[^a-zA-Z0-9._-]"), "_")}.apk")
            try {
                val status = connection.responseCode
                if (status !in 200..299) throw IOException("APK server returned HTTP $status.")
                val length = connection.contentLengthLong
                if (length > MAX_APK_BYTES) throw IOException("Update APK is too large.")
                val digest = MessageDigest.getInstance("SHA-256")
                var total = 0L
                var lastPct = -1
                connection.inputStream.use { input ->
                    target.outputStream().buffered().use { output ->
                        val buffer = ByteArray(64 * 1024)
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            if (total > MAX_APK_BYTES) throw IOException("Update APK is too large.")
                            digest.update(buffer, 0, count)
                            output.write(buffer, 0, count)
                            if (length > 0L) {
                                val pct = ((total * 100L) / length).toInt().coerceIn(0, 100)
                                if (pct != lastPct) {
                                    lastPct = pct
                                    withContext(Dispatchers.Main) { onProgress(pct / 100f) }
                                }
                            }
                        }
                    }
                }
                val actual = digest.digest().joinToString("") { "%02x".format(it) }
                if (release.sha256.isNotBlank() && !actual.equals(release.sha256, ignoreCase = true)) {
                    target.delete()
                    throw SecurityException("Downloaded APK checksum does not match the signed release manifest. Installation blocked.")
                }
                if (total == 0L) throw IOException("The update APK was empty.")
            } catch (error: Exception) {
                target.delete()
                throw error
            } finally {
                connection.disconnect()
            }

            withContext(Dispatchers.Main) {
                val uri = FileProvider.getUriForFile(
                    context, context.packageName + ".fileprovider", target
                )
                val intent = Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
                context.startActivity(intent)
            }
            if (release.sha256.isNotBlank()) {
                "Download verified (SHA-256). Android package installer is ready for your approval."
            } else {
                "Download complete. Android package installer is ready for your approval."
            }
        }
}
