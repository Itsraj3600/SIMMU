package com.kirxt.simmu.sdcp

import android.content.Context
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException

/**
 * Strictly allow-listed SDCP operations. File access is confined to filesDir/sdcp-share.
 * No shell, arbitrary URI, external storage, settings mutation, or privileged operation.
 */
object SdcpReadOnlyCommandExecutor {
    private const val MAX_READ_BYTES = 64 * 1024

    fun execute(context: Context, operation: String, args: JSONObject): JSONObject {
        return when (operation) {
            "system.status" -> systemStatus(context)
            "workspace.list" -> listWorkspace(context, args.optString("path", "."))
            "workspace.read" -> readWorkspace(context, args.optString("path", ""))
            "phone.call" -> SdcpPhoneCallHandler.execute(
                context = context,
                target = args.optString("target", ""),
                speakerphone = args.optBoolean("speakerphone", true),
                goal = args.optString("goal", ""),
                speak = args.optBoolean("speak", false)
            )
            else -> throw IOException("operation_not_supported")
        }
    }

    private fun systemStatus(context: Context): JSONObject =
        JSONObject()
            .put("platform", "Android")
            .put("manufacturer", Build.MANUFACTURER)
            .put("model", Build.MODEL)
            .put("device", Build.DEVICE)
            .put("android_version", Build.VERSION.RELEASE)
            .put("sdk", Build.VERSION.SDK_INT)
            .put("abis", JSONArray(Build.SUPPORTED_ABIS.toList()))
            .put("app_package", context.packageName)
            .put("execution_mode", "allowlisted_read_only")

    private fun workspaceRoot(context: Context): File {
        val root = File(context.filesDir, "sdcp-share")
        if (!root.exists() && !root.mkdirs()) throw IOException("workspace_unavailable")
        return root.canonicalFile
    }

    private fun resolveWorkspacePath(context: Context, relativePath: String, allowRoot: Boolean): File {
        if (relativePath.length > 240 || relativePath.startsWith("/") ||
            relativePath.contains("\\") || relativePath.split("/").any { it == ".." }) {
            throw IOException("workspace_path_rejected")
        }
        val root = workspaceRoot(context)
        val candidate = File(root, relativePath.ifBlank { "." }).canonicalFile
        if (candidate != root && !candidate.toPath().startsWith(root.toPath())) {
            throw IOException("workspace_path_rejected")
        }
        if (!allowRoot && candidate == root) throw IOException("workspace_file_required")
        return candidate
    }

    private fun listWorkspace(context: Context, relativePath: String): JSONObject {
        val directory = resolveWorkspacePath(context, relativePath, true)
        if (!directory.exists() || !directory.isDirectory) throw IOException("workspace_directory_not_found")
        val entries = directory.listFiles()?.sortedBy { it.name } ?: emptyList()
        if (entries.size > 200) throw IOException("workspace_listing_too_large")
        val array = JSONArray()
        entries.forEach { file ->
            array.put(JSONObject()
                .put("name", file.name)
                .put("type", if (file.isDirectory) "directory" else "file")
                .put("size_bytes", if (file.isFile) file.length() else JSONObject.NULL)
                .put("modified_epoch_ms", file.lastModified()))
        }
        return JSONObject()
            .put("root", "app-private/sdcp-share")
            .put("path", relativePath)
            .put("entries", array)
    }

    private fun readWorkspace(context: Context, relativePath: String): JSONObject {
        val file = resolveWorkspacePath(context, relativePath, false)
        if (!file.exists() || !file.isFile) throw IOException("workspace_file_not_found")
        if (file.length() > MAX_READ_BYTES) throw IOException("workspace_file_too_large")
        val bytes = file.readBytes()
        if (bytes.any { it == 0.toByte() }) throw IOException("workspace_binary_file_rejected")
        return JSONObject()
            .put("root", "app-private/sdcp-share")
            .put("path", relativePath)
            .put("content", String(bytes, Charsets.UTF_8))
            .put("size_bytes", bytes.size)
    }
}
