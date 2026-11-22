package com.kirxt.simmu.data

import android.content.Context
import android.os.Build
import android.provider.Settings
import org.json.JSONObject
import java.util.UUID
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import javax.net.ssl.HttpsURLConnection

data class SimmuChatResponse(
    val text: String,
    val conversationId: String,
    val provider: String
)

object SimmuApiClient {
    private const val BASE_URL = "https://simmu.kirxt.xyz"

    fun pair(pairingCode: String, deviceName: String): String {
        val connection = openPublicConnection("/v1/pair", "POST")
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("pairing_code", pairingCode.trim())
                .put("device_name", deviceName)
            connection.outputStream.use { output ->
                output.write(payload.toString().toByteArray(Charsets.UTF_8))
            }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                throw IOException(if (status == 401) "Pairing code is invalid, expired, or temporarily rate-limited." else errorMessage(body, status))
            }
            val token = JSONObject(body).optString("device_token", "")
            if (token.length !in 32..128) throw IOException("The pairing server returned an invalid device credential.")
            return token
        } finally {
            connection.disconnect()
        }
    }

    fun verifyToken(token: String): String {
        val connection = openConnection("/v1/self", "GET", token)
        try {
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                throw IOException(errorMessage(body, status))
            }
            return "Connected to Simmu"
        } finally {
            connection.disconnect()
        }
    }

    fun sendSdcpHeartbeat(token: String, context: Context): String {
        val selfConnection = openConnection("/v1/self", "GET", token)
        val deviceName: String
        try {
            val status = selfConnection.responseCode
            val body = readBody(selfConnection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            deviceName = JSONObject(body).optString("device_name", "")
            if (deviceName.isBlank()) throw IOException("The Simmu server did not return this phone's registered device name.")
        } finally { selfConnection.disconnect() }

        val androidId = Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID)
            ?: throw IOException("Android did not provide a stable device identifier.")
        val deviceId = UUID.nameUUIDFromBytes(("simmu-sdcp-android:" + androidId).toByteArray(Charsets.UTF_8)).toString()
        val inventory = JSONObject()
            .put("hostname", Build.DEVICE)
            .put("os", "Android")
            .put("os_version", Build.VERSION.RELEASE)
            .put("architecture", Build.SUPPORTED_ABIS.firstOrNull() ?: "unknown")
            .put("agent_mode", "native_simmu_android_app")
            .put("adb_available", false)
            .put("android_manufacturer", Build.MANUFACTURER)
            .put("android_model", Build.MODEL)
            .put("android_sdk", Build.VERSION.SDK_INT)
            .put("connection_type", "android_app_network")
        val payload = JSONObject()
            .put("device_id", deviceId)
            .put("name", deviceName)
            .put("platform", "Android")
            .put("agent_version", "simmu-android-0.6.6")
            .put("inventory", inventory)
            .put("capabilities", org.json.JSONArray().put("native_android_app").put("device_inventory"))
        val connection = openConnection("/v1/sdcp/heartbeat", "POST", token)
        try {
            connection.doOutput = true
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optString("status", "online")
        } finally { connection.disconnect() }
    }
    fun chat(token: String, message: String, conversationId: String?, allowCloud: Boolean = false): SimmuChatResponse {
        val connection = openConnection("/v1/chat", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject().put("message", message).put("allow_cloud", allowCloud)
            if (!conversationId.isNullOrBlank()) {
                payload.put("conversation_id", conversationId)
            }
            connection.outputStream.use { output ->
                output.write(payload.toString().toByteArray(Charsets.UTF_8))
            }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                throw IOException(errorMessage(body, status))
            }
            val json = JSONObject(body)
            return SimmuChatResponse(
                text = json.optString("response", "Simmu returned an empty response."),
                conversationId = json.optString("conversation_id", conversationId.orEmpty()),
                provider = json.optString("provider", "unknown")
            )
        } finally {
            connection.disconnect()
        }
    }

    private fun openPublicConnection(path: String, method: String): HttpsURLConnection {
        val connection = URL(BASE_URL + path).openConnection() as? HttpsURLConnection
            ?: throw IOException("SIMMU requires a secure HTTPS connection.")
        connection.instanceFollowRedirects = false
        connection.requestMethod = method
        connection.connectTimeout = 8_000
        connection.readTimeout = 15_000
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        return connection
    }

    private fun openConnection(path: String, method: String, token: String): HttpURLConnection {
        val connection = URL(BASE_URL + path).openConnection() as? HttpsURLConnection
            ?: throw IOException("SIMMU requires a secure HTTPS connection.")
        connection.instanceFollowRedirects = false
        connection.requestMethod = method
        connection.connectTimeout = 8_000
        connection.readTimeout = 60_000
        connection.setRequestProperty("Accept", "application/json")
        connection.setRequestProperty("Authorization", "Bearer $token")
        if (method == "POST") {
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }
        return connection
    }

    private fun readBody(connection: HttpURLConnection, status: Int): String {
        val stream = if (status in 200..299) connection.inputStream else connection.errorStream
        return stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: "{}"
    }

    private fun errorMessage(body: String, status: Int): String {
        val detail = try {
            JSONObject(body).optString("error", "")
        } catch (_: Exception) {
            ""
        }
        return when (status) {
            401 -> "The S24 device token was rejected. Check the token in Simmu settings."
            403 -> if (detail == "possible_sensitive_or_identifying_data") "This message looks private or identifying, so Simmu blocked cloud sharing." else "This device is not allowed to use that Simmu action."
            else -> when (detail) {
                "cloud_approval_required" -> "KiratsPC is offline. Turn on 'Allow cloud fallback if PC is offline' to send a public question. Private chat history and memories stay local."
                "possible_sensitive_or_identifying_data" -> "This message looks private or identifying, so Simmu blocked cloud sharing."
                else -> if (detail.isNotBlank()) "Simmu API error: $detail" else "Simmu API returned HTTP $status."
            }
        }
    }
}

