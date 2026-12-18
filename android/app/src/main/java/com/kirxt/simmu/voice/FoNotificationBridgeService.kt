package com.kirxt.simmu.voice

import android.app.Notification
import android.app.RemoteInput
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID

data class FoProactiveAlert(
    val id: String,
    val source: String,
    val title: String,
    val body: String,
    val timestampMs: Long,
    val canDirectReply: Boolean = false,
    val isMessaging: Boolean = false
)

private data class ReplyActionHandle(
    val action: Notification.Action,
    val remoteInput: RemoteInput
)

/**
 * Intercepts proactive notifications from:
 * 1) Telegram @hey_fo_bot & Wajo Fo app
 * 2) WhatsApp & Telegram messages (capturing Android's native RemoteInput direct-reply action
 *    so Simmu can send replies directly without even opening WhatsApp/Telegram)
 */
class FoNotificationBridgeService : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val pkg = sbn?.packageName ?: return
        val isTelegram = pkg in TELEGRAM_PACKAGES
        val isWhatsApp = pkg in WHATSAPP_PACKAGES
        val isWajo = pkg.contains("wajo", ignoreCase = true)
        if (!isTelegram && !isWhatsApp && !isWajo) return

        val notif = sbn.notification ?: return
        if ((notif.flags and Notification.FLAG_GROUP_SUMMARY) != 0) return
        val extras = notif.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim().orEmpty()
        val text = (
            extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
                ?: extras.getCharSequence(Notification.EXTRA_TEXT)
            )?.toString()?.trim().orEmpty()
        if (text.isBlank()) return

        val isFromFo = isWajo || (isTelegram && (
            title.equals("Fo", ignoreCase = true) ||
                title.contains("hey_fo_bot", ignoreCase = true) ||
                title.contains("wajo", ignoreCase = true) ||
                "$title $text".lowercase().contains("@hey_fo_bot")
            ))

        val prefs = getSharedPreferences(WakeWordService.PREFS, MODE_PRIVATE)
        val msgBridgeEnabled = prefs.getBoolean(KEY_MSG_BRIDGE_ENABLED, true)
        if (!isFromFo && !msgBridgeEnabled) return

        // Find Android's native inline RemoteInput reply action (works for WhatsApp & Telegram)
        var replyHandle: ReplyActionHandle? = null
        notif.actions?.forEach { act ->
            val ri = act.remoteInputs?.firstOrNull()
            if (ri != null && replyHandle == null) {
                replyHandle = ReplyActionHandle(act, ri)
            }
        }

        val sourceLabel = when {
            isWajo -> "Wajo Fo App"
            isFromFo -> "@hey_fo_bot (Telegram)"
            isWhatsApp -> "WhatsApp · $title"
            else -> "Telegram · $title"
        }
        val id = UUID.randomUUID().toString()
        replyHandle?.let { replyHandles[id] = it }
        pushAlert(
            FoProactiveAlert(
                id = id,
                source = sourceLabel,
                title = title.ifBlank { if (isFromFo) "Wajo Fo" else "Message" },
                body = text,
                timestampMs = System.currentTimeMillis(),
                canDirectReply = replyHandle != null,
                isMessaging = !isFromFo
            )
        )
    }

    companion object {
        const val KEY_MSG_BRIDGE_ENABLED = "msg_reply_bridge_enabled"

        private val TELEGRAM_PACKAGES = setOf(
            "org.telegram.messenger",
            "org.telegram.messenger.web",
            "org.thunderdog.challegram",
            "org.telegram.plus"
        )
        private val WHATSAPP_PACKAGES = setOf(
            "com.whatsapp",
            "com.whatsapp.w4b"
        )

        private val replyHandles = java.util.concurrent.ConcurrentHashMap<String, ReplyActionHandle>()
        private val _alerts = MutableStateFlow<List<FoProactiveAlert>>(emptyList())
        val alerts: StateFlow<List<FoProactiveAlert>> = _alerts.asStateFlow()

        fun pushAlert(alert: FoProactiveAlert) {
            val current = _alerts.value
            if (current.any { it.body == alert.body && it.title == alert.title && (alert.timestampMs - it.timestampMs) < 30_000L }) return
            _alerts.value = (listOf(alert) + current).take(12)
        }

        fun sendDirectReply(context: Context, alertId: String, replyText: String): Boolean {
            val handle = replyHandles[alertId] ?: return false
            val text = replyText.trim()
            if (text.isBlank()) return false
            return try {
                val fillIn = Intent()
                val bundle = Bundle()
                bundle.putCharSequence(handle.remoteInput.resultKey, text)
                RemoteInput.addResultsToIntent(arrayOf(handle.remoteInput), fillIn, bundle)
                handle.action.actionIntent.send(context, 0, fillIn)
                dismissAlert(alertId)
                true
            } catch (_: Exception) {
                false
            }
        }

        fun dismissAlert(id: String) {
            replyHandles.remove(id)
            _alerts.value = _alerts.value.filterNot { it.id == id }
        }

        fun isEnabled(context: Context): Boolean {
            val flat = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners").orEmpty()
            val cn = ComponentName(context, FoNotificationBridgeService::class.java).flattenToString()
            return flat.split(":").any { it.equals(cn, ignoreCase = true) || it.contains(FoNotificationBridgeService::class.java.simpleName) }
        }
    }
}
