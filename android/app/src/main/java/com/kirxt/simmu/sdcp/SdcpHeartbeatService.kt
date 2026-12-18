package com.kirxt.simmu.sdcp

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
import com.kirxt.simmu.R
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import java.io.IOException
import java.time.Instant
import kotlin.concurrent.thread

class SdcpHeartbeatService : Service() {
    @Volatile private var stopped = false
    private val handler = Handler(Looper.getMainLooper())
    private var workerThread: Thread? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
        startForeground(NOTIFICATION_ID, notification("Starting secure device connection"))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopped = true
            workerThread?.interrupt()
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
            return START_NOT_STICKY
        }
        stopped = false
        if (workerThread?.isAlive != true) startWorkerLoop()
        return START_STICKY
    }

    private fun startWorkerLoop() {
        workerThread = thread(name = "SimmuSdcpWorker", isDaemon = true) {
            val tokenStore = TokenStore(applicationContext)
            val deliveryStore = SdcpCommandDeliveryStore(applicationContext)
            var nextHeartbeatAt = 0L
            while (!stopped) {
                val token = tokenStore.getToken()
                if (token.isNullOrBlank()) {
                    handler.post { updateNotification("Connect Simmu to enable device reporting") }
                    break
                }

                val now = System.currentTimeMillis()
                if (now >= nextHeartbeatAt) {
                    try {
                        val heartbeatCommands = SimmuApiClient.sendSdcpHeartbeat(token, applicationContext)
                        nextHeartbeatAt = now + HEARTBEAT_INTERVAL_MS
                        handler.post { updateNotification("S24 connected · SDCP command channel ready") }
                        for (cmd in heartbeatCommands) {
                            if (deliverPendingAck(token, deliveryStore)) {
                                processCommand(token, deliveryStore, cmd)
                            }
                        }
                    } catch (error: Exception) {
                        nextHeartbeatAt = now + RETRY_INTERVAL_MS
                        handler.post { updateNotification("Heartbeat retry · " + safeCode(error)) }
                    }
                }

                try {
                    if (deliverPendingAck(token, deliveryStore)) {
                        val command = SdcpCommandClient.claimNext(token, applicationContext)
                        if (command != null) processCommand(token, deliveryStore, command)
                    }
                } catch (error: Exception) {
                    handler.post { updateNotification("SDCP poll retry · " + safeCode(error)) }
                }

                try { Thread.sleep(POLL_INTERVAL_MS) }
                catch (_: InterruptedException) { break }
            }
            if (!stopped && tokenStore.getToken().isNullOrBlank()) {
                handler.post {
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf()
                }
            }
        }
    }

    private fun processCommand(
        token: String,
        deliveryStore: SdcpCommandDeliveryStore,
        command: org.json.JSONObject
    ) {
        val commandId = command.optString("command_id", "")
        if (!commandId.matches(Regex("[0-9a-fA-F-]{36}"))) throw IOException("invalid_command_id")
        if (!deliveryStore.begin(commandId)) return

        var result: org.json.JSONObject? = null
        var errorCode: String? = null
        try {
            val expiresAt = command.optString("expires_at", "")
            if (expiresAt.isBlank() || Instant.now().isAfter(Instant.parse(expiresAt))) {
                throw IOException("command_expired")
            }
            val operation = command.optString("operation", "").ifBlank { command.optString("command", "") }
            val args = command.optJSONObject("args") ?: org.json.JSONObject()
            result = SdcpReadOnlyCommandExecutor.execute(applicationContext, operation, args)
        } catch (error: Exception) {
            errorCode = safeCode(error)
        }

        if (!deliveryStore.saveOutcome(commandId, result, errorCode)) {
            handler.post { updateNotification("SDCP result retained for safe recovery") }
            return
        }
        deliverPendingAck(token, deliveryStore)
    }

    private fun deliverPendingAck(
        token: String,
        deliveryStore: SdcpCommandDeliveryStore
    ): Boolean {
        if (!deliveryStore.hasUnresolved()) return true
        return try {
            val pending = deliveryStore.pendingAck() ?: throw IOException("delivery_state_unavailable")
            SdcpCommandClient.complete(token, applicationContext, pending.commandId, pending.result, pending.errorCode)
            if (!deliveryStore.clearAfterAck(pending.commandId)) throw IOException("delivery_state_clear_failed")
            val statusMsg = if (pending.errorCode == null) {
                "S24 connected · SDCP command completed"
            } else {
                "SDCP command error · ${pending.errorCode}"
            }
            handler.post { updateNotification(statusMsg) }
            true
        } catch (error: Exception) {
            handler.post { updateNotification("SDCP result retry · " + safeCode(error)) }
            false
        }
    }

    private fun safeCode(error: Exception): String =
        (error.message ?: error.javaClass.simpleName)
            .replace(Regex("[^a-zA-Z0-9_.-]"), "_")
            .take(64)
            .ifBlank { "operation_failed" }

    private fun notification(message: String): Notification =
        NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_simmu)
            .setContentTitle("Simmu device connection")
            .setContentText(message)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()

    private fun updateNotification(message: String) {
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(message))
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Simmu device connection", NotificationManager.IMPORTANCE_LOW)
            )
        }
    }

    override fun onTaskRemoved(rootIntent: Intent?) { super.onTaskRemoved(rootIntent) }
    override fun onDestroy() {
        stopped = true
        workerThread?.interrupt()
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val ACTION_STOP = "com.kirxt.simmu.sdcp.STOP"
        private const val CHANNEL_ID = "simmu_sdcp_connection"
        private const val NOTIFICATION_ID = 6404
        private const val HEARTBEAT_INTERVAL_MS = 60_000L
        private const val POLL_INTERVAL_MS = 3_000L
        private const val RETRY_INTERVAL_MS = 30_000L
    }
}
