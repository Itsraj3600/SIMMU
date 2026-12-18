package com.kirxt.simmu.voice

import android.Manifest
import android.app.KeyguardManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.kirxt.simmu.R
import com.k2fsa.sherpa.onnx.KeywordSpotter
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig
import com.k2fsa.sherpa.onnx.getFeatureConfig
import com.k2fsa.sherpa.onnx.getKwsModelConfig
import kotlin.concurrent.thread

/**
 * Offline local keyword spotter. Microphone PCM is processed on-device by sherpa-onnx.
 * Only a confirmed wake phrase opens the Simmu assistant.
 */
class WakeWordService : Service() {
    @Volatile private var destroyed = false
    @Volatile private var triggered = false
    @Volatile private var triggeredAtMs = 0L
    @Volatile private var listening = false
    @Volatile private var pausedForSession = false
    @Volatile private var assistantSessionWasVisible = false
    @Volatile private var audioRecord: AudioRecord? = null
    @Volatile private var worker: Thread? = null
    @Volatile private var cpuWakeLock: PowerManager.WakeLock? = null
    private var spotter: KeywordSpotter? = null
    private val handler = Handler(Looper.getMainLooper())
    private val screenLockReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (destroyed) return
            val mode = getWakeMode()
            if (mode != MODE_UNLOCKED_ONLY) return
            when (intent?.action) {
                Intent.ACTION_SCREEN_OFF -> {
                    stopListening()
                    releaseCpuWakeLock()
                    recordState("Paused while screen locked (only when unlocked)")
                    updateNotification("Wake-word paused while locked")
                }
                Intent.ACTION_USER_PRESENT -> {
                    if (!triggered) {
                        recordState("Phone unlocked — resuming wake-word")
                        handler.postDelayed({ if (!destroyed && !triggered) startWakeListening() }, 250L)
                    }
                }
            }
        }
    }

    private fun getWakeMode(): String {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        val stored = prefs.getString(KEY_WAKE_MODE, null)
        if (!stored.isNullOrBlank()) return stored
        return if (prefs.getBoolean(KEY_WAKE_ENABLED, true)) MODE_ALWAYS else MODE_OFF
    }

    private fun isDeviceLocked(): Boolean {
        val km = getSystemService(KeyguardManager::class.java)
        return km?.isKeyguardLocked == true
    }

    private val resumeCheck = object : Runnable {
        override fun run() {
            if (destroyed) return
            val visible = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getBoolean(KEY_SESSION_VISIBLE, false)
            if (visible) {
                if (triggered) assistantSessionWasVisible = true
                if (listening && !pausedForSession) {
                    pausedForSession = true
                    stopListening()
                    recordState("Paused while Simmu Live is active")
                }
            } else {
                val stuckTriggered = triggered && !assistantSessionWasVisible &&
                    (System.currentTimeMillis() - triggeredAtMs > TRIGGER_WATCHDOG_MS)
                if ((triggered && assistantSessionWasVisible) || stuckTriggered || pausedForSession) {
                    triggered = false
                    triggeredAtMs = 0L
                    assistantSessionWasVisible = false
                    pausedForSession = false
                    recordState("Resuming offline wake-word listening")
                    handler.postDelayed({ if (!destroyed && !triggered) startWakeListening() }, 400L)
                }
            }
            handler.postDelayed(this, 500L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        createChannel()
        try {
            ServiceCompat.startForeground(
                this,
                NOTIFICATION_ID,
                buildNotification("Starting offline wake-word engine"),
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
                } else {
                    0
                }
            )
        } catch (se: SecurityException) {
            Log.w("SimmuWakeWord", "Android 15 blocked background microphone FGS start: ${se.message}")
            recordState("Open Simmu once to arm offline wake word")
            stopSelf()
            return
        }
        recordState("Initializing local keyword spotter")
        runCatching {
            val filter = IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_OFF)
                addAction(Intent.ACTION_USER_PRESENT)
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                registerReceiver(screenLockReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
            } else {
                registerReceiver(screenLockReceiver, filter)
            }
        }
        handler.postDelayed(resumeCheck, 1000L)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_WAKE_ENABLED, false).apply()
                stopListening()
                releaseCpuWakeLock()
                recordState("Wake-word listening stopped")
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return START_NOT_STICKY
            }
            ACTION_RESUME -> {
                triggered = false
                assistantSessionWasVisible = false
            }
        }
        startWakeListening()
        return START_STICKY
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        super.onTaskRemoved(rootIntent)
        // Do NOT call startForegroundService from background on Android 14/15 (throws SecurityException).
        // START_STICKY + stopWithTask="false" keeps the already-running microphone FGS alive automatically.
    }

    private fun acquireCpuWakeLock() {
        runCatching {
            if (cpuWakeLock?.isHeld == true) return
            val pm = getSystemService(PowerManager::class.java)
            cpuWakeLock = pm?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "simmu:wakeword_cpu")?.apply {
                setReferenceCounted(false)
                acquire()
            }
        }
    }

    private fun releaseCpuWakeLock() {
        runCatching {
            if (cpuWakeLock?.isHeld == true) cpuWakeLock?.release()
        }
        cpuWakeLock = null
    }

    @Synchronized
    private fun startWakeListening() {
        if (destroyed || triggered || listening) return
        val mode = getWakeMode()
        if (mode == MODE_OFF) {
            stopListening()
            releaseCpuWakeLock()
            return
        }
        if (mode == MODE_UNLOCKED_ONLY && isDeviceLocked()) {
            stopListening()
            releaseCpuWakeLock()
            recordState("Paused while screen locked (only when unlocked)")
            updateNotification("Wake-word paused while locked")
            return
        }
        if (getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_SESSION_VISIBLE, false)) {
            pausedForSession = true
            return
        }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED) {
            failAndStop("Microphone permission is missing")
            return
        }

        try {
            if (spotter == null) {
                val model = getKwsModelConfig(type = 1)
                    ?: throw IllegalStateException("English keyword model configuration unavailable")
                val config = KeywordSpotterConfig(
                    featConfig = getFeatureConfig(sampleRate = SAMPLE_RATE, featureDim = 80),
                    modelConfig = model,
                    keywordsFile = KEYWORDS_FILE,
                    keywordsScore = 3.2f,
                    keywordsThreshold = 0.08f,
                    maxActivePaths = 8,
                    numTrailingBlanks = 1
                )
                spotter = KeywordSpotter(assetManager = assets, config = config)
                Log.i("SimmuWakeWord", "KeywordSpotter initialized (score=3.2, threshold=0.08)")
            }
            val minBytes = AudioRecord.getMinBufferSize(
                SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
            )
            if (minBytes <= 0) throw IllegalStateException("Unsupported microphone audio format ($minBytes)")
            // Prefer MIC over VOICE_RECOGNITION: Samsung S24 attenuates VOICE_RECOGNITION when screen is off
            val record = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                maxOf(minBytes * 2, SAMPLE_RATE * 2 / 5)
            )
            if (record.state != AudioRecord.STATE_INITIALIZED) {
                record.release()
                throw IllegalStateException("Android microphone could not be initialized")
            }
            audioRecord = record
            acquireCpuWakeLock()
            val stream = spotter!!.createStream()
            record.startRecording()
            listening = true
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_WAKE_ENABLED, true).apply()
            recordState("Listening locally for Simmu, gal suni / Simmu, wakey wakey / Hi Simmu")
            updateNotification("Offline wake-word active (always listening)")
            Log.i("SimmuWakeWord", "AudioRecord started; listening locally for wake phrases")
            worker = thread(name = "SimmuOfflineWakeWord", isDaemon = true) {
                val buffer = ShortArray(SAMPLE_RATE / 10)
                // Keep a 300ms pre-roll ring buffer so the first syllable after silence is never clipped
                val preRoll = ArrayDeque<FloatArray>(3)
                var lastVoiceEnergyAtMs = System.currentTimeMillis()
                var wasInSilence = false
                try {
                    while (listening && !destroyed && !triggered) {
                        val count = record.read(buffer, 0, buffer.size, AudioRecord.READ_BLOCKING)
                        if (count > 0) {
                            var sumSq = 0.0
                            var maxAbs = 0
                            for (i in 0 until count) {
                                val s = buffer[i].toInt()
                                val a = if (s < 0) -s else s
                                if (a > maxAbs) maxAbs = a
                                val v = s.toDouble()
                                sumSq += v * v
                            }
                            val rms = kotlin.math.sqrt(sumSq / count)
                            // Smooth adaptive gain: boost quiet room-distance speech without clipping normal speech
                            val peakNorm = maxAbs / 32768.0f
                            val gain = if (peakNorm in 0.004f..0.25f) {
                                (0.35f / peakNorm).coerceIn(1.0f, 3.0f)
                            } else {
                                1.0f
                            }
                            val samples = FloatArray(count) { ((buffer[it] / 32768.0f) * gain).coerceIn(-1.0f, 1.0f) }
                            val now = System.currentTimeMillis()
                            if (rms >= VOICE_ACTIVITY_RMS_THRESHOLD) {
                                if (wasInSilence) {
                                    // Flush pre-roll frames before current frame so wake phrase onset is preserved
                                    for (prev in preRoll) {
                                        stream.acceptWaveform(prev, sampleRate = SAMPLE_RATE)
                                    }
                                    preRoll.clear()
                                    wasInSilence = false
                                }
                                lastVoiceEnergyAtMs = now
                            } else if (now - lastVoiceEnergyAtMs > SILENCE_HANGOVER_MS) {
                                if (!wasInSilence) {
                                    spotter?.reset(stream)
                                    wasInSilence = true
                                }
                                if (preRoll.size >= 3) preRoll.removeFirst()
                                preRoll.addLast(samples)
                                continue
                            }

                            stream.acceptWaveform(samples, sampleRate = SAMPLE_RATE)
                            while (spotter?.isReady(stream) == true) {
                                spotter?.decode(stream)
                                val result = spotter?.getResult(stream)?.keyword.orEmpty()
                                if (result.isNotBlank()) {
                                    Log.i("SimmuWakeWord", "Detected wake phrase: $result (rms=${rms.toInt()})")
                                    spotter?.reset(stream)
                                    triggered = true
                                    triggeredAtMs = System.currentTimeMillis()
                                    listening = false
                                    handler.post {
                                        if (!destroyed) {
                                            recordState("Wake phrase detected: $result")
                                            updateNotification("Wake phrase detected")
                                            launchAssistant()
                                        }
                                    }
                                    break
                                }
                            }
                        } else if (count < 0) {
                            throw IllegalStateException("Microphone read failed ($count)")
                        }
                    }
                } catch (e: Throwable) {
                    if (!destroyed && !triggered && !pausedForSession) {
                        Log.w("SimmuWakeWord", "Wake listener loop error: ${e.message}")
                        handler.post {
                            recordState("Mic busy — retrying wake listener...")
                            handler.postDelayed({ if (!destroyed && !triggered) startWakeListening() }, 2500L)
                        }
                    }
                } finally {
                    try { stream.release() } catch (_: Exception) { }
                    try { record.stop() } catch (_: Exception) { }
                    record.release()
                    if (audioRecord === record) audioRecord = null
                    listening = false
                }
            }
        } catch (e: Throwable) {
            listening = false
            Log.e("SimmuWakeWord", "Offline wake-word engine failed", e)
            failAndStop("Offline wake-word engine failed: ${e.message ?: e.javaClass.simpleName}")
        }
    }

    private fun launchAssistant() {
        Log.d("SimmuWakeWord", "Wake phrase triggered — launching Simmu Live")
        try {
            val pm = getSystemService(PowerManager::class.java)
            @Suppress("DEPRECATION")
            val wl = pm?.newWakeLock(
                PowerManager.SCREEN_BRIGHT_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP,
                "simmu:wakeword"
            )
            wl?.acquire(5_000L)

            val liveIntent = Intent(this, LiveWakeActivity::class.java).apply {
                addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP or
                        Intent.FLAG_ACTIVITY_NO_ANIMATION
                )
            }
            val pi = PendingIntent.getActivity(
                this,
                6405,
                liveIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            // High-priority full-screen intent wakes screen & bypasses Android 14/15 BAL block
            val wakeNotif = NotificationCompat.Builder(this, WAKE_TRIGGER_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_simmu)
                .setContentTitle("Simmu Live")
                .setContentText("Listening...")
                .setPriority(NotificationCompat.PRIORITY_MAX)
                .setCategory(NotificationCompat.CATEGORY_CALL)
                .setAutoCancel(true)
                .setTimeoutAfter(4_000L)
                .setFullScreenIntent(pi, true)
                .setContentIntent(pi)
                .build()
            getSystemService(NotificationManager::class.java).notify(WAKE_TRIGGER_NOTIFICATION_ID, wakeNotif)
            runCatching { startActivity(liveIntent) }
        } catch (_: Exception) {
            triggered = false
            recordState("Could not open Simmu Live")
            handler.postDelayed({ startWakeListening() }, 1500L)
        }
    }

    @Synchronized
    private fun stopListening() {
        listening = false
        try { audioRecord?.stop() } catch (_: Exception) { }
        audioRecord = null
        worker = null
    }

    private fun failAndStop(message: String) {
        recordState(message)
        updateNotification(message)
        stopListening()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun recordState(message: String) {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit()
            .putString(KEY_WAKE_STATUS, message)
            .putLong(KEY_WAKE_STATUS_TIME, System.currentTimeMillis())
            .apply()
    }

    private fun buildNotification(message: String): Notification =
        NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_simmu)
            .setContentTitle("Simmu wake word")
            .setContentText(message)
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()

    private fun updateNotification(message: String) {
        getSystemService(NotificationManager::class.java)
            .notify(NOTIFICATION_ID, buildNotification(message))
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Simmu wake word", NotificationManager.IMPORTANCE_LOW)
            )
            nm.createNotificationChannel(
                NotificationChannel(WAKE_TRIGGER_CHANNEL_ID, "Simmu Live Wake", NotificationManager.IMPORTANCE_HIGH).apply {
                    setSound(null, null)
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                }
            )
        }
    }

    override fun onDestroy() {
        destroyed = true
        runCatching { unregisterReceiver(screenLockReceiver) }
        handler.removeCallbacksAndMessages(null)
        stopListening()
        releaseCpuWakeLock()
        try { spotter?.release() } catch (_: Exception) { }
        spotter = null
        recordState("Wake-word service stopped")
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    companion object {
        const val ACTION_STOP = "com.kirxt.simmu.voice.STOP_WAKE_WORD"
        const val ACTION_RESUME = "com.kirxt.simmu.voice.RESUME_WAKE_WORD"
        const val PREFS = "simmu_voice"
        const val KEY_WAKE_ENABLED = "wake_word_enabled"
        const val KEY_WAKE_MODE = "wake_word_mode"
        const val MODE_OFF = "off"
        const val MODE_ALWAYS = "always"
        const val MODE_UNLOCKED_ONLY = "unlocked_only"
        const val KEY_SESSION_VISIBLE = "assistant_session_visible"
        const val KEY_WAKE_STATUS = "wake_word_status"
        const val KEY_WAKE_STATUS_TIME = "wake_word_status_time"
        private const val SAMPLE_RATE = 16000
        private const val KEYWORDS_FILE = "simmu_keywords.txt"
        private const val VOICE_ACTIVITY_RMS_THRESHOLD = 12.0
        private const val SILENCE_HANGOVER_MS = 3000L
        private const val TRIGGER_WATCHDOG_MS = 6000L
        private const val CHANNEL_ID = "simmu_wake_word"
        private const val WAKE_TRIGGER_CHANNEL_ID = "simmu_wake_trigger"
        private const val NOTIFICATION_ID = 6403
        private const val WAKE_TRIGGER_NOTIFICATION_ID = 6405
    }
}
