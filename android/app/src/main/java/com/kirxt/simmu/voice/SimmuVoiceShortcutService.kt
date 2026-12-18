package com.kirxt.simmu.voice

import android.Manifest
import android.accessibilityservice.AccessibilityService
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.accessibility.AccessibilityEvent
import androidx.core.content.ContextCompat

/**
 * Dedicated Android Accessibility Shortcut service ("Simmu Voice Wake-up").
 * Assign this in Samsung Settings -> Accessibility -> Advanced settings ->
 * Side and Volume up buttons (with "Use from lock screen" ON):
 *
 * - Press Power + Volume Up (ON): enables Simmu Voice Wake-up, arms WakeWordService,
 *   and immediately opens LiveWakeActivity (even on the lock screen!).
 * - Press Power + Volume Up again (OFF): disables Simmu Voice Wake-up and stops WakeWordService.
 */
class SimmuVoiceShortcutService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        val prefs = getSharedPreferences(WakeWordService.PREFS, MODE_PRIVATE)
        prefs.edit().putBoolean(WakeWordService.KEY_WAKE_ENABLED, true).apply()
        vibratePulse(longArrayOf(0, 45))

        // Arm wake-word listener if microphone permission is granted
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED
        ) {
            runCatching {
                ContextCompat.startForegroundService(this, Intent(this, WakeWordService::class.java))
            }
        }

        // Immediately trigger Simmu Live voice wake-up overlay (works locked OR unlocked!)
        runCatching {
            val wakeIntent = Intent(this, LiveWakeActivity::class.java).apply {
                addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP or
                        Intent.FLAG_ACTIVITY_CLEAR_TOP
                )
            }
            startActivity(wakeIntent)
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        // Intentionally empty: zero background overhead, used purely as a hardware shortcut toggle.
    }

    override fun onInterrupt() = Unit

    override fun onUnbind(intent: Intent?): Boolean {
        disableWakeup()
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        disableWakeup()
        super.onDestroy()
    }

    private fun disableWakeup() {
        val prefs = getSharedPreferences(WakeWordService.PREFS, MODE_PRIVATE)
        prefs.edit().putBoolean(WakeWordService.KEY_WAKE_ENABLED, false).apply()
        runCatching { stopService(Intent(this, WakeWordService::class.java)) }
        vibratePulse(longArrayOf(0, 35, 60, 35))
    }

    @Suppress("DEPRECATION")
    private fun vibratePulse(pattern: LongArray) {
        runCatching {
            val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                (getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager)?.defaultVibrator
            } else {
                getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            } ?: return
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                vibrator.vibrate(VibrationEffect.createWaveform(pattern, -1))
            } else {
                vibrator.vibrate(pattern, -1)
            }
        }
    }
}
