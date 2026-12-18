package com.kirxt.simmu.sdcp

import android.app.NotificationManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity

/**
 * Lightweight transparent trampoline Activity used as an Android 15 full-screen intent
 * fallback when background activity launches are restricted during SDCP phone.call.
 */
class CallLaunchActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(
                WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or
                    WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
            )
        }

        getSystemService(NotificationManager::class.java)
            ?.cancel(SdcpPhoneCallHandler.CALL_LAUNCH_NOTIFICATION_ID)

        val number = intent?.getStringExtra(EXTRA_PHONE_NUMBER).orEmpty().trim()
        val displayName = intent?.getStringExtra(EXTRA_DISPLAY_NAME).orEmpty().ifBlank { number }
        val speakerphone = intent?.getBooleanExtra(EXTRA_SPEAKERPHONE, true) ?: true

        if (number.isNotBlank()) {
            runCatching {
                SdcpPhoneCallHandler.placeSystemCall(
                    context = this,
                    displayName = displayName,
                    dialNumber = number,
                    speakerphone = speakerphone,
                    allowFullScreenFallback = false
                )
            }
        }
        finish()
    }

    companion object {
        const val EXTRA_PHONE_NUMBER = "extra_phone_number"
        const val EXTRA_DISPLAY_NAME = "extra_display_name"
        const val EXTRA_SPEAKERPHONE = "extra_speakerphone"
    }
}
