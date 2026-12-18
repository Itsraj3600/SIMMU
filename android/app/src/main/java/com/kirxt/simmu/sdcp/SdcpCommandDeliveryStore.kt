package com.kirxt.simmu.sdcp

import android.content.Context
import org.json.JSONObject

/** Private durable journal for one claimed command and its result acknowledgement. */
internal class SdcpCommandDeliveryStore(context: Context) {
    data class PendingAck(val commandId: String, val result: JSONObject?, val errorCode: String?)

    private val preferences = context.getSharedPreferences("sdcp_command_delivery", Context.MODE_PRIVATE)

    @Synchronized
    fun hasUnresolved(): Boolean =
        preferences.contains(KEY_IN_FLIGHT) || preferences.contains(KEY_PENDING_ACK)

    @Synchronized
    fun begin(commandId: String): Boolean {
        if (hasUnresolved()) return false
        return preferences.edit().putString(KEY_IN_FLIGHT, commandId).commit()
    }

    @Synchronized
    fun saveOutcome(commandId: String, result: JSONObject?, errorCode: String?): Boolean {
        require((result == null) != (errorCode == null)) { "invalid_command_result" }
        if (preferences.getString(KEY_IN_FLIGHT, null) != commandId) return false
        val pending = JSONObject().put("command_id", commandId)
        if (result != null) pending.put("result", result)
        if (errorCode != null) pending.put("error_code", errorCode.take(80))
        return preferences.edit().putString(KEY_PENDING_ACK, pending.toString()).commit()
    }

    @Synchronized
    fun pendingAck(): PendingAck? {
        preferences.getString(KEY_PENDING_ACK, null)?.let { return decode(it) }
        val inFlight = preferences.getString(KEY_IN_FLIGHT, null) ?: return null
        val interrupted = JSONObject()
            .put("command_id", inFlight)
            .put("error_code", "command_interrupted")
            .toString()
        if (!preferences.edit().putString(KEY_PENDING_ACK, interrupted).commit()) {
            throw IllegalStateException("delivery_state_unavailable")
        }
        return decode(interrupted)
    }

    @Synchronized
    fun clearAfterAck(commandId: String): Boolean {
        val encoded = preferences.getString(KEY_PENDING_ACK, null) ?: return false
        if (decode(encoded).commandId != commandId) return false
        return preferences.edit().remove(KEY_PENDING_ACK).remove(KEY_IN_FLIGHT).commit()
    }

    private fun decode(encoded: String): PendingAck {
        val json = JSONObject(encoded)
        val hasResult = json.has("result")
        val error = json.optString("error_code").takeIf { json.has("error_code") && it.isNotBlank() }
        if (hasResult == (error != null)) throw IllegalStateException("invalid_delivery_state")
        return PendingAck(json.getString("command_id"), if (hasResult) json.getJSONObject("result") else null, error)
    }

    private companion object {
        const val KEY_IN_FLIGHT = "in_flight_command_id"
        const val KEY_PENDING_ACK = "pending_ack"
    }
}
