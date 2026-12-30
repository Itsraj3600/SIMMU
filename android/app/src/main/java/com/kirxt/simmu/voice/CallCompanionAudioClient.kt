package com.kirxt.simmu.voice

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import androidx.core.content.ContextCompat
import java.io.BufferedInputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket
import kotlin.concurrent.thread

/**
 * Unified bi-directional 16kHz 16-bit mono PCM client for Simmu Call Companion Mode
 * (connects to simmu_bt_call_bridge.py on 100.86.4.2:18881).
 *
 * - Routes audio to S24 Earpiece (MODE_IN_COMMUNICATION, speakerphone off) with hardware AEC.
 * - Gracefully falls back to listen-only if RECORD_AUDIO isn't granted or mic is busy on cellular call.
 * - Shared singleton guard ensures notification controls & in-app popup never open two sockets at once.
 */
class CallCompanionAudioClient(
    private val context: Context,
    private val host: String,
    private val port: Int,
    private val token: String,
    private val enableMic: Boolean = true,
    private val onStatus: (String) -> Unit = {}
) {
    @Volatile private var running = false
    @Volatile var micMuted: Boolean = false
    private var socket: Socket? = null
    private var aec: AcousticEchoCanceler? = null
    private var rxThread: Thread? = null
    private var txThread: Thread? = null

    fun start() {
        if (running) return
        running = true
        val am = context.applicationContext.getSystemService(AudioManager::class.java)
        @Suppress("DEPRECATION")
        runCatching {
            am?.mode = AudioManager.MODE_IN_COMMUNICATION
            am?.isSpeakerphoneOn = false
        }

        rxThread = thread(name = "SimmuCompanionRx", isDaemon = true) {
            try {
                onStatus("Connecting to call audio…")
                val sock = Socket()
                sock.connect(InetSocketAddress(host, port), 5000)
                sock.tcpNoDelay = true
                socket = sock

                val out: OutputStream = sock.getOutputStream()
                val input = BufferedInputStream(sock.getInputStream())
                out.write("AUTH $token\n".toByteArray(Charsets.UTF_8))
                out.flush()

                val lineBuf = StringBuilder()
                while (true) {
                    val b = input.read()
                    if (b == -1 || b == '\n'.code) break
                    lineBuf.append(b.toChar())
                }
                val resp = lineBuf.toString().trim()
                if (!resp.startsWith("OK")) {
                    onStatus("Auth failed: $resp")
                    stop()
                    return@thread
                }

                val hasMicPerm = ContextCompat.checkSelfPermission(
                    context.applicationContext,
                    Manifest.permission.RECORD_AUDIO
                ) == PackageManager.PERMISSION_GRANTED
                if (enableMic && hasMicPerm) {
                    startMicLoop(out)
                } else {
                    onStatus(if (!enableMic) "Listening live (S24 call)" else "Listen-only (no mic permission)")
                }

                val minBuf = AudioTrack.getMinBufferSize(
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_OUT_MONO,
                    AudioFormat.ENCODING_PCM_16BIT
                ).coerceAtLeast(3200)
                val track = AudioTrack.Builder()
                    .setAudioAttributes(
                        AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                            .build()
                    )
                    .setAudioFormat(
                        AudioFormat.Builder()
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(SAMPLE_RATE)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                            .build()
                    )
                    .setBufferSizeInBytes(minBuf * 2)
                    .setTransferMode(AudioTrack.MODE_STREAM)
                    .build()

                track.play()
                val buf = ByteArray(3200)
                try {
                    while (running) {
                        val n = input.read(buf)
                        if (n <= 0) break
                        track.write(buf, 0, n)
                    }
                } finally {
                    runCatching { track.stop() }
                    runCatching { track.release() }
                }
            } catch (e: Exception) {
                if (running) onStatus("Audio ended: ${e.message}")
            } finally {
                stop()
            }
        }
    }

    @SuppressLint("MissingPermission")
    private fun startMicLoop(out: OutputStream) {
        txThread = thread(name = "SimmuCompanionTx", isDaemon = true) {
            val minBuf = AudioRecord.getMinBufferSize(
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT
            ).coerceAtLeast(3200)
            var recorder: AudioRecord? = null
            try {
                recorder = AudioRecord(
                    MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    minBuf * 2
                )
                if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                    onStatus("Listen-only (mic busy on cellular call)")
                    return@thread
                }
                if (AcousticEchoCanceler.isAvailable()) {
                    runCatching {
                        aec = AcousticEchoCanceler.create(recorder.audioSessionId)?.apply {
                            enabled = true
                        }
                    }
                }
                recorder.startRecording()
                onStatus("Companion Mode live (Earpiece · 2-way)")
                val buf = ByteArray(3200)
                while (running) {
                    val n = recorder.read(buf, 0, buf.size)
                    if (n > 0 && !micMuted) {
                        out.write(buf, 0, n)
                        out.flush()
                    }
                }
            } catch (_: Exception) {
                if (running) onStatus("Listen-only (mic busy)")
            } finally {
                runCatching { aec?.release() }
                aec = null
                runCatching { recorder?.stop() }
                runCatching { recorder?.release() }
            }
        }
    }

    fun stop() {
        running = false
        runCatching { aec?.release() }
        aec = null
        runCatching { socket?.close() }
        socket = null
        val am = context.applicationContext.getSystemService(AudioManager::class.java)
        runCatching { am?.mode = AudioManager.MODE_NORMAL }
    }

    companion object {
        private const val SAMPLE_RATE = 16000
        private val lock = Any()
        @Volatile private var activeClient: CallCompanionAudioClient? = null

        fun startShared(
            context: Context,
            token: String,
            host: String = "100.86.4.2",
            port: Int = 18881,
            enableMic: Boolean = true,
            onStatus: (String) -> Unit = {}
        ) {
            synchronized(lock) {
                activeClient?.stop()
                val client = CallCompanionAudioClient(
                    context = context.applicationContext,
                    host = host,
                    port = port,
                    token = token,
                    enableMic = enableMic,
                    onStatus = onStatus
                )
                activeClient = client
                client.start()
            }
        }

        fun setSharedMicMuted(muted: Boolean) {
            activeClient?.micMuted = muted
        }

        fun stopShared() {
            synchronized(lock) {
                activeClient?.stop()
                activeClient = null
            }
        }
    }
}
