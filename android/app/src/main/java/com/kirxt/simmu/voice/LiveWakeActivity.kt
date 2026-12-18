package com.kirxt.simmu.voice

import android.app.KeyguardManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.MainActivity
import com.kirxt.simmu.agent.SimmuUiAgentService
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.ui.LiveVoiceOverlay
import com.kirxt.simmu.ui.SimmuColorScheme
import com.kirxt.simmu.ui.SimmuColors

/**
 * Dedicated voice-wakeup bottom-half sheet activity.
 * - Never opens MainActivity (Chat/Settings/Vault) on wake-up (zero flash, lock-screen safe).
 * - Shows KiratsPC-style animated mic orb (future Simmu hologram slot) in the center with controls at bottom.
 * - Swiping up opens the full Simmu app (prompting for unlock first if the device is locked).
 * - Closing via Red X or voice ("bye" / "close") cleanly dismisses and re-locks the screen if started while locked.
 */
class LiveWakeActivity : ComponentActivity() {
    private val mainHandler = Handler(Looper.getMainLooper())
    private var startedWhileLocked = false
    private var closing = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        }
        val km = getSystemService(KeyguardManager::class.java)
        startedWhileLocked = km?.isKeyguardLocked == true

        val tokenStore = TokenStore(applicationContext)

        setContent {
            MaterialTheme(colorScheme = SimmuColorScheme) {
                var dragAccum by remember { mutableFloatStateOf(0f) }

                Box(modifier = Modifier.fillMaxSize()) {
                    // Dimmed top area: tap outside to dismiss
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .clickable(
                                indication = null,
                                interactionSource = remember { MutableInteractionSource() }
                            ) {
                                closeAndRelockIfNeeded()
                            }
                    )

                    // Bottom-half AMOLED voice sheet
                    Surface(
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .fillMaxWidth()
                            .fillMaxHeight(0.54f)
                            .pointerInput(Unit) {
                                detectVerticalDragGestures(
                                    onDragStart = { dragAccum = 0f },
                                    onDragEnd = {
                                        if (dragAccum < -110f) {
                                            openFullSimmuApp()
                                        } else if (dragAccum > 140f) {
                                            closeAndRelockIfNeeded()
                                        }
                                        dragAccum = 0f
                                    },
                                    onVerticalDrag = { _, dragAmount ->
                                        dragAccum += dragAmount
                                    }
                                )
                            },
                        shape = RoundedCornerShape(topStart = 30.dp, topEnd = 30.dp),
                        color = Color(0xFF000000),
                        border = BorderStroke(1.dp, Color(0xFF1F2430)),
                        tonalElevation = 0.dp
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxSize()
                                .navigationBarsPadding(),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Spacer(Modifier.height(10.dp))
                            Box(
                                modifier = Modifier
                                    .width(42.dp)
                                    .height(4.dp)
                                    .background(Color(0xFF334155), RoundedCornerShape(50))
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = if (startedWhileLocked) "Swipe up to unlock Simmu" else "Swipe up for Simmu",
                                color = SimmuColors.TextMuted,
                                fontSize = 10.sp
                            )
                            Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                                LiveVoiceOverlay(
                                    tokenStore = tokenStore,
                                    provider = "auto",
                                    sheetMode = true,
                                    onAppendTurn = { _, _, _ -> },
                                    onPendingAction = { _ -> openFullSimmuApp() },
                                    onClose = { closeAndRelockIfNeeded() }
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    private fun openFullSimmuApp() {
        if (closing) return
        val km = getSystemService(KeyguardManager::class.java)
        val launchMain = {
            closing = true
            startActivity(
                Intent(this, MainActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                }
            )
            finish()
        }
        if (km?.isKeyguardLocked == true && Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            km.requestDismissKeyguard(this, object : KeyguardManager.KeyguardDismissCallback() {
                override fun onDismissSucceeded() {
                    launchMain()
                }
            })
        } else {
            launchMain()
        }
    }

    private fun closeAndRelockIfNeeded() {
        if (closing) return
        closing = true
        val km = getSystemService(KeyguardManager::class.java)
        val shouldRelock = startedWhileLocked || (km?.isKeyguardLocked == true)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O_MR1) {
            setShowWhenLocked(false)
            setTurnScreenOn(false)
        }
        finishAndRemoveTask()
        if (shouldRelock) {
            mainHandler.postDelayed({
                SimmuUiAgentService.lockScreen()
            }, 120L)
        }
    }
}
