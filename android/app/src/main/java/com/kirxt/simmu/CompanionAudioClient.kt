package com.kirxt.simmu

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.net.Socket

/**
 * Streams 16kHz 16-bit mono PCM between the Galaxy S24 Earpiece/Mic (with hardware AEC)
 * and kirxt-homelab's PulseAudio 3-way Companion Mode mixer (100.86.4.2:18881).
 */
object CompanionAudioClient {
    private const val SAMPLE_RATE = 16000
    private const val HOST = "100.86.4.2"
    private const val PORT = 18881

    @Volatile private var job: Job? = null
    @Volatile private var socket: Socket? = null

    @SuppressLint("MissingPermission")
    fun start(context: Context, token: String) {
        stop()
        val appCtx = context.applicationContext
        val am = appCtx.getSystemService(AudioManager::class.java)
        job = CoroutineScope(Dispatchers.IO).launch {
            var recorder: AudioRecord? = null
            var track: AudioTrack? = null
            var aec: AcousticEchoCanceler? = null
            try {
                // Route playback to S24 Earpiece (best echo isolation without wired headphones)
                @Suppress("DEPRECATION")
                runCatching {
                    am?.mode = AudioManager.MODE_IN_COMMUNICATION
                    am?.isSpeakerphoneOn = false
                }

                val sock = Socket(HOST, PORT)
                socket = sock
                val out = sock.getOutputStream()
                val inp = sock.getInputStream()
                out.write("AUTH $token\n".toByteArray(Charsets.UTF_8))
                out.flush()
                val respBuf = ByteArray(32)
                val n = inp.read(respBuf)
                if (n <= 0 || !String(respBuf, 0, n).startsWith("OK")) {
                    sock.close()
                    return@launch
                }

                val recBuf = maxOf(
                    3200,
                    AudioRecord.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                )
                recorder = AudioRecord(
                    MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    recBuf
                )
                if (AcousticEchoCanceler.isAvailable()) {
                    aec = AcousticEchoCanceler.create(recorder.audioSessionId)?.apply { enabled = true }
                }

                val playBuf = maxOf(
                    3200,
                    AudioTrack.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
                )
                track = AudioTrack.Builder()
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build()
                    )
                    .setAudioFormat(
                        AudioFormat.Builder()
                            .setSampleRate(SAMPLE_RATE)
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                            .build()
                    )
                    .setBufferSizeInBytes(playBuf)
                    .setTransferMode(AudioTrack.MODE_STREAM)
                    .build()

                recorder.startRecording()
                track.play()

                val playJob = launch {
                    val buf = ByteArray(3200)
                    while (isActive) {
                        val read = inp.read(buf)
                        if (read <= 0) break
                        track.write(buf, 0, read)
                    }
                }

                val micBuf = ByteArray(3200)
                while (isActive) {
                    val read = recorder.read(micBuf, 0, micBuf.size)
                    if (read > 0) {
                        out.write(micBuf, 0, read)
                    }
                }
                playJob.cancel()
            } catch (_: Exception) {
            } finally {
                runCatching { aec?.release() }
                runCatching { recorder?.stop(); recorder?.release() }
                runCatching { track?.stop(); track?.release() }
                runCatching { socket?.close() }
                socket = null
            }
        }
    }

    fun stop() {
        job?.cancel()
        job = null
        runCatching { socket?.close() }
        socket = null
    }
}
