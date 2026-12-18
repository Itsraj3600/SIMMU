package com.kirxt.simmu.voice

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat

/**
 * Restarts WakeWordService automatically after device reboot or app update on Android <= 13.
 * On Android 14/15 (targetSdk 35), starting a microphone FGS from a background BroadcastReceiver
 * is forbidden by the OS (SecurityException), so MainActivity arms WakeWordService on next open.
 */
class WakeWordBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return
        if (action != Intent.ACTION_BOOT_COMPLETED &&
            action != Intent.ACTION_MY_PACKAGE_REPLACED &&
            action != "android.intent.action.QUICKBOOT_POWERON"
        ) {
            return
        }
        runCatching { com.kirxt.simmu.scheduler.SimmuTaskScheduler.rescheduleAllPending(context) }
        val prefs = context.getSharedPreferences(WakeWordService.PREFS, Context.MODE_PRIVATE)
        val enabled = prefs.getBoolean(WakeWordService.KEY_WAKE_ENABLED, true)
        if (!enabled) return
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            // Android 14/15 blocks background microphone FGS starts; MainActivity arms it automatically on open.
            prefs.edit()
                .putString(WakeWordService.KEY_WAKE_STATUS, "Open Simmu once after reboot/update to arm wake word")
                .apply()
            return
        }
        val serviceIntent = Intent(context, WakeWordService::class.java)
        runCatching { ContextCompat.startForegroundService(context, serviceIntent) }
    }
}
