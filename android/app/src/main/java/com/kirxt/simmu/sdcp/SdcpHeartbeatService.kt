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
            val store = TokenStore(applicationContext)
            var nextHeartbeatAt = 0L
            while (!stopped) {
                val token = store.getToken()
                if (token.isNullOrBlank()) {
                    handler.post { updateNotification("Connect Simmu to enable device reporting") }
                    break
                }

                val now = System.currentTimeMillis()
                if (now >= nextHeartbeatAt) {
                    try {
                        SimmuApiClient.sendSdcpHeartbeat(token, applicationContext)
                        nextHeartbeatAt = now + HEARTBEAT_INTERVAL_MS
                        handler.post { updateNotification("S24 connected · SDCP command channel ready") }
                    } catch (_: Exception) {
                        nextHeartbeatAt = now + RETRY_INTERVAL_MS
                        handler.post { updateNotification("Waiting for network · will retry automatically") }
                    }
                }

                try {
                    val command = SdcpCommandClient.claimNext(token, applicationContext)
                    if (command != null) {
                        val commandId = command.optString("command_id", "")
                        val operation = command.optString("operation", "")
                        val args = command.optJSONObject("args") ?: org.json.JSONObject()
                        try {
                            val result = SdcpReadOnlyCommandExecutor.execute(
                                applicationContext, operation, args
                            )
                            SdcpCommandClient.complete(
                                token, applicationContext, commandId, result = result
                            )
                            handler.post { updateNotification("SDCP completed a read-only device request") }
                        } catch (error: Exception) {
                            val safeCode = (error.message ?: "command_execution_failed")
                                .replace(Regex("[^a-zA-Z0-9_.-]"), "_")
                                .take(80)
                            try {
                                SdcpCommandClient.complete(
                                    token, applicationContext, commandId, errorCode = safeCode
                                )
                            } catch (_: Exception) { }
                        }
                    }
                } catch (_: Exception) {
                    // A temporary network failure must not terminate the foreground worker.
                }

                try { Thread.sleep(POLL_INTERVAL_MS) }
                catch (_: InterruptedException) { break }
            }
            if (!stopped && TokenStore(applicationContext).getToken().isNullOrBlank()) {
                handler.post {
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf()
                }
            }
        }
    }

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

    override fun onTaskRemoved(rootIntent: Intent?) {
        // Keep the foreground SDCP worker alive when the user swipes the chat UI away.
        super.onTaskRemoved(rootIntent)
    }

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
        private const val POLL_INTERVAL_MS = 10_000L
        private const val RETRY_INTERVAL_MS = 30_000L
    }
}
