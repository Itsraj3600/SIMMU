package com.kirxt.simmu.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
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
    private const val APK_PREFIX = "https://updates.kirxt.xyz/simmu/"
    private const val MAX_APK_BYTES = 150L * 1024L * 1024L

    suspend fun check(currentVersionCode: Int): SimmuRelease? = withContext(Dispatchers.IO) {
        val url = URL("$MANIFEST_URL?t=${System.currentTimeMillis()}")
        val connection = url.openConnection() as? HttpsURLConnection
            ?: throw IOException("The update server must use HTTPS.")
        connection.instanceFollowRedirects = false
        connection.useCaches = false
        connection.setRequestProperty("Cache-Control", "no-cache")
        connection.connectTimeout = 10000
        connection.readTimeout = 10000
        connection.requestMethod = "GET"
        try {
            val status = connection.responseCode
            if (status !in 200..299) throw IOException("Update server returned HTTP " + status + ".")
            val json = connection.inputStream.bufferedReader().use { it.readText() }
            require(json.length <= 32 * 1024) { "Update manifest is too large." }
            val obj = JSONObject(json)
            val release = SimmuRelease(
                versionCode = obj.getInt("versionCode"),
                versionName = obj.getString("versionName").take(32),
                changelog = obj.getString("changelog").take(2000),
                apkUrl = obj.getString("apkUrl"),
                sha256 = obj.getString("sha256").lowercase()
            )
            require(release.versionCode > 0) { "Invalid update version." }
            require(release.sha256.matches(Regex("[a-f0-9]{64}"))) { "Invalid update checksum." }
            require(release.apkUrl.startsWith(APK_PREFIX) && Uri.parse(release.apkUrl).scheme == "https") {
                "Update download host is not trusted."
            }
            if (release.versionCode > currentVersionCode) release else null
        } finally {
            connection.disconnect()
        }
    }

    suspend fun downloadVerifyAndInstall(
        context: Context,
        release: SimmuRelease,
        onProgress: (Float) -> Unit = {}
    ): String =
        withContext(Dispatchers.IO) {
            require(release.apkUrl.startsWith(APK_PREFIX) && Uri.parse(release.apkUrl).scheme == "https") {
                "Update download host is not trusted."
            }
            require(release.sha256.matches(Regex("[a-f0-9]{64}"))) { "Invalid update checksum." }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
                !context.packageManager.canRequestPackageInstalls()
            ) {
                withContext(Dispatchers.Main) {
                    context.startActivity(
                        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + context.packageName))
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                }
                return@withContext "Allow SIMMU to install updates, then tap Install update again."
            }

            // Clean up any older cached update APKs before downloading
            context.cacheDir.listFiles { f ->
                f.name.startsWith("simmu-update-") && f.name.endsWith(".apk")
            }?.forEach { it.delete() }

            val connection = URL(release.apkUrl).openConnection() as? HttpsURLConnection
                ?: throw IOException("The update download must use HTTPS.")
            connection.instanceFollowRedirects = false
            connection.useCaches = false
            connection.connectTimeout = 15000
            connection.readTimeout = 60000
            connection.requestMethod = "GET"
            val target = File(context.cacheDir, "simmu-update-${release.versionCode}.apk")
            try {
                val status = connection.responseCode
                if (status !in 200..299) throw IOException("APK server returned HTTP " + status + ".")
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
                if (!actual.equals(release.sha256, ignoreCase = true)) {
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
            "Download verified (SHA-256). Android package installer is ready for your approval."
        }
}
