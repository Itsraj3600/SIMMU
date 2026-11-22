package com.kirxt.simmu.voice

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.app.NotificationCompat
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
    @Volatile private var listening = false
    @Volatile private var assistantSessionWasVisible = false
    @Volatile private var audioRecord: AudioRecord? = null
    @Volatile private var worker: Thread? = null
    private var spotter: KeywordSpotter? = null
    private val handler = Handler(Looper.getMainLooper())

    private val resumeCheck = object : Runnable {
        override fun run() {
            if (destroyed) return
            val visible = getSharedPreferences(PREFS, MODE_PRIVATE)
                .getBoolean(KEY_SESSION_VISIBLE, false)
            if (triggered && visible) assistantSessionWasVisible = true
            if (triggered && assistantSessionWasVisible && !visible) {
                triggered = false
                assistantSessionWasVisible = false
                recordState("Resuming offline wake-word listening")
                handler.postDelayed({ if (!destroyed && !triggered) startWakeListening() }, 400L)
            }
            handler.postDelayed(this, 500L)
        }
    }

    override fun onCreate() {
        super.onCreate()
        createChannel()
        startForeground(NOTIFICATION_ID, buildNotification("Starting offline wake-word engine"))
        recordState("Initializing local keyword spotter")
        handler.postDelayed(resumeCheck, 1000L)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopListening()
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

    @Synchronized
    private fun startWakeListening() {
        if (destroyed || triggered || listening) return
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
                    keywordsScore = 2.0f,
                    keywordsThreshold = 0.20f,
                    maxActivePaths = 4,
                    numTrailingBlanks = 2
                )
                spotter = KeywordSpotter(assetManager = assets, config = config)
            }
            val minBytes = AudioRecord.getMinBufferSize(
                SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
            )
            if (minBytes <= 0) throw IllegalStateException("Unsupported microphone audio format ($minBytes)")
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
            val stream = spotter!!.createStream()
            record.startRecording()
            listening = true
            recordState("Listening locally for Hi Simmu / Hey Simmu")
            updateNotification("Offline wake-word listening is active")
            worker = thread(name = "SimmuOfflineWakeWord", isDaemon = true) {
                val buffer = ShortArray(SAMPLE_RATE / 10)
                try {
                    while (listening && !destroyed && !triggered) {
                        val count = record.read(buffer, 0, buffer.size, AudioRecord.READ_BLOCKING)
                        if (count > 0) {
                            val samples = FloatArray(count) { buffer[it] / 32768.0f }
                            stream.acceptWaveform(samples, sampleRate = SAMPLE_RATE)
                            while (spotter?.isReady(stream) == true) {
                                spotter?.decode(stream)
                                val result = spotter?.getResult(stream)?.keyword.orEmpty()
                                if (result.isNotBlank()) {
                                    spotter?.reset(stream)
                                    triggered = true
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
                } catch (e: Exception) {
                    if (!destroyed && !triggered) {
                        handler.post { failAndStop("Offline microphone error: ${e.javaClass.simpleName}") }
                    }
                } finally {
                    try { stream.release() } catch (_: Exception) { }
                    try { record.stop() } catch (_: Exception) { }
                    record.release()
                    if (audioRecord === record) audioRecord = null
                    listening = false
                }
            }
        } catch (e: Exception) {
            listening = false
            failAndStop("Offline wake-word engine failed: ${e.message ?: e.javaClass.simpleName}")
        }
    }

    private fun launchAssistant() {
        try {
            startActivity(Intent(Intent.ACTION_ASSIST).addFlags(
                Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            ))
        } catch (_: Exception) {
            val launch = packageManager.getLaunchIntentForPackage(packageName)
                ?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            if (launch != null) startActivity(launch) else {
                triggered = false
                recordState("Could not open Simmu assistant")
                handler.postDelayed({ startWakeListening() }, 1500L)
            }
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
            getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Simmu wake word", NotificationManager.IMPORTANCE_LOW)
            )
        }
    }

    override fun onDestroy() {
        destroyed = true
        handler.removeCallbacksAndMessages(null)
        stopListening()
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
        const val KEY_SESSION_VISIBLE = "assistant_session_visible"
        const val KEY_WAKE_STATUS = "wake_word_status"
        const val KEY_WAKE_STATUS_TIME = "wake_word_status_time"
        private const val SAMPLE_RATE = 16000
        private const val KEYWORDS_FILE = "simmu_keywords.txt"
        private const val CHANNEL_ID = "simmu_wake_word"
        private const val NOTIFICATION_ID = 6403
    }
}
