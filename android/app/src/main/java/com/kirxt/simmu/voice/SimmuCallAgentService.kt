package com.kirxt.simmu.voice

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.provider.ContactsContract
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.kirxt.simmu.R
import com.kirxt.simmu.security.TokenStore
import org.json.JSONObject

/**
 * Autonomous S24 Call Agent ($0 Rogers SIM + Speakerphone + Gemini Live Aoede).
 * Places a native phone call via Kirat's SIM, forces loudspeaker routing, and runs
 * a dedicated Gemini Live voice agent to converse and complete Kirat's requested goal.
 */
class SimmuCallAgentService : Service() {
    private val handler = Handler(Looper.getMainLooper())
    private var liveClient: GeminiLiveClient? = null
    private var fallbackTts: android.speech.tts.TextToSpeech? = null
    @Volatile private var pausedByUser = false
    @Volatile private var openingPromptSent = false
    private var currentDisplayName = ""

    override fun onCreate() {
        super.onCreate()
        createChannel()
        startForeground(NOTIFICATION_ID, buildNotification("Preparing autonomous call agent..."))
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopAgent()
                return START_NOT_STICKY
            }
            ACTION_PAUSE -> {
                pausedByUser = true
                liveClient?.setMuted(true)
                liveClient?.interruptPlayback()
                updateNotification("Paused — You have control of the call ($currentDisplayName)")
                return START_STICKY
            }
            ACTION_RESUME -> {
                pausedByUser = false
                forceLoudspeaker()
                liveClient?.setMuted(false)
                updateNotification("Resumed — Simmu handling call with $currentDisplayName")
                return START_STICKY
            }
        }
        val target = intent?.getStringExtra(EXTRA_TARGET).orEmpty().trim()
        val goal = intent?.getStringExtra(EXTRA_GOAL).orEmpty().trim()
        if (target.isBlank()) {
            stopAgent()
            return START_NOT_STICKY
        }

        val resolved = resolvePhoneNumber(target)
        if (resolved == null) {
            updateNotification("Contact not found: $target")
            handler.postDelayed({ stopAgent() }, 3000L)
            return START_NOT_STICKY
        }

        val (displayName, phoneNumber) = resolved
        currentDisplayName = displayName
        pausedByUser = false
        updateNotification("Calling $displayName...")
        placeDirectCall(phoneNumber)

        // Force loudspeaker routing after dialer opens, then attach Gemini Live Call Agent
        handler.postDelayed({ forceLoudspeaker() }, 1800L)
        handler.postDelayed({
            forceLoudspeaker()
            startCallLiveAgent(displayName, goal)
        }, 3200L)

        // Safety auto-stop after 6 minutes if not manually ended
        handler.postDelayed({ stopAgent() }, 360_000L)
        return START_NOT_STICKY
    }

    private fun placeDirectCall(phoneNumber: String) {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CALL_PHONE)
            != PackageManager.PERMISSION_GRANTED
        ) {
            updateNotification("CALL_PHONE permission missing")
            return
        }
        runCatching {
            com.kirxt.simmu.sdcp.SdcpPhoneCallHandler.placeSystemCall(
                context = this,
                displayName = currentDisplayName.ifBlank { phoneNumber },
                dialNumber = phoneNumber,
                speakerphone = true
            )
        }.onFailure { Log.e(TAG, "Failed to place call: ${it.message}") }
    }

    @Suppress("DEPRECATION")
    private fun forceLoudspeaker() {
        runCatching {
            val am = getSystemService(Context.AUDIO_SERVICE) as AudioManager
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val speaker = am.availableCommunicationDevices
                    .firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                if (speaker != null) am.setCommunicationDevice(speaker)
            }
            am.isSpeakerphoneOn = true
        }
    }

    private fun startCallLiveAgent(displayName: String, goal: String) {
        val taskText = goal.ifBlank {
            "Greet $displayName politely on behalf of Kirat and ask how you can help."
        }
        val apiKey = TokenStore(applicationContext).getGeminiLiveKey().orEmpty()
        if (apiKey.isBlank()) {
            updateNotification("Speaking on call to $displayName (on-device voice)")
            speakWithFallbackTts(displayName, taskText)
            return
        }
        val callPrompt = buildString {
            append("You are Simmu, a polite, natural, warm female AI assistant calling $displayName on behalf of Kirat from his phone number. ")
            append("Your exact objective on this phone call is: $taskText. ")
            append("When prompted that the call has connected, introduce yourself naturally as Kirat's assistant Simmu and carry out the task right away. ")
            append("Speak clearly and concisely in the language Kirat requested (Punjabi, English, or Hindi). ")
            append("Never invent private personal details not given to you. When the task is complete, thank them warmly and say goodbye.")
        }

        openingPromptSent = false
        liveClient?.stop()
        liveClient = GeminiLiveClient(
            context = applicationContext,
            apiKey = apiKey,
            voiceName = "Aoede",
            systemPrompt = callPrompt,
            onState = { st ->
                handler.post {
                    updateNotification("On call with $displayName · $st")
                    if (!openingPromptSent && st.contains("Listening", ignoreCase = true)) {
                        openingPromptSent = true
                        // Wait briefly for the call to be answered, then proactively speak the opening
                        handler.postDelayed({
                            if (!pausedByUser) {
                                forceLoudspeaker()
                                liveClient?.sendTextTurn(
                                    "The phone call is now live with $displayName. Speak out loud right now: introduce yourself as Kirat's assistant Simmu and deliver this message/goal naturally: $taskText"
                                )
                            }
                        }, 3500L)
                    }
                }
            },
            onUserTranscript = {},
            onAssistantTranscript = {},
            onTurnComplete = {},
            onAmplitude = {},
            onToolCall = { _, _ -> JSONObject().put("status", "ok").toString() },
            onError = { err ->
                handler.post {
                    updateNotification("Live fallback · $err")
                    speakWithFallbackTts(displayName, taskText)
                }
            },
            preserveInCallMode = true
        ).also { it.start() }
    }

    private fun speakWithFallbackTts(displayName: String, taskText: String) {
        runCatching {
            fallbackTts?.stop()
            fallbackTts?.shutdown()
            fallbackTts = NaturalVoiceHelper.createEngine(applicationContext) { ready ->
                if (ready && !pausedByUser) {
                    handler.postDelayed({
                        forceLoudspeaker()
                        val spoken = "Sat Sri Akal $displayName, main Simmu bol rahi haan Kirat di taraf ton. $taskText"
                        fallbackTts?.let { NaturalVoiceHelper.speak(it, spoken, "simmu-call-tts-${System.currentTimeMillis()}") }
                    }, 3000L)
                }
            }
        }
    }

    private fun resolvePhoneNumber(rawTarget: String): Pair<String, String>? {
        val digits = rawTarget.filter { it.isDigit() || it == '+' }
        if (digits.count { it.isDigit() } >= 7) {
            return rawTarget to digits
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.READ_CONTACTS)
            != PackageManager.PERMISSION_GRANTED
        ) {
            return null
        }
        val cleaned = rawTarget.lowercase()
            .replace(Regex("^(?:my |the |to |call |phone )+"), "")
            .replace(Regex("[^a-z0-9\\s]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
        val queryTokens = cleaned.split(" ").filter { it.length >= 2 }
        contentResolver.query(
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            arrayOf(
                ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                ContactsContract.CommonDataKinds.Phone.NUMBER
            ),
            null,
            null,
            null
        )?.use { cursor ->
            var best: Pair<String, String>? = null
            var bestScore = 0
            while (cursor.moveToNext()) {
                val name = cursor.getString(0).orEmpty().trim()
                val num = cursor.getString(1).orEmpty().trim()
                if (name.isBlank() || num.isBlank()) continue
                val normName = name.lowercase().replace(Regex("[^a-z0-9\\s]"), " ").replace(Regex("\\s+"), " ").trim()
                if (normName == cleaned) return name to num
                var score = 0
                if (cleaned.isNotBlank() && normName.contains(cleaned)) score += 10
                if (normName.isNotBlank() && cleaned.contains(normName)) score += 8
                for (tok in queryTokens) {
                    if (normName.contains(tok)) score += 4
                }
                if (score > bestScore) {
                    bestScore = score
                    best = name to num
                }
            }
            return if (bestScore > 0) best else null
        }
        return null
    }

    private fun stopAgent() {
        handler.removeCallbacksAndMessages(null)
        liveClient?.stop()
        liveClient = null
        runCatching { fallbackTts?.stop(); fallbackTts?.shutdown() }
        fallbackTts = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun buildNotification(text: String): Notification {
        val toggleAction = if (pausedByUser) ACTION_RESUME else ACTION_PAUSE
        val toggleLabel = if (pausedByUser) "Resume Simmu" else "Take Over (Pause)"
        val toggleIntent = Intent(this, SimmuCallAgentService::class.java).apply { action = toggleAction }
        val togglePi = PendingIntent.getService(
            this,
            6411,
            toggleIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val stopIntent = Intent(this, SimmuCallAgentService::class.java).apply { action = ACTION_STOP }
        val stopPi = PendingIntent.getService(
            this,
            6410,
            stopIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_simmu)
            .setContentTitle("Simmu Call Agent")
            .setContentText(text)
            .setOngoing(true)
            .addAction(0, toggleLabel, togglePi)
            .addAction(0, "Stop Agent", stopPi)
            .build()
    }

    private fun updateNotification(text: String) {
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, buildNotification(text))
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Simmu Call Agent", NotificationManager.IMPORTANCE_HIGH)
            )
        }
    }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        liveClient?.stop()
        liveClient = null
        runCatching { fallbackTts?.stop(); fallbackTts?.shutdown() }
        fallbackTts = null
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        private const val TAG = "SimmuCallAgent"
        const val ACTION_STOP = "com.kirxt.simmu.voice.STOP_CALL_AGENT"
        const val ACTION_PAUSE = "com.kirxt.simmu.voice.PAUSE_CALL_AGENT"
        const val ACTION_RESUME = "com.kirxt.simmu.voice.RESUME_CALL_AGENT"
        const val EXTRA_TARGET = "call_target"
        const val EXTRA_GOAL = "call_goal"
        private const val CHANNEL_ID = "simmu_call_agent"
        private const val NOTIFICATION_ID = 6410
    }
}
