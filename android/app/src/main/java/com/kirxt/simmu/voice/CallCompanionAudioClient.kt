package com.kirxt.simmu.voice

import android.annotation.SuppressLint
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import java.io.BufferedInputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.Socket
import kotlin.concurrent.thread

/**
 * Bi-directional 16kHz 16-bit mono PCM client for Simmu Call Companion Mode
 * (connects to simmu_bt_call_bridge.py on 100.86.4.2:18881).
 *
 * - On OnePlus calls: full 2-way mic + speaker works seamlessly on Galaxy S24.
 * - On S24 cellular calls: gracefully falls back to listen-only if Android locks AudioRecord.
 */
class CallCompanionAudioClient(
    private val host: String,
    private val port: Int,
    private val token: String,
    private val enableMic: Boolean = true,
    private val onStatus: (String) -> Unit = {}
) {
    @Volatile private var running = false
    @Volatile var micMuted: Boolean = false
    private var socket: Socket? = null
    private var rxThread: Thread? = null
    private var txThread: Thread? = null

    fun start() {
        if (running) return
        running = true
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

                if (enableMic) {
                    startMicLoop(out)
                } else {
                    onStatus("Listening live (S24 call)")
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
                recorder.startRecording()
                onStatus("Companion Mode live (2-way audio)")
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
                runCatching { recorder?.stop() }
                runCatching { recorder?.release() }
            }
        }
    }

    fun stop() {
        running = false
        runCatching { socket?.close() }
        socket = null
    }

    companion object {
        private const val SAMPLE_RATE = 16000
    }
}
