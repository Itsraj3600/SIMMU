package com.kirxt.simmu.security

import android.content.Context
import java.io.File

data class EphemeralCapture(
    val id: String,
    val file: File,
    val facing: String,
    val capturedAtMs: Long,
    val expiresAtMs: Long
) {
    fun minutesRemaining(nowMs: Long = System.currentTimeMillis()): Int =
        (((expiresAtMs - nowMs).coerceAtLeast(0L)) / 60_000L).toInt()
}

/**
 * Strictly local, app-private 1-hour ephemeral capture store.
 * - Stored ONLY in context.filesDir/ephemeral_captures (invisible to Gallery & other apps)
 * - NEVER uploaded to any server, homelab, or cloud storage
 * - Automatically purges & securely wipes any capture older than 60 minutes
 */
object CapturesStore {
    private const val DIR_NAME = "ephemeral_captures"
    const val TTL_MS = 60L * 60L * 1000L // 1 hour strict retention

    private fun dir(context: Context): File {
        val d = File(context.filesDir, DIR_NAME)
        if (!d.exists()) d.mkdirs()
        return d
    }

    fun saveCapture(context: Context, jpegBytes: ByteArray, useFrontCamera: Boolean): EphemeralCapture? {
        purgeExpired(context)
        if (jpegBytes.isEmpty()) return null
        val now = System.currentTimeMillis()
        val facing = if (useFrontCamera) "front" else "back"
        val fileName = "cap_${now}_${facing}.jpg"
        val target = File(dir(context), fileName)
        return runCatching {
            target.writeBytes(jpegBytes)
            EphemeralCapture(
                id = fileName,
                file = target,
                facing = facing,
                capturedAtMs = now,
                expiresAtMs = now + TTL_MS
            )
        }.getOrNull()
    }

    fun listActive(context: Context): List<EphemeralCapture> {
        purgeExpired(context)
        val now = System.currentTimeMillis()
        return dir(context).listFiles()
            ?.mapNotNull { f -> parseFile(f) }
            ?.filter { it.expiresAtMs > now }
            ?.sortedByDescending { it.capturedAtMs }
            ?: emptyList()
    }

    fun purgeExpired(context: Context): Int {
        val now = System.currentTimeMillis()
        var deleted = 0
        dir(context).listFiles()?.forEach { f ->
            val parsed = parseFile(f)
            if (parsed == null || parsed.expiresAtMs <= now) {
                secureDelete(f)
                deleted++
            }
        }
        return deleted
    }

    fun deleteOne(context: Context, captureId: String) {
        val safeName = File(captureId).name
        val target = File(dir(context), safeName)
        if (target.exists()) secureDelete(target)
    }

    fun deleteAll(context: Context) {
        dir(context).listFiles()?.forEach { secureDelete(it) }
    }

    private fun parseFile(f: File): EphemeralCapture? {
        if (!f.isFile || !f.name.endsWith(".jpg")) return null
        val parts = f.name.removeSuffix(".jpg").split("_")
        if (parts.size < 3 || parts[0] != "cap") return null
        val ts = parts[1].toLongOrNull() ?: return null
        val facing = if (parts[2] == "front") "Front" else "Back"
        return EphemeralCapture(
            id = f.name,
            file = f,
            facing = facing,
            capturedAtMs = ts,
            expiresAtMs = ts + TTL_MS
        )
    }

    private fun secureDelete(file: File) {
        runCatching {
            if (file.isFile && file.length() in 1L..5_000_000L) {
                file.writeBytes(ByteArray(file.length().toInt()))
            }
            file.delete()
        }
    }
}
