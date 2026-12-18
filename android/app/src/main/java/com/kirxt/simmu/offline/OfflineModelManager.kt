package com.kirxt.simmu.offline

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.io.RandomAccessFile
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

enum class ModelDownloadStatus {
    NOT_DOWNLOADED,
    DOWNLOADING,
    VERIFYING,
    DOWNLOADED,
    ERROR
}

data class OfflineModelDownloadState(
    val status: ModelDownloadStatus = ModelDownloadStatus.NOT_DOWNLOADED,
    val modelFileName: String = OfflineLlamaEngine.MODEL_Q6_K,
    val progressPercent: Int = 0,
    val downloadedBytes: Long = 0L,
    val totalBytes: Long = 0L,
    val message: String = "Not downloaded"
)

/**
 * Resumable Wi-Fi-aware GGUF model downloader for Qwen3-4B (Q6_K primary, Q4_K_M fallback).
 * Never bundles any .gguf inside the APK.
 */
class OfflineModelManager private constructor(private val context: Context) {

    companion object {
        const val DEFAULT_Q6_K_URL =
            "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q6_K.gguf"
        const val DEFAULT_Q4_K_M_URL =
            "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf"

        val KNOWN_MODEL_FILENAMES = listOf(
            OfflineLlamaEngine.MODEL_Q6_K,
            "Qwen3-4B-Q6_K.gguf",
            OfflineLlamaEngine.MODEL_Q4_K_M,
            "Qwen3-4B-Q4_K_M.gguf"
        )

        @Volatile
        private var instance: OfflineModelManager? = null

        fun getInstance(context: Context): OfflineModelManager =
            instance ?: synchronized(this) {
                instance ?: OfflineModelManager(context.applicationContext).also { instance = it }
            }
    }

    private val client = OkHttpClient.Builder()
        .followRedirects(true)
        .followSslRedirects(true)
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    private val _state = MutableStateFlow(refreshState())
    val state: StateFlow<OfflineModelDownloadState> = _state.asStateFlow()

    private fun modelsDir(): File = File(context.filesDir, "models").apply { mkdirs() }

    private fun findDownloadedModelFile(): File? {
        val dir = modelsDir()
        for (name in KNOWN_MODEL_FILENAMES) {
            val f = File(dir, name)
            if (f.exists() && f.length() > 100_000_000L) return f
        }
        return dir.listFiles { f ->
            f.isFile && f.name.endsWith(".gguf", ignoreCase = true) && f.length() > 100_000_000L
        }?.maxByOrNull { it.length() }
    }

    fun refreshState(): OfflineModelDownloadState {
        val current = _state?.value
        if (current != null && (current.status == ModelDownloadStatus.DOWNLOADING || current.status == ModelDownloadStatus.VERIFYING)) {
            return current
        }
        val found = findDownloadedModelFile()
        val next = if (found != null) {
            OfflineModelDownloadState(
                status = ModelDownloadStatus.DOWNLOADED,
                modelFileName = found.name,
                progressPercent = 100,
                downloadedBytes = found.length(),
                totalBytes = found.length(),
                message = "Downloaded · ${found.name} (${found.length() / (1024 * 1024)} MB)"
            )
        } else {
            OfflineModelDownloadState(
                status = ModelDownloadStatus.NOT_DOWNLOADED,
                message = "Not downloaded"
            )
        }
        _state?.value = next
        return next
    }

    fun isOnWifi(): Boolean = runCatching {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager ?: return false
        val net = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(net) ?: return false
        caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
    }.getOrDefault(false)

    suspend fun downloadModel(
        useQ4Fallback: Boolean = false,
        requireWifi: Boolean = true,
        expectedSha256: String? = null
    ): Boolean = withContext(Dispatchers.IO) {
        if (requireWifi && !isOnWifi()) {
            _state.value = OfflineModelDownloadState(
                status = ModelDownloadStatus.ERROR,
                message = "Wi-Fi required to download Qwen3-4B model."
            )
            return@withContext false
        }
        val fileName = if (useQ4Fallback) OfflineLlamaEngine.MODEL_Q4_K_M else OfflineLlamaEngine.MODEL_Q6_K
        val url = if (useQ4Fallback) DEFAULT_Q4_K_M_URL else DEFAULT_Q6_K_URL
        val target = File(modelsDir(), fileName)
        val partFile = File(modelsDir(), "$fileName.part")
        val existingBytes = if (partFile.exists()) partFile.length() else 0L

        _state.value = OfflineModelDownloadState(
            status = ModelDownloadStatus.DOWNLOADING,
            modelFileName = fileName,
            downloadedBytes = existingBytes,
            message = "Connecting..."
        )

        try {
            val reqBuilder = Request.Builder().url(url)
            if (existingBytes > 0L) {
                reqBuilder.addHeader("Range", "bytes=$existingBytes-")
            }
            client.newCall(reqBuilder.build()).execute().use { resp ->
                if (!resp.isSuccessful && resp.code != 206) {
                    val reason = resp.message.takeIf { it.isNotBlank() }?.let { " $it" }.orEmpty()
                    _state.value = OfflineModelDownloadState(
                        status = ModelDownloadStatus.ERROR,
                        modelFileName = fileName,
                        message = "Download failed (HTTP ${resp.code}$reason)"
                    )
                    return@withContext false
                }
                val body = resp.body
                if (body == null) {
                    _state.value = OfflineModelDownloadState(
                        status = ModelDownloadStatus.ERROR,
                        modelFileName = fileName,
                        message = "Download failed: empty response body"
                    )
                    return@withContext false
                }
                val contentLength = body.contentLength()
                val totalBytes = if (resp.code == 206 && contentLength > 0) existingBytes + contentLength else contentLength

                RandomAccessFile(partFile, "rw").use { raf ->
                    if (resp.code == 206) raf.seek(existingBytes) else raf.setLength(0L)
                    val buffer = ByteArray(64 * 1024)
                    var downloaded = if (resp.code == 206) existingBytes else 0L
                    body.byteStream().use { input ->
                        while (true) {
                            val read = input.read(buffer)
                            if (read == -1) break
                            raf.write(buffer, 0, read)
                            downloaded += read
                            val pct = if (totalBytes > 0) ((downloaded * 100) / totalBytes).toInt().coerceIn(0, 100) else 0
                            _state.value = OfflineModelDownloadState(
                                status = ModelDownloadStatus.DOWNLOADING,
                                modelFileName = fileName,
                                progressPercent = pct,
                                downloadedBytes = downloaded,
                                totalBytes = totalBytes,
                                message = "Downloading $pct%"
                            )
                        }
                    }
                }
            }

            if (!expectedSha256.isNullOrBlank()) {
                _state.value = _state.value.copy(
                    status = ModelDownloadStatus.VERIFYING,
                    message = "Verifying SHA-256..."
                )
                val actual = sha256File(partFile)
                if (!actual.equals(expectedSha256, ignoreCase = true)) {
                    partFile.delete()
                    _state.value = OfflineModelDownloadState(
                        status = ModelDownloadStatus.ERROR,
                        modelFileName = fileName,
                        message = "SHA-256 verification failed."
                    )
                    return@withContext false
                }
            }

            if (target.exists()) target.delete()
            partFile.renameTo(target)
            _state.value = refreshState()
            true
        } catch (t: Throwable) {
            _state.value = OfflineModelDownloadState(
                status = ModelDownloadStatus.ERROR,
                modelFileName = fileName,
                message = "Download error: ${t.message}"
            )
            false
        }
    }

    private fun sha256File(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n == -1) break
                digest.update(buf, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
