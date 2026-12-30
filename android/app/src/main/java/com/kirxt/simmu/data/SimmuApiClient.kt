package com.kirxt.simmu.data

import android.content.Context
import android.os.Build
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.TimeZone
import java.util.UUID
import javax.net.ssl.HttpsURLConnection

data class SimmuStep(
    val title: String,
    val status: String, // done | in_progress | pending | failed
    val toolName: String = "",
    val argsSummary: String = "",
    val tier: String = "autonomous",
    val latencyMs: Long = 0L
)

data class IntegrationModule(
    val id: String,
    val name: String,
    val category: String,
    val description: String,
    val enabled: Boolean,
    val requiresNetwork: Boolean,
    val tier: String,
    val status: String,
    val configKeys: List<String>,
    val toolCount: Int,
    val latencyMs: Int = 0
)

data class IntegrationTestResult(
    val ok: Boolean,
    val id: String,
    val latencyMs: Int,
    val detail: String
)

data class SimmuChatProgress(
    val activeStatus: String,
    val steps: List<SimmuStep>,
    val done: Boolean
)

data class PendingFoAction(
    val actionId: String,
    val kind: String,
    val title: String,
    val mailbox: String,
    val recipient: String,
    val subject: String,
    val body: String,
    val summary: String
)

data class SimmuTaskNotification(
    val id: String,
    val title: String,
    val body: String,
    val conversationId: String,
    val category: String,
    val createdAt: String
)

data class ActiveCallStatus(
    val active: Boolean,
    val caller: String,
    val device: String,
    val mode: String,
    val companionHost: String = "100.86.4.2",
    val companionPort: Int = 18881
)

data class SimmuJobStep(
    val id: Long,
    val seq: Int,
    val kind: String,
    val title: String,
    val detail: String,
    val diffBadge: String,
    val status: String,
    val createdAt: Double
)

data class SimmuJobTimeline(
    val ok: Boolean,
    val jobId: String,
    val title: String,
    val status: String,
    val elapsedSec: Int,
    val stepCount: Int,
    val doneCount: Int,
    val steps: List<SimmuJobStep>,
    val resultSummary: String
)

data class WajoFoStatus(
    val connected: Boolean,
    val toolCount: Int,
    val tools: List<String>
)

data class SimmuPresence(
    val mode: String, // "home" | "away"
    val callRouteLabel: String
)

data class OsintToolStatus(
    val id: String,
    val name: String,
    val available: Boolean,
    val detail: String = ""
)

data class SimmuOsintStatus(
    val tools: List<OsintToolStatus>,
    val numverifyConfigured: Boolean,
    val summary: String = ""
)

data class CloudConnectorInfo(
    val id: String,
    val name: String,
    val category: String,
    val configured: Boolean,
    val source: String,
    val needsKey: Boolean,
    val keyHint: String,
    val setupSteps: String,
    val description: String,
    val models: List<String>
)

data class SimmuServerAlert(
    val id: String,
    val source: String,
    val title: String,
    val body: String,
    val severity: String
)

data class SimmuImageAttachment(
    val name: String,
    val mimeType: String,
    val dataBase64: String
)

data class SimmuChatResponse(
    val text: String,
    val conversationId: String,
    val provider: String,
    val model: String = "",
    val fallbackUsed: Boolean = false,
    val steps: List<SimmuStep> = emptyList(),
    val pendingConfirmation: PendingFoAction? = null,
    val liveJobId: String? = null
)

data class SimmuDevice(
    val deviceId: String,
    val name: String,
    val platform: String,
    val agentVersion: String,
    val status: String,
    val trustMode: String
)

data class SimmuDevicesResult(
    val devices: List<SimmuDevice>,
    val executionMode: String
)

data class SimmuPermissionsResult(
    val safeMode: Boolean,
    val lockdown: Boolean,
    val autonomyActive: Boolean,
    val capabilities: List<Pair<String, Boolean>>,
    val rawSummary: String
)

data class SimmuApproval(
    val id: String,
    val source: String,
    val actionType: String,
    val summary: String,
    val status: String,
    val requester: String
)

data class EncryptedVaultRecord(
    val recordId: String,
    val ciphertext: String,
    val nonce: String,
    val algorithm: String = "AES-256-GCM",
    val keyVersion: Int = 1
)

data class OAuthAccount(
    val id: String,
    val provider: String,
    val email: String,
    val displayName: String = "",
    val scopes: List<String> = emptyList()
)

object SimmuApiClient {
    const val BASE_URL = "https://simmu.kirxt.xyz"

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
                throw IOException(
                    if (status == 401) "Pairing code is invalid, expired, or temporarily rate-limited."
                    else errorMessage(body, status)
                )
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

    fun syncAssistantPersona(token: String) {
        val connection = openConnection("/v1/self", "PATCH", token)
        try {
            connection.doOutput = true
            val identity = JSONObject()
                .put("owner_name", "Kirat")
                .put("preferred_address", "Kirat")
                .put("avoid_nicknames", JSONArray().put("jaan").put("Rajkirat Singh"))
                .put(
                    "tone",
                    "warm, lively, playfully teasing, flirty, and romantically caring Punjabi companion — uses cute nakhre/mock-scolding that melts into genuine care ('Oye hoye', 'Hain?', 'Hayeee', 'Aaya vadda', 'Chal koi na', 'Maaf kita tenu'), natural giggles and reactions, adapts to Kirat's mood (comforting when stressed, playful/flirty when casual); never robotic"
                )
                .put("language_ratio", "Text/Chat: English or Roman Punjabi (Latin script, feminine grammar); Simmu Live voice: spoken Punjabi")
            val payload = JSONObject().put("identity", identity)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            readBody(connection, status)
        } catch (_: Exception) {
            // Non-fatal if backend ignores optional identity fields
        } finally {
            connection.disconnect()
        }
    }

    fun sendSdcpHeartbeat(token: String, context: Context): List<JSONObject> {
        val selfConnection = openConnection("/v1/self", "GET", token)
        val deviceName: String
        try {
            val status = selfConnection.responseCode
            val body = readBody(selfConnection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            deviceName = JSONObject(body).optString("device_name", "")
            if (deviceName.isBlank()) throw IOException("The Simmu server did not return this phone's registered device name.")
        } finally {
            selfConnection.disconnect()
        }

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
            .put("agent_version", "simmu-android-1.1.2")
            .put("inventory", inventory)
            .put("capabilities", JSONArray().put("native_android_app").put("device_inventory").put("phone.call"))
        val connection = openConnection("/v1/sdcp/heartbeat", "POST", token)
        try {
            connection.doOutput = true
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            val json = JSONObject(body)
            val pending = mutableListOf<JSONObject>()
            val arr = json.optJSONArray("pending_commands") ?: JSONArray()
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.let { pending.add(it) }
            }
            return pending
        } finally {
            connection.disconnect()
        }
    }

    fun chat(
        token: String,
        message: String,
        conversationId: String?,
        allowCloud: Boolean = true,
        mode: String = "reasoning",
        provider: String = "auto",
        strictProvider: Boolean = false,
        requestId: String? = null,
        images: List<SimmuImageAttachment> = emptyList()
    ): SimmuChatResponse {
        val connection = openConnection("/v1/chat", "POST", token)
        connection.readTimeout = 240_000
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("message", message)
                .put("allow_cloud", allowCloud)
                .put("mode", mode)
                .put("provider", provider)
                .put("strict_provider", strictProvider)
                .put("timezone", TimeZone.getDefault().id)
            if (!conversationId.isNullOrBlank()) {
                payload.put("conversation_id", conversationId)
            }
            if (!requestId.isNullOrBlank()) {
                payload.put("request_id", requestId)
            }
            if (images.isNotEmpty()) {
                val arr = JSONArray()
                images.forEach { img ->
                    arr.put(
                        JSONObject()
                            .put("name", img.name)
                            .put("mime_type", img.mimeType)
                            .put("data_base64", img.dataBase64)
                    )
                }
                payload.put("images", arr)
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
            val stepsArr = json.optJSONArray("steps") ?: JSONArray()
            val parsedSteps = mutableListOf<SimmuStep>()
            for (i in 0 until stepsArr.length()) {
                val obj = stepsArr.optJSONObject(i) ?: continue
                parsedSteps.add(
                    SimmuStep(
                        title = obj.optString("title", ""),
                        status = obj.optString("status", "done"),
                        toolName = obj.optString("tool_name", obj.optString("title", "")),
                        tier = obj.optString("tier", "autonomous"),
                        latencyMs = obj.optLong("latency_ms", 0L)
                    )
                )
            }
            val pendingObj = json.optJSONObject("pending_confirmation")
            val pendingAction = if (pendingObj != null && pendingObj.optString("action_id").isNotBlank()) {
                PendingFoAction(
                    actionId = pendingObj.optString("action_id", ""),
                    kind = pendingObj.optString("kind", "action"),
                    title = pendingObj.optString("title", "Confirm Action"),
                    mailbox = pendingObj.optString("mailbox", ""),
                    recipient = pendingObj.optString("recipient", ""),
                    subject = pendingObj.optString("subject", ""),
                    body = pendingObj.optString("body", ""),
                    summary = pendingObj.optString("summary", "")
                )
            } else null
            val liveJobId = json.optString("live_job_id", "").ifBlank {
                json.optString("job_id", "")
            }.takeIf { it.isNotBlank() }
            return SimmuChatResponse(
                text = json.optString("response", "Simmu returned an empty response."),
                conversationId = json.optString("conversation_id", conversationId.orEmpty()),
                provider = json.optString("provider", "unknown"),
                model = json.optString("model", ""),
                fallbackUsed = json.optBoolean("fallback_used", false),
                steps = parsedSteps,
                pendingConfirmation = pendingAction,
                liveJobId = liveJobId
            )
        } finally {
            connection.disconnect()
        }
    }

    fun getChatProgress(token: String, requestId: String): SimmuChatProgress {
        val json = getJson("/v1/chat/progress/$requestId", token)
        val arr = json.optJSONArray("steps") ?: JSONArray()
        val steps = mutableListOf<SimmuStep>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            steps.add(SimmuStep(obj.optString("title", ""), obj.optString("status", "done")))
        }
        return SimmuChatProgress(
            activeStatus = json.optString("active_status", "Thinking…"),
            steps = steps,
            done = json.optBoolean("done", false)
        )
    }

    fun getServerAlerts(token: String): List<SimmuServerAlert> {
        val json = getJson("/v1/alerts", token)
        val arr = json.optJSONArray("alerts") ?: JSONArray()
        val list = mutableListOf<SimmuServerAlert>()
        for (i in 0 until arr.length()) {
            val obj = arr.optJSONObject(i) ?: continue
            val id = obj.optString("id", "")
            if (id.isNotBlank()) {
                list.add(
                    SimmuServerAlert(
                        id = id,
                        source = obj.optString("source", "Simmu"),
                        title = obj.optString("title", "Alert"),
                        body = obj.optString("body", ""),
                        severity = obj.optString("severity", "info")
                    )
                )
            }
        }
        return list
    }

    fun dismissServerAlert(token: String, id: String) {
        val connection = openConnection("/v1/alerts/dismiss", "POST", token)
        try {
            connection.doOutput = true
            connection.outputStream.use { it.write(JSONObject().put("id", id).toString().toByteArray(Charsets.UTF_8)) }
            readBody(connection, connection.responseCode)
        } finally {
            connection.disconnect()
        }
    }

    fun getTavilyStatus(token: String): Boolean {
        val json = getJson("/v1/integrations/tavily/status", token)
        return json.optBoolean("configured", false)
    }

    fun saveTavilyKey(token: String, apiKey: String): Boolean {
        val connection = openConnection("/v1/integrations/tavily/key", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject().put("api_key", apiKey.trim())
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                val msg = runCatching { JSONObject(body).optString("error", "") }.getOrDefault("")
                throw IOException(if (msg.isNotBlank()) msg else errorMessage(body, status))
            }
            return JSONObject(body).optBoolean("verified", true)
        } finally {
            connection.disconnect()
        }
    }

    fun getPresence(token: String): SimmuPresence {
        val json = getJson("/v1/presence", token)
        val rawMode = json.optString("mode", json.optString("presence", "home")).trim().lowercase()
        val mode = if (rawMode == "away") "away" else "home"
        val label = if (mode == "home") "S24 Dialer (Home)" else "Wajo Fo (Away)"
        return SimmuPresence(mode = mode, callRouteLabel = label)
    }

    fun setPresence(token: String, mode: String): SimmuPresence {
        val normalized = if (mode.trim().equals("away", ignoreCase = true)) "away" else "home"
        val connection = openConnection("/v1/presence", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject().put("mode", normalized)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            val json = runCatching { JSONObject(body) }.getOrElse { JSONObject() }
            val returnedMode = json.optString("mode", normalized).trim().lowercase()
            val finalMode = if (returnedMode == "away") "away" else "home"
            return SimmuPresence(
                mode = finalMode,
                callRouteLabel = if (finalMode == "home") "S24 Dialer (Home)" else "Wajo Fo (Away)"
            )
        } finally {
            connection.disconnect()
        }
    }

    fun getOsintStatus(token: String): SimmuOsintStatus {
        val json = getJson("/v1/osint/status", token)
        val tools = mutableListOf<OsintToolStatus>()
        var numverifyConfigured = json.optBoolean("numverify_configured", false)

        val toolsObj = json.optJSONObject("tools")
        val toolsArr = json.optJSONArray("tools")
        if (toolsObj != null) {
            val keys = toolsObj.keys()
            while (keys.hasNext()) {
                val key = keys.next()
                val sub = toolsObj.optJSONObject(key)
                if (sub != null) {
                    val avail = sub.optBoolean("available", sub.optBoolean("enabled", sub.optBoolean("configured", false)))
                    val detail = sub.optString("detail", sub.optString("status", sub.optString("description", "")))
                    val name = sub.optString("name", key.replace("_", " ").replaceFirstChar { it.uppercase() })
                    tools.add(OsintToolStatus(id = key, name = name, available = avail, detail = detail))
                    if (key.equals("numverify", ignoreCase = true) && (avail || sub.optBoolean("configured", false))) {
                        numverifyConfigured = true
                    }
                } else {
                    val avail = toolsObj.optBoolean(key, false)
                    tools.add(
                        OsintToolStatus(
                            id = key,
                            name = key.replace("_", " ").replaceFirstChar { it.uppercase() },
                            available = avail
                        )
                    )
                    if (key.equals("numverify", ignoreCase = true) && avail) {
                        numverifyConfigured = true
                    }
                }
            }
        } else if (toolsArr != null) {
            for (i in 0 until toolsArr.length()) {
                val item = toolsArr.optJSONObject(i)
                if (item != null) {
                    val id = item.optString("id", item.optString("name", "tool_$i"))
                    val name = item.optString("name", id.replace("_", " ").replaceFirstChar { it.uppercase() })
                    val avail = item.optBoolean("available", item.optBoolean("enabled", item.optBoolean("configured", true)))
                    val detail = item.optString("detail", item.optString("status", ""))
                    tools.add(OsintToolStatus(id = id, name = name, available = avail, detail = detail))
                    if (id.equals("numverify", ignoreCase = true) && (avail || item.optBoolean("configured", false))) {
                        numverifyConfigured = true
                    }
                } else {
                    val name = toolsArr.optString(i, "")
                    if (name.isNotBlank()) {
                        tools.add(OsintToolStatus(id = name.lowercase(), name = name, available = true))
                    }
                }
            }
        }
        val numverifyObj = json.optJSONObject("numverify")
        if (numverifyObj != null && (numverifyObj.optBoolean("configured", false) || numverifyObj.optBoolean("available", false))) {
            numverifyConfigured = true
        }
        if (tools.isEmpty()) {
            val prettyNames = mapOf(
                "phonenumbers" to "Phone Number Parser",
                "dnspython" to "DNS / MX / TXT Lookup",
                "crtsh" to "crt.sh Certificates",
                "ip_rdap" to "IP / RDAP Lookup",
                "wayback_cdx" to "Wayback Machine CDX",
                "exiftool" to "EXIF Metadata Inspector"
            )
            val topKeys = json.keys()
            while (topKeys.hasNext()) {
                val k = topKeys.next()
                if (k == "numverify_configured" || k == "summary") continue
                val value = json.opt(k)
                if (value is Boolean) {
                    tools.add(
                        OsintToolStatus(
                            id = k,
                            name = prettyNames[k] ?: k.replace("_", " ").replaceFirstChar { it.uppercase() },
                            available = value
                        )
                    )
                }
            }
        }
        return SimmuOsintStatus(
            tools = tools,
            numverifyConfigured = numverifyConfigured,
            summary = json.optString("summary", "")
        )
    }

    fun saveNumverifyKey(token: String, apiKey: String): Boolean {
        val connection = openConnection("/v1/integrations/numverify/key", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject().put("api_key", apiKey.trim())
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                val msg = runCatching {
                    val obj = JSONObject(body)
                    obj.optString("error", "").ifBlank { obj.optString("detail", "") }
                }.getOrDefault("")
                throw IOException(if (msg.isNotBlank()) msg else errorMessage(body, status))
            }
            val json = runCatching { JSONObject(body) }.getOrElse { JSONObject() }
            return json.optBoolean("verified", json.optBoolean("ok", true))
        } finally {
            connection.disconnect()
        }
    }

    fun runOsintExifLookup(token: String, filename: String, contentBase64: String): String {
        val connection = openConnection("/v1/osint/lookup", "POST", token)
        connection.readTimeout = 45_000
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("kind", "exif")
                .put("filename", filename)
                .put("content_base64", contentBase64)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            val json = runCatching { JSONObject(body) }.getOrNull() ?: return body
            val summary = json.optString("summary", "").trim()
            val resultObj = json.optJSONObject("result") ?: json.optJSONObject("exif") ?: json.optJSONObject("metadata")
            return buildString {
                if (summary.isNotBlank()) {
                    appendLine(summary)
                    appendLine()
                }
                if (resultObj != null) {
                    append(resultObj.toString(2))
                } else {
                    append(json.toString(2))
                }
            }.trim()
        } finally {
            connection.disconnect()
        }
    }

    fun getWajoFoStatus(token: String): WajoFoStatus {
        val json = getJson("/v1/mcp/wajo-fo/status", token)
        val arr = json.optJSONArray("tools") ?: JSONArray()
        val tools = mutableListOf<String>()
        for (i in 0 until arr.length()) {
            val s = arr.optString(i, "")
            if (s.isNotBlank()) tools.add(s)
        }
        return WajoFoStatus(
            connected = json.optBoolean("connected", false),
            toolCount = json.optInt("tool_count", tools.size),
            tools = tools
        )
    }

    fun getCloudConnectorsStatus(token: String): List<CloudConnectorInfo> {
        val json = getJson("/v1/integrations/cloud/status", token)
        val arr = json.optJSONArray("connectors") ?: JSONArray()
        val out = mutableListOf<CloudConnectorInfo>()
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i) ?: continue
            val modelsArr = item.optJSONArray("models") ?: JSONArray()
            val models = mutableListOf<String>()
            for (j in 0 until modelsArr.length()) {
                val m = modelsArr.optString(j, "")
                if (m.isNotBlank()) models.add(m)
            }
            out.add(
                CloudConnectorInfo(
                    id = item.optString("id", ""),
                    name = item.optString("name", ""),
                    category = item.optString("category", "llm"),
                    configured = item.optBoolean("configured", false),
                    source = item.optString("source", "none"),
                    needsKey = item.optBoolean("needs_key", true),
                    keyHint = item.optString("key_hint", "Paste API key"),
                    setupSteps = item.optString("setup_steps", ""),
                    description = item.optString("description", ""),
                    models = models
                )
            )
        }
        return out
    }

    fun saveCloudConnectorKey(token: String, connectorId: String, apiKey: String): String {
        val connection = openConnection("/v1/integrations/cloud/key", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("connector", connectorId)
                .put("api_key", apiKey)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                val detail = runCatching { JSONObject(body).optString("error", "") }.getOrDefault("")
                throw IOException(detail.ifBlank { errorMessage(body, status) })
            }
            val res = runCatching { JSONObject(body) }.getOrNull()
            return res?.optString("detail", "")?.ifBlank { "Verified & connected!" } ?: "Verified & connected!"
        } finally {
            connection.disconnect()
        }
    }

    fun getWajoFoAuthUrl(token: String): String {
        val connection = openConnection("/v1/mcp/wajo-fo/auth-url", "POST", token)
        try {
            connection.doOutput = true
            connection.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optString("auth_url", "")
        } finally {
            connection.disconnect()
        }
    }

    fun disconnectWajoFo(token: String) {
        val connection = openConnection("/v1/mcp/wajo-fo/disconnect", "POST", token)
        try {
            connection.doOutput = true
            connection.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
        } finally {
            connection.disconnect()
        }
    }

    fun confirmWajoFoAction(
        token: String,
        actionId: String,
        approve: Boolean,
        mailbox: String? = null,
        subject: String? = null,
        bodyText: String? = null,
        requestId: String? = null
    ): String {
        val connection = openConnection("/v1/mcp/wajo-fo/confirm", "POST", token)
        connection.readTimeout = 240_000
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("action_id", actionId)
                .put("approve", approve)
            if (mailbox != null) payload.put("mailbox", mailbox)
            if (subject != null) payload.put("subject", subject)
            if (bodyText != null) payload.put("body", bodyText)
            if (!requestId.isNullOrBlank()) payload.put("request_id", requestId)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optString("message", if (approve) "Sent via Wajo Fo." else "Cancelled.")
        } finally {
            connection.disconnect()
        }
    }

    /**
     * Dispatches an autonomous Homelab, KiratsPC, or Antigravity self-update / command task
     * directly through the paired Simmu backend without relying on third-party bots.
     */
    fun dispatchAutonomousBackendTask(
        token: String,
        target: String,
        title: String,
        instructions: String,
        autoConfirm: Boolean = true
    ): String {
        val cleanTarget = when (target.trim().lowercase()) {
            "pc", "kirats_pc", "kiratspc", "windows", "desktop" -> "kirats_pc"
            "antigravity", "agy", "self_update", "self-update" -> "kirats_pc"
            else -> "homelab"
        }
        val machineLabel = if (cleanTarget == "kirats_pc") "KiratsPC (Antigravity)" else "Homelab"
        val prompt = buildString {
            append("AUTONOMOUS EXECUTION REQUEST [target=$cleanTarget, backend=antigravity]: ")
            if (title.isNotBlank()) append("Title: $title. ")
            append("Execute this directly on $machineLabel without delegating to Wajo Fo: $instructions")
        }
        val chatRes = chat(
            token = token,
            message = prompt,
            conversationId = null,
            allowCloud = true,
            mode = "reasoning",
            provider = "auto"
        )
        val pending = chatRes.pendingConfirmation
        if (autoConfirm && pending != null && pending.actionId.isNotBlank()) {
            return runCatching {
                confirmWajoFoAction(
                    token = token,
                    actionId = pending.actionId,
                    approve = true,
                    mailbox = cleanTarget,
                    subject = title.ifBlank { pending.subject },
                    bodyText = instructions.ifBlank { pending.body }
                )
            }.getOrElse { chatRes.text }
        }
        return chatRes.text
    }

    fun getDevices(token: String): SimmuDevicesResult {
        val json = getJson("/v1/sdcp/devices", token)
        val array = json.optJSONArray("devices") ?: JSONArray()
        val list = mutableListOf<SimmuDevice>()
        for (i in 0 until array.length()) {
            val item = array.optJSONObject(i) ?: continue
            list.add(
                SimmuDevice(
                    deviceId = item.optString("device_id", ""),
                    name = item.optString("name", "Unnamed device"),
                    platform = item.optString("platform", "Unknown"),
                    agentVersion = item.optString("agent_version", "-"),
                    status = item.optString("status", "unknown"),
                    trustMode = item.optString("trust_mode", "device")
                )
            )
        }
        return SimmuDevicesResult(
            devices = list,
            executionMode = json.optString("execution_mode", "unknown")
        )
    }

    fun getPermissions(token: String): SimmuPermissionsResult {
        val json = getJson("/v1/permissions", token)
        val safeMode = json.optBoolean("safe_mode", json.optJSONObject("policy")?.optBoolean("safe_mode", true) ?: true)
        val lockdown = json.optBoolean("lockdown", json.optJSONObject("policy")?.optBoolean("lockdown", false) ?: false)
        val autonomyObj = json.optJSONObject("autonomy")
        val autonomyActive = autonomyObj?.optBoolean("active", false) ?: false
        val caps = mutableListOf<Pair<String, Boolean>>()
        val capArray = json.optJSONArray("capabilities")
        if (capArray != null) {
            for (i in 0 until capArray.length()) {
                val obj = capArray.optJSONObject(i)
                if (obj != null) {
                    val id = obj.optString("id", obj.optString("name", ""))
                    if (id.isNotBlank()) caps.add(id to obj.optBoolean("enabled", false))
                } else {
                    val s = capArray.optString(i, "")
                    if (s.isNotBlank()) caps.add(s to true)
                }
            }
        } else {
            val capObj = json.optJSONObject("capabilities")
            if (capObj != null) {
                val keys = capObj.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    caps.add(k to capObj.optBoolean(k, false))
                }
            }
        }
        val summary = json.optString("enforcement", json.optString("operating_mode", "approval_gated"))
        return SimmuPermissionsResult(
            safeMode = safeMode,
            lockdown = lockdown,
            autonomyActive = autonomyActive,
            capabilities = caps,
            rawSummary = summary
        )
    }

    fun getApprovals(token: String): List<SimmuApproval> {
        val results = mutableListOf<SimmuApproval>()
        runCatching {
            val json = getJson("/v1/approvals", token)
            val arr = json.optJSONArray("approvals") ?: JSONArray()
            for (i in 0 until arr.length()) {
                val item = arr.optJSONObject(i) ?: continue
                results.add(
                    SimmuApproval(
                        id = item.opt("id")?.toString().orEmpty(),
                        source = "simmu",
                        actionType = item.optString("action_type", "action"),
                        summary = item.optString("summary", "Pending approval"),
                        status = item.optString("status", "pending"),
                        requester = item.optString("requester", "device")
                    )
                )
            }
        }
        runCatching {
            val json = getJson("/v1/desktop/approvals", token)
            val arr = json.optJSONArray("approvals") ?: JSONArray()
            for (i in 0 until arr.length()) {
                val item = arr.optJSONObject(i) ?: continue
                results.add(
                    SimmuApproval(
                        id = item.opt("id")?.toString().orEmpty(),
                        source = "desktop",
                        actionType = item.optString("action", "desktop.action"),
                        summary = item.optString("summary", item.optString("action", "Desktop action")),
                        status = item.optString("state", item.optString("status", "pending")),
                        requester = "KiratsPC"
                    )
                )
            }
        }
        return results
    }

    fun decideApproval(token: String, id: String, decision: String): String {
        val connection = openConnection("/v1/approvals/$id", "PATCH", token)
        try {
            connection.doOutput = true
            val payload = JSONObject().put("decision", decision)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) {
                throw IOException(
                    if (status == 403 || status == 401)
                        "Backend requires owner/admin approval permission (we'll unlock in-app S24 approval on Day 3)."
                    else errorMessage(body, status)
                )
            }
            return "Approval #$id marked as $decision."
        } finally {
            connection.disconnect()
        }
    }

    fun getVaultRecords(token: String): List<EncryptedVaultRecord> {
        val json = getJson("/v1/vault/records", token)
        val arr = json.optJSONArray("records") ?: JSONArray()
        val list = mutableListOf<EncryptedVaultRecord>()
        for (i in 0 until arr.length()) {
            val item = arr.optJSONObject(i) ?: continue
            val id = item.optString("record_id", "")
            val ct = item.optString("ciphertext", "")
            val nonce = item.optString("nonce", "")
            if (id.isNotBlank() && ct.isNotBlank() && nonce.isNotBlank()) {
                list.add(
                    EncryptedVaultRecord(
                        recordId = id,
                        ciphertext = ct,
                        nonce = nonce,
                        algorithm = item.optString("algorithm", "AES-256-GCM"),
                        keyVersion = item.optInt("key_version", 1)
                    )
                )
            }
        }
        return list
    }

    fun saveVaultRecord(token: String, record: EncryptedVaultRecord) {
        val connection = openConnection("/v1/vault/records", "POST", token)
        try {
            connection.doOutput = true
            val payload = JSONObject()
                .put("record_id", record.recordId)
                .put("ciphertext", record.ciphertext)
                .put("nonce", record.nonce)
                .put("algorithm", record.algorithm)
                .put("key_version", record.keyVersion)
            connection.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
        } finally {
            connection.disconnect()
        }
    }

    private fun getJson(path: String, token: String): JSONObject {
        val connection = openConnection(path, "GET", token)
        try {
            val status = connection.responseCode
            val body = readBody(connection, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body)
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
        if (method == "POST" || method == "PATCH") {
            connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }
        return connection
    }

    fun getIntegrations(token: String): List<IntegrationModule> {
        val conn = openConnection("/api/integrations", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            val arr = JSONObject(body).optJSONArray("modules") ?: JSONArray()
            val out = mutableListOf<IntegrationModule>()
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                val keysArr = obj.optJSONArray("config_keys") ?: JSONArray()
                val keys = (0 until keysArr.length()).map { keysArr.optString(it) }.filter { it.isNotBlank() }
                out.add(
                    IntegrationModule(
                        id = obj.optString("id"),
                        name = obj.optString("name"),
                        category = obj.optString("category"),
                        description = obj.optString("description"),
                        enabled = obj.optBoolean("enabled", true),
                        requiresNetwork = obj.optBoolean("requires_network", true),
                        tier = obj.optString("tier", "autonomous"),
                        status = obj.optString("status", "connected"),
                        configKeys = keys,
                        toolCount = obj.optInt("tool_count", 0),
                        latencyMs = obj.optInt("latency_ms", 0)
                    )
                )
            }
            return out
        } finally {
            conn.disconnect()
        }
    }

    fun toggleIntegration(token: String, moduleId: String, enabled: Boolean): Boolean {
        val conn = openConnection("/api/integrations/$moduleId/toggle", "POST", token)
        try {
            conn.doOutput = true
            conn.outputStream.use { it.write(JSONObject().put("enabled", enabled).toString().toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optBoolean("enabled", enabled)
        } finally {
            conn.disconnect()
        }
    }

    fun testIntegration(token: String, moduleId: String): IntegrationTestResult {
        val conn = openConnection("/api/integrations/$moduleId/test", "POST", token)
        try {
            conn.doOutput = true
            conn.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            val obj = JSONObject(body)
            return IntegrationTestResult(
                ok = obj.optBoolean("ok", false),
                id = obj.optString("id", moduleId),
                latencyMs = obj.optInt("latency_ms", 0),
                detail = obj.optString("detail", "")
            )
        } finally {
            conn.disconnect()
        }
    }

    fun saveIntegrationConfig(token: String, moduleId: String, config: Map<String, String>): Boolean {
        val conn = openConnection("/api/integrations/$moduleId/config", "POST", token)
        try {
            conn.doOutput = true
            val cfgJson = JSONObject()
            config.forEach { (k, v) -> cfgJson.put(k, v) }
            val payload = JSONObject().put("config", cfgJson).toString()
            conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optBoolean("ok", false)
        } finally {
            conn.disconnect()
        }
    }

    fun confirmAgentAction(token: String, actionId: String, approved: Boolean): JSONObject {
        val conn = openConnection("/api/agent/confirm/$actionId", "POST", token)
        try {
            conn.doOutput = true
            val payload = JSONObject().put("approved", approved).toString()
            conn.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body)
        } finally {
            conn.disconnect()
        }
    }

    fun cancelAgentRun(token: String, requestId: String): Boolean {
        val conn = openConnection("/api/agent/cancel/$requestId", "POST", token)
        try {
            conn.doOutput = true
            conn.outputStream.use { it.write("{}".toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body).optBoolean("cancelled", true)
        } finally {
            conn.disconnect()
        }
    }

    fun getConnectedOAuthAccounts(token: String): List<OAuthAccount> {
        val conn = openConnection("/api/oauth/accounts", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return emptyList()
            val arr = JSONObject(body).optJSONArray("accounts") ?: JSONArray()
            val out = mutableListOf<OAuthAccount>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val scopesArr = obj.optJSONArray("scopes") ?: JSONArray()
                val scopes = (0 until scopesArr.length()).mapNotNull { scopesArr.optString(it, null) }
                out.add(
                    OAuthAccount(
                        id = obj.optString("id", obj.optString("account_id", "")),
                        provider = obj.optString("provider", "").lowercase(),
                        email = obj.optString("email", obj.optString("username", "")),
                        displayName = obj.optString("display_name", obj.optString("name", "")),
                        scopes = scopes
                    )
                )
            }
            return out.filter { it.id.isNotBlank() || it.email.isNotBlank() }
        } finally {
            conn.disconnect()
        }
    }

    fun getOAuthStartUrl(provider: String, token: String = ""): String {
        val clean = provider.trim().lowercase()
        val base = "$BASE_URL/api/oauth/$clean/start"
        return if (token.isNotBlank()) {
            "$base?token=${java.net.URLEncoder.encode(token, "UTF-8")}"
        } else {
            base
        }
    }

    fun disconnectOAuthAccount(token: String, accountId: String): Boolean {
        val encoded = java.net.URLEncoder.encode(accountId, "UTF-8")
        val conn = openConnection("/api/oauth/accounts/$encoded", "DELETE", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return true
        } finally {
            conn.disconnect()
        }
    }

    fun getUnseenNotifications(token: String): List<SimmuTaskNotification> {
        val conn = openConnection("/api/notifications/unseen", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return emptyList()
            val arr = JSONObject(body).optJSONArray("items") ?: JSONArray()
            val out = mutableListOf<SimmuTaskNotification>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val id = obj.optString("id", "").trim()
                if (id.isBlank()) continue
                out.add(
                    SimmuTaskNotification(
                        id = id,
                        title = obj.optString("title", "Simmu Update"),
                        body = obj.optString("body", ""),
                        conversationId = obj.optString("conversation_id", ""),
                        category = obj.optString("category", "task_complete"),
                        createdAt = obj.optString("created_at", "")
                    )
                )
            }
            return out
        } finally {
            conn.disconnect()
        }
    }

    fun markNotificationsSeen(
        token: String,
        ids: List<String>? = null,
        conversationId: String? = null
    ): Int {
        val payload = JSONObject()
        if (!ids.isNullOrEmpty()) {
            val arr = JSONArray()
            ids.forEach { arr.put(it) }
            payload.put("ids", arr)
        }
        if (!conversationId.isNullOrBlank()) {
            payload.put("conversation_id", conversationId)
        }
        val conn = openConnection("/api/notifications/seen", "POST", token)
        try {
            conn.doOutput = true
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return 0
            return JSONObject(body).optInt("updated", 0)
        } finally {
            conn.disconnect()
        }
    }

    fun getPermissionLevel(token: String): Int {
        val conn = openConnection("/v1/permissions", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return 2
            val obj = JSONObject(body)
            return obj.optInt("level", obj.optJSONObject("permission")?.optInt("level", 2) ?: 2).coerceIn(1, 4)
        } finally {
            conn.disconnect()
        }
    }

    fun setPermissionLevel(token: String, level: Int): Boolean {
        val conn = openConnection("/v1/permissions", "PUT", token)
        try {
            conn.doOutput = true
            val payload = JSONObject().put("level", level.coerceIn(1, 4))
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            readBody(conn, status)
            return status in 200..299
        } finally {
            conn.disconnect()
        }
    }

    fun runLiveTask(
        token: String,
        task: String,
        confirmed: Boolean,
        conversationId: String = ""
    ): JSONObject {
        val conn = openConnection("/api/live/task", "POST", token)
        try {
            conn.doOutput = true
            val payload = JSONObject()
                .put("task", task)
                .put("confirm_granted", confirmed)
            if (conversationId.isNotBlank()) payload.put("conversation_id", conversationId)
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) throw IOException(errorMessage(body, status))
            return JSONObject(body)
        } finally {
            conn.disconnect()
        }
    }

    fun getActiveCallStatus(token: String): ActiveCallStatus? {
        val conn = openConnection("/api/simmu-mail/active-call", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return null
            val obj = JSONObject(body)
            val active = obj.optBoolean("active_call", obj.optBoolean("active", false))
            return ActiveCallStatus(
                active = active,
                caller = obj.optString("caller", obj.optString("caller_name", "")),
                device = obj.optString("device", "oneplus"),
                mode = obj.optString("mode", "simmu"),
                companionHost = obj.optString("companion_host", "100.86.4.2"),
                companionPort = obj.optInt("companion_port", 18881)
            )
        } finally {
            conn.disconnect()
        }
    }

    fun setCallControl(token: String, mode: String, muteSimmu: Boolean = false): Boolean {
        val conn = openConnection("/api/simmu-mail/call-control", "POST", token)
        try {
            conn.doOutput = true
            val payload = JSONObject().put("mode", mode).put("mute_simmu", muteSimmu)
            conn.outputStream.use { it.write(payload.toString().toByteArray(Charsets.UTF_8)) }
            val status = conn.responseCode
            readBody(conn, status)
            return status in 200..299
        } finally {
            conn.disconnect()
        }
    }

    fun getJobTimeline(token: String, jobId: String): SimmuJobTimeline? {
        val encoded = java.net.URLEncoder.encode(jobId, "UTF-8")
        val conn = openConnection("/api/antigravity/jobs/$encoded/steps", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return null
            val obj = JSONObject(body)
            if (!obj.optBoolean("ok", false)) return null
            val arr = obj.optJSONArray("steps") ?: JSONArray()
            val steps = mutableListOf<SimmuJobStep>()
            for (i in 0 until arr.length()) {
                val s = arr.optJSONObject(i) ?: continue
                steps.add(
                    SimmuJobStep(
                        id = s.optLong("id", i.toLong()),
                        seq = s.optInt("seq", i + 1),
                        kind = s.optString("kind", "info"),
                        title = s.optString("title", "Working…"),
                        detail = s.optString("detail", ""),
                        diffBadge = s.optString("diff_badge", ""),
                        status = s.optString("status", "done"),
                        createdAt = s.optDouble("created_at", 0.0)
                    )
                )
            }
            return SimmuJobTimeline(
                ok = true,
                jobId = obj.optString("job_id", jobId),
                title = obj.optString("title", "Background Job"),
                status = obj.optString("status", "running"),
                elapsedSec = obj.optInt("elapsed_sec", 0),
                stepCount = obj.optInt("step_count", steps.size),
                doneCount = obj.optInt("done_count", steps.count { it.status == "done" }),
                steps = steps,
                resultSummary = obj.optString("result_summary", "")
            )
        } finally {
            conn.disconnect()
        }
    }

    fun getConversationMessages(token: String, conversationId: String): List<ChatLine> {
        val encoded = java.net.URLEncoder.encode(conversationId, "UTF-8")
        val conn = openConnection("/v1/conversations/$encoded", "GET", token)
        try {
            val status = conn.responseCode
            val body = readBody(conn, status)
            if (status !in 200..299) return emptyList()
            val arr = JSONObject(body).optJSONArray("messages") ?: JSONArray()
            val out = mutableListOf<ChatLine>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                val role = obj.optString("role", "")
                val content = obj.optString("content", "")
                if (content.isBlank()) continue
                val speaker = if (role == "user") "You" else "Simmu"
                val meta = obj.optString("provider", "").takeIf { role != "user" && it.isNotBlank() } ?: ""
                out.add(ChatLine(speaker, content, meta))
            }
            return out
        } finally {
            conn.disconnect()
        }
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
            401 -> "The S24 device token was rejected. Check your connection in Settings."
            403 -> if (detail == "possible_sensitive_or_identifying_data")
                "This message looks private or identifying, so Simmu blocked cloud sharing."
            else "This device is not allowed to use that Simmu action."
            else -> when (detail) {
                "cloud_approval_required" -> "Cloud fallback approval is required for this request."
                "possible_sensitive_or_identifying_data" -> "This message looks private or identifying, so Simmu blocked cloud sharing."
                else -> if (detail.isNotBlank()) "Simmu API error: $detail" else "Simmu API returned HTTP $status."
            }
        }
    }
}
