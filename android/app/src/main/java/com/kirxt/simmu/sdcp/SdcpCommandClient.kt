package com.kirxt.simmu.sdcp

import android.content.Context
import android.provider.Settings
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import javax.net.ssl.HttpsURLConnection

/**
 * Authenticated, device-scoped SDCP queue transport.
 * This client only transports allow-listed jobs; it does not execute shell commands.
 */
object SdcpCommandClient {
    private const val BASE_URL = "https://simmu.kirxt.xyz"

    fun claimNext(token: String, context: Context): JSONObject? {
        val payload = JSONObject().put("device_id", deviceId(context))
        val body = request("/v1/sdcp/commands/next", token, payload)
        return body.optJSONObject("command")
    }

    fun complete(
        token: String,
        context: Context,
        commandId: String,
        result: JSONObject? = null,
        errorCode: String? = null
    ) {
        require(commandId.matches(Regex("[0-9a-fA-F-]{36}"))) { "invalid_command_id" }
        require((result == null) != (errorCode == null)) { "invalid_command_result" }
        val payload = JSONObject()
            .put("device_id", deviceId(context))
            .put("command_id", commandId)
        if (result != null) payload.put("result", result)
        if (errorCode != null) payload.put("error_code", errorCode.take(80))
        try {
            request("/v1/sdcp/commands/result", token, payload)
        } catch (err: IOException) {
            if (err.message?.contains("404") == true || err.message?.contains("not_found") == true) {
                request("/v1/sdcp/commands/$commandId/result", token, payload)
            } else {
                throw err
            }
        }
    }

    private fun deviceId(context: Context): String {
        val androidId = Settings.Secure.getString(
            context.contentResolver,
            Settings.Secure.ANDROID_ID
        ) ?: throw IOException("android_device_id_unavailable")
        return UUID.nameUUIDFromBytes(
            ("simmu-sdcp-android:" + androidId).toByteArray(Charsets.UTF_8)
        ).toString()
    }

    private fun request(path: String, token: String, payload: JSONObject): JSONObject {
        val connection = URL(BASE_URL + path).openConnection() as? HttpsURLConnection
            ?: throw IOException("sdcp_requires_https")
        try {
            connection.instanceFollowRedirects = false
            connection.requestMethod = "POST"
            connection.connectTimeout = 8_000
            connection.readTimeout = 15_000
            connection.doOutput = true
            connection.setRequestProperty("Accept", "application/json")
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            connection.setRequestProperty("Authorization", "Bearer $token")
            connection.outputStream.use {
                it.write(payload.toString().toByteArray(Charsets.UTF_8))
            }
            val status = connection.responseCode
            val stream = if (status in 200..299) connection.inputStream else connection.errorStream
            val body = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: "{}"
            if (status !in 200..299) {
                val detail = try { JSONObject(body).optString("error", "http_$status") }
                    catch (_: Exception) { "http_$status" }
                throw IOException("sdcp_$detail")
            }
            return JSONObject(body)
        } finally {
            connection.disconnect()
        }
    }
}
