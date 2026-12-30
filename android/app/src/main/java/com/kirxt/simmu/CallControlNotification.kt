package com.kirxt.simmu

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.media.AudioManager
import android.os.Build
import androidx.core.app.NotificationCompat
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.voice.CallCompanionAudioClient
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

object CallControlNotification {
    const val CHANNEL_ID = "simmu_live_call_control"
    const val NOTIF_ID = 49102
    const val ACTION_INTERRUPT = "com.kirxt.simmu.CALL_INTERRUPT"
    const val ACTION_COMPANION = "com.kirxt.simmu.CALL_COMPANION"
    const val ACTION_RESUME = "com.kirxt.simmu.CALL_RESUME"
    const val ACTION_END = "com.kirxt.simmu.CALL_END"

    private fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = context.getSystemService(NotificationManager::class.java)
            if (nm?.getNotificationChannel(CHANNEL_ID) == null) {
                nm?.createNotificationChannel(
                    NotificationChannel(
                        CHANNEL_ID,
                        "Simmu Live Call Control",
                        NotificationManager.IMPORTANCE_HIGH
                    ).apply {
                        description = "Interrupt or resume Simmu during an active personal-SIM call."
                    }
                )
            }
        }
    }

    fun show(context: Context, caller: String, mode: String = "simmu") {
        ensureChannel(context)
        val nm = context.getSystemService(NotificationManager::class.java) ?: return
        val isHuman = mode == "human_only"

        fun actionIntent(action: String, reqCode: Int): PendingIntent {
            val i = Intent(context, CallControlActionReceiver::class.java).apply {
                this.action = action
                putExtra("caller", caller)
            }
            return PendingIntent.getBroadcast(
                context,
                reqCode,
                i,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
        }

        val isCompanion = mode == "companion"
        val title = when {
            isCompanion -> "Companion Mode — You + Simmu ($caller)"
            isHuman -> "Call Control — You're Talking ($caller)"
            else -> "Simmu on Call ($caller)"
        }
        val body = when {
            isCompanion -> "Both you (Earpiece) and Simmu are live on the call."
            isHuman -> "Simmu is paused. Tap Resume Simmu to hand the call back."
            else -> "Simmu is speaking via Homelab Bluetooth. Tap Interrupt or Companion."
        }

        val builder = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_phone_call)
            .setContentTitle(title)
            .setContentText(body)
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setCategory(NotificationCompat.CATEGORY_CALL)

        if (isHuman || isCompanion) {
            builder.addAction(0, "Resume Simmu", actionIntent(ACTION_RESUME, 2))
        } else {
            builder.addAction(0, "Interrupt", actionIntent(ACTION_INTERRUPT, 1))
        }
        if (!isCompanion) {
            builder.addAction(0, "Companion", actionIntent(ACTION_COMPANION, 4))
        }
        builder.addAction(0, "End Call", actionIntent(ACTION_END, 3))
        nm.notify(NOTIF_ID, builder.build())
    }

    fun dismiss(context: Context) {
        context.getSystemService(NotificationManager::class.java)?.cancel(NOTIF_ID)
    }
}

class CallControlActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val action = intent.action ?: return
        val caller = intent.getStringExtra("caller") ?: "Active Call"
        val am = context.getSystemService(AudioManager::class.java)

        val store = TokenStore(context.applicationContext)
        val token = store.getToken().orEmpty()
        val newMode = when (action) {
            CallControlNotification.ACTION_INTERRUPT -> {
                CallCompanionAudioClient.stopShared()
                @Suppress("DEPRECATION")
                runCatching {
                    am?.stopBluetoothSco()
                    am?.isBluetoothScoOn = false
                    am?.isSpeakerphoneOn = true
                }
                CallControlNotification.show(context, caller, "human_only")
                "human_only"
            }
            CallControlNotification.ACTION_COMPANION -> {
                CallCompanionAudioClient.startShared(context, token)
                CallControlNotification.show(context, caller, "companion")
                "companion"
            }
            CallControlNotification.ACTION_RESUME -> {
                CallCompanionAudioClient.stopShared()
                @Suppress("DEPRECATION")
                runCatching {
                    am?.isSpeakerphoneOn = false
                    am?.startBluetoothSco()
                    am?.isBluetoothScoOn = true
                }
                CallControlNotification.show(context, caller, "simmu")
                "simmu"
            }
            CallControlNotification.ACTION_END -> {
                CallCompanionAudioClient.stopShared()
                CallControlNotification.dismiss(context)
                "hangup"
            }
            else -> return
        }

        CoroutineScope(Dispatchers.IO).launch {
            runCatching {
                SimmuApiClient.setCallControl(token, newMode)
            }
        }
    }
}
