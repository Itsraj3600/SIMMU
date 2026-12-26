package com.kirxt.simmu.voice

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor
import android.os.Build
import android.util.Base64
import android.util.Log
import androidx.core.content.ContextCompat
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.math.sqrt

/**
 * Real-time bidirectional Gemini Live API WebSocket client.
 * - Handles BOTH text and binary (ByteString) WebSocket frames from Google's BidiGenerateContent API
 * - Automatically falls back across supported Gemini Live native-audio models if one is unavailable
 * - Streams 16kHz 16-bit PCM mono mic input and plays 24kHz 16-bit PCM mono neural audio
 */
class GeminiLiveClient(
    private val context: Context,
    private val apiKey: String,
    private val voiceName: String,
    private val systemPrompt: String,
    private val onState: (String) -> Unit,
    private val onUserTranscript: (String) -> Unit,
    private val onAssistantTranscript: (String) -> Unit,
    private val onTurnComplete: () -> Unit,
    private val onAmplitude: (Float) -> Unit,
    private val onToolCall: (name: String, args: JSONObject) -> String,
    private val onError: (String) -> Unit,
    private val preserveInCallMode: Boolean = false
) {
    // Do not set pingInterval(): Google's Gemini Live BidiGenerateContent WebSocket
    // does not reliably reply to RFC 6455 Ping frames, which causes OkHttp to kill
    // healthy sessions with "sent ping but didn't receive pong within 20000ms".
    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .writeTimeout(20, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    private val toolExecutor: ExecutorService = Executors.newSingleThreadExecutor { r ->
        Thread(r, "SimmuGeminiLiveTool").apply { isDaemon = true }
    }

    private val modelCandidates = listOf(
        "models/gemini-3.8-live",
        "models/gemini-4-live",
        "models/gemini-2.5-flash-native-audio-latest"
    )

    @Volatile private var closed = false
    @Volatile private var muted = false
    @Volatile private var setupComplete = false
    @Volatile private var candidateIndex = 0
    @Volatile private var reconnectAttempts = 0
    @Volatile private var lastSpeakerAudioAtMs = 0L
    @Volatile private var speakerMuteUntilMs = 0L
    private var webSocket: WebSocket? = null
    private var audioRecord: AudioRecord? = null
    private var echoCanceler: AcousticEchoCanceler? = null
    private var noiseSuppressor: NoiseSuppressor? = null
    private var audioTrack: AudioTrack? = null
    private var previousAudioMode: Int? = null
    private var micThread: Thread? = null
    private var playbackThread: Thread? = null
    private val audioQueue = LinkedBlockingQueue<ByteArray>(256)
    private val trackLock = Any()

    fun setMuted(isMuted: Boolean) {
        muted = isMuted
        if (isMuted) onAmplitude(0f)
    }

    fun start() {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            onError("Microphone permission is required for Simmu Live.")
            return
        }
        enableVoiceCommunicationAudioMode()
        initAudioTrack()
        startPlaybackThread()
        connectCandidate(0)
    }

    @Suppress("DEPRECATION")
    private fun enableVoiceCommunicationAudioMode() {
        runCatching {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            previousAudioMode = am.mode
            if (!preserveInCallMode) {
                am.mode = AudioManager.MODE_IN_COMMUNICATION
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val speaker = am.availableCommunicationDevices
                    .firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                if (speaker != null) {
                    am.setCommunicationDevice(speaker)
                }
            }
            am.isSpeakerphoneOn = true
        }
    }

    @Suppress("DEPRECATION")
    private fun restoreAudioMode() {
        runCatching {
            val am = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            if (!preserveInCallMode) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    am.clearCommunicationDevice()
                }
                am.isSpeakerphoneOn = false
                previousAudioMode?.let { am.mode = it }
            }
            previousAudioMode = null
        }
    }

    fun sendTextTurn(promptText: String): Boolean {
        val ws = webSocket ?: return false
        if (!setupComplete || closed || promptText.isBlank()) return false
        return try {
            val payload = JSONObject().put(
                "clientContent",
                JSONObject()
                    .put(
                        "turns",
                        JSONArray().put(
                            JSONObject()
                                .put("role", "user")
                                .put("parts", JSONArray().put(JSONObject().put("text", promptText)))
                        )
                    )
                    .put("turnComplete", true)
            )
            ws.send(payload.toString())
        } catch (_: Exception) {
            false
        }
    }

    private fun connectCandidate(index: Int) {
        if (closed) return
        candidateIndex = index
        setupComplete = false
        val model = modelCandidates[index]
        val shortName = model.removePrefix("models/")
        Log.d(TAG, "Connecting Gemini Live model=$shortName")
        onState("Connecting ($shortName)...")

        val wsUrl = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key=$apiKey"
        val request = Request.Builder()
            .url(wsUrl)
            .header("x-goog-api-key", apiKey)
            .build()
        webSocket = httpClient.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(ws: WebSocket, response: Response) {
                if (closed || ws !== webSocket) return
                Log.d(TAG, "WebSocket open, sending setup for $shortName")
                onState("Configuring Live...")
                ws.send(buildSetupPayload(model).toString())
            }

            override fun onMessage(ws: WebSocket, text: String) {
                if (!closed && ws === webSocket) handleServerMessage(ws, text)
            }

            override fun onMessage(ws: WebSocket, bytes: ByteString) {
                if (!closed && ws === webSocket) handleServerMessage(ws, bytes.utf8())
            }

            override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                if (closed || ws !== webSocket) return
                val code = response?.code
                Log.e(TAG, "WebSocket failure code=$code msg=${t.message}")
                if (setupComplete && code == null && reconnectAttempts < 3) {
                    reconnectAttempts++
                    stopMicStreaming()
                    onState("Reconnecting ($reconnectAttempts/3)...")
                    thread(name = "SimmuGeminiReconnect", isDaemon = true) {
                        try { Thread.sleep(900L) } catch (_: Exception) {}
                        if (!closed) connectCandidate(candidateIndex)
                    }
                    return
                }
                val msg = when (code) {
                    400, 401, 403 -> "Gemini API key was rejected (HTTP $code). Check your key in Live settings."
                    429 -> "Gemini Live rate limit reached. Try again shortly."
                    else -> "Gemini Live connection error: ${t.message ?: "network error"}"
                }
                onError(msg)
            }

            override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                if (closed || ws !== webSocket) return
                Log.w(TAG, "WebSocket closed code=$code reason=$reason setupComplete=$setupComplete")
                if (!setupComplete && candidateIndex + 1 < modelCandidates.size) {
                    connectCandidate(candidateIndex + 1)
                } else if (!setupComplete) {
                    onError("Gemini Live closed ($code): ${reason.ifBlank { "model unavailable for this API key" }}")
                } else if (code != 1000 && reconnectAttempts < 3) {
                    reconnectAttempts++
                    stopMicStreaming()
                    onState("Reconnecting ($reconnectAttempts/3)...")
                    thread(name = "SimmuGeminiReconnect", isDaemon = true) {
                        try { Thread.sleep(900L) } catch (_: Exception) {}
                        if (!closed) connectCandidate(candidateIndex)
                    }
                } else {
                    stopMicStreaming()
                    onState("Disconnected ($code)")
                }
            }
        })
    }

    fun sendVideoFrame(jpegBytes: ByteArray): Boolean {
        val ws = webSocket ?: return false
        if (!setupComplete || closed || jpegBytes.isEmpty()) return false
        return try {
            val b64 = Base64.encodeToString(jpegBytes, Base64.NO_WRAP)
            val payload = JSONObject().put(
                "realtimeInput",
                JSONObject().put(
                    "video",
                    JSONObject()
                        .put("data", b64)
                        .put("mimeType", "image/jpeg")
                )
            )
            ws.send(payload.toString())
        } catch (_: Exception) {
            false
        }
    }

    fun interruptPlayback() {
        audioQueue.clear()
        speakerMuteUntilMs = 0L
        lastSpeakerAudioAtMs = 0L
        synchronized(trackLock) {
            runCatching {
                audioTrack?.pause()
                audioTrack?.flush()
                audioTrack?.play()
            }
        }
    }

    private fun stopMicStreaming() {
        micThread?.interrupt()
        micThread = null
        try { audioRecord?.stop() } catch (_: Exception) {}
        try { echoCanceler?.release() } catch (_: Exception) {}
        try { noiseSuppressor?.release() } catch (_: Exception) {}
        try { audioRecord?.release() } catch (_: Exception) {}
        audioRecord = null
        echoCanceler = null
        noiseSuppressor = null
    }

    fun stop() {
        closed = true
        try { webSocket?.close(1000, "closed") } catch (_: Exception) {}
        webSocket = null
        stopMicStreaming()
        audioQueue.clear()
        playbackThread?.interrupt()
        playbackThread = null
        synchronized(trackLock) {
            try { audioTrack?.pause(); audioTrack?.flush(); audioTrack?.release() } catch (_: Exception) {}
            audioTrack = null
        }
        restoreAudioMode()
        toolExecutor.shutdownNow()
        httpClient.dispatcher.executorService.shutdown()
    }

    private fun buildSetupPayload(model: String): JSONObject {
        val phoneTool = JSONObject()
            .put("name", "simmu_phone_action")
            .put("description", "Execute any phone command on Kirat's Galaxy S24: open apps, install apps from Play Store, play songs on YouTube, message on WhatsApp, send SMS, place calls, control flashlight/volume/battery/settings/alarms.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject().put(
                            "command",
                            JSONObject()
                                .put("type", "STRING")
                                .put("description", "Natural phone command, e.g. 'install Free Fire from Play Store', 'open YouTube play Casa Tupka by Yo Yo Honey Singh', 'message hi to Prabh Sandhu on WhatsApp', 'open Spotify', 'call Dad'.")
                        )
                    )
                    .put("required", JSONArray().put("command"))
            )
        val readScreenTool = JSONObject()
            .put("name", "simmu_screen_read")
            .put("description", "Read the visible buttons, text fields, and labels on whatever app is currently open on Kirat's Galaxy S24.")
            .put("parameters", JSONObject().put("type", "OBJECT").put("properties", JSONObject()))
        val actScreenTool = JSONObject()
            .put("name", "simmu_screen_act")
            .put("description", "Interact with ANY app on Kirat's Galaxy S24: tap a button/text, type into a text box, scroll_down, scroll_up, back, home, notifications, quick_settings.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("action", JSONObject().put("type", "STRING").put("description", "One of: tap, type, scroll_down, scroll_up, back, home, recents, notifications, quick_settings"))
                            .put("target", JSONObject().put("type", "STRING").put("description", "Visible button/label text to tap"))
                            .put("text", JSONObject().put("type", "STRING").put("description", "Text to type into the active input box"))
                    )
                    .put("required", JSONArray().put("action"))
            )
        val cameraLookTool = JSONObject()
            .put("name", "simmu_camera_look")
            .put("description", "Capture one ephemeral, privacy-safe live frame from Kirat's Galaxy S24 back or front camera (never saved to disk or cloud) so you can immediately see and describe what is in front of the phone.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject().put(
                            "facing",
                            JSONObject()
                                .put("type", "STRING")
                                .put("description", "Which camera to look through: 'back' (rear camera, default) or 'front' (selfie camera).")
                        )
                    )
            )
        val callAgentTool = JSONObject()
            .put("name", "simmu_call_agent")
            .put("description", "Place an IMMEDIATE live phone call RIGHT NOW from Kirat's Galaxy S24 Rogers SIM on speakerphone AND speak autonomously with the other person. NEVER use this when Kirat asks to SCHEDULE a call for a future time — use simmu_schedule_task instead!")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("target", JSONObject().put("type", "STRING").put("description", "Contact name or phone number to call (e.g. 'Mom', 'Dad', 'Prabh', '+18075551234')"))
                            .put("goal", JSONObject().put("type", "STRING").put("description", "Exact instruction for what Simmu should say, ask, or accomplish on the phone call"))
                    )
                    .put("required", JSONArray().put("target").put("goal"))
            )
        val scheduleTaskTool = JSONObject()
            .put("name", "simmu_schedule_task")
            .put("description", "Schedule a future phone call, AI voice call, SMS text, WhatsApp message, email, or command natively on Kirat's Galaxy S24. ALWAYS use this whenever Kirat asks to schedule something for later, tomorrow, at a specific time, or in X minutes/hours — NEVER execute immediately!")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("kind", JSONObject().put("type", "STRING").put("description", "One of: call, call_agent, sms, whatsapp, email, command"))
                            .put("target", JSONObject().put("type", "STRING").put("description", "Contact name, phone number, or email address"))
                            .put("when", JSONObject().put("type", "STRING").put("description", "When to run: natural time like 'tomorrow at 10 am', 'in 30 minutes', or ISO-8601 like '2026-12-07T10:00:00'"))
                            .put("subject", JSONObject().put("type", "STRING").put("description", "Optional email subject or call topic"))
                            .put("body", JSONObject().put("type", "STRING").put("description", "Message text, email body, AI call goal, or command to execute"))
                    )
                    .put("required", JSONArray().put("kind").put("target").put("when"))
            )
        val listScheduledTool = JSONObject()
            .put("name", "simmu_list_scheduled_tasks")
            .put("description", "List all upcoming scheduled calls, texts, WhatsApp messages, emails, and commands saved on Kirat's Galaxy S24.")
            .put("parameters", JSONObject().put("type", "OBJECT").put("properties", JSONObject()))
        val autonomousBackendTool = JSONObject()
            .put("name", "simmu_autonomous_backend")
            .put("description", "Autonomously run commands on Kirat's Homelab or KiratsPC, OR use Antigravity as backend to add features, fix bugs, or self-update the Simmu app/server.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("target", JSONObject().put("type", "STRING").put("description", "Target machine/backend: 'homelab', 'kirats_pc', or 'antigravity'"))
                            .put("title", JSONObject().put("type", "STRING").put("description", "Short task title"))
                            .put("instructions", JSONObject().put("type", "STRING").put("description", "Exact shell command, Homelab/PC action, or Antigravity self-update instructions"))
                    )
                    .put("required", JSONArray().put("target").put("instructions"))
            )
        val liveTaskTool = JSONObject()
            .put("name", "simmu_plan_or_run_task")
            .put("description", "Plan or execute any real action on Kirat's Phone, Homelab, Plex, KiratsPC, or SIMMU itself. Call with confirmed=false first to get the plan and verbally ask Kirat to confirm (unless Level 4 God Mode auto-runs it); once Kirat says yes, call with confirmed=true.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("task", JSONObject().put("type", "STRING").put("description", "Clear description of the task to plan or execute"))
                            .put("confirmed", JSONObject().put("type", "BOOLEAN").put("description", "false to plan/check permission first; true once Kirat verbally confirmed"))
                    )
                    .put("required", JSONArray().put("task").put("confirmed"))
            )
        val checkTaskProgressTool = JSONObject()
            .put("name", "simmu_check_task_progress")
            .put("description", "Check live step-by-step progress of a running background job by job_id so you can verbally narrate what is happening until done.")
            .put(
                "parameters",
                JSONObject()
                    .put("type", "OBJECT")
                    .put(
                        "properties",
                        JSONObject()
                            .put("job_id", JSONObject().put("type", "STRING").put("description", "The job_id returned by simmu_plan_or_run_task"))
                    )
                    .put("required", JSONArray().put("job_id"))
            )
        val endSessionTool = JSONObject()
            .put("name", "simmu_end_session")
            .put("description", "Close Simmu Live and return to sleep/lock screen. Call this whenever Kirat says bye, goodbye, close, go to sleep, lock screen, or band kar.")
            .put("parameters", JSONObject().put("type", "OBJECT").put("properties", JSONObject()))
        if (model.contains("3.8") || model.contains("gemini-4")) {
            phoneTool.put("behavior", "NON_BLOCKING")
            readScreenTool.put("behavior", "NON_BLOCKING")
            actScreenTool.put("behavior", "NON_BLOCKING")
            cameraLookTool.put("behavior", "NON_BLOCKING")
            callAgentTool.put("behavior", "NON_BLOCKING")
            scheduleTaskTool.put("behavior", "NON_BLOCKING")
            listScheduledTool.put("behavior", "NON_BLOCKING")
            autonomousBackendTool.put("behavior", "NON_BLOCKING")
            liveTaskTool.put("behavior", "NON_BLOCKING")
            checkTaskProgressTool.put("behavior", "NON_BLOCKING")
            endSessionTool.put("behavior", "NON_BLOCKING")
        }
        val declarations = JSONArray()
            .put(phoneTool)
            .put(readScreenTool)
            .put(actScreenTool)
            .put(cameraLookTool)
            .put(callAgentTool)
            .put(scheduleTaskTool)
            .put(listScheduledTool)
            .put(autonomousBackendTool)
            .put(liveTaskTool)
            .put(checkTaskProgressTool)
            .put(endSessionTool)

        val setup = JSONObject()
            .put("model", model)
            .put(
                "generationConfig",
                JSONObject()
                    .put("responseModalities", JSONArray().put("AUDIO"))
                    .put(
                        "speechConfig",
                        JSONObject().put(
                            "voiceConfig",
                            JSONObject().put(
                                "prebuiltVoiceConfig",
                                JSONObject().put("voiceName", voiceName)
                            )
                        )
                    )
            )
            .put(
                "systemInstruction",
                JSONObject().put(
                    "parts",
                    JSONArray().put(
                        JSONObject().put(
                            "text",
                            systemPrompt + "\n\nLIVE VOICE EXECUTION & PURE PUNJABI RULES:\n" +
                                "- Whenever Kirat asks you to perform a real action on his Phone, Homelab, Plex, KiratsPC, or SIMMU itself, call `simmu_plan_or_run_task(task, confirmed=false)` first.\n" +
                                "- If it returns needs_confirmation, verbally explain the concise plan and ask Kirat to confirm. Once he says yes/ok, call `simmu_plan_or_run_task(task, confirmed=true)`, then use `simmu_check_task_progress(job_id)` to narrate live steps until done.\n" +
                                "- ZERO BLUFFING: Never pretend to check or run anything without calling a tool. If a tool fails, state the exact reason honestly.\n" +
                                "- PURE THETH PUNJABI: When speaking Punjabi, use 100% pure Punjabi (`mainu`, `ik taan`, `hor dass`, `oh`, `kehre`, `taan nahi`, `kyonki`, `kar dindi aan`) — NEVER mix Hindi words (`mujhe`, `ek toh`, `keh raha hai`, `woh`, `aur bata`, `kaunse`, `kyunki`)."
                        )
                    )
                )
            )
            .put("inputAudioTranscription", JSONObject())
            .put("outputAudioTranscription", JSONObject())
            .put(
                "tools",
                JSONArray().put(
                    JSONObject().put("functionDeclarations", declarations)
                )
            )

        return JSONObject().put("setup", setup)
    }

    private fun handleServerMessage(ws: WebSocket, raw: String) {
        val json = runCatching { JSONObject(raw) }.getOrNull() ?: return

        if (json.has("setupComplete")) {
            Log.d(TAG, "Gemini Live setupComplete!")
            setupComplete = true
            reconnectAttempts = 0
            onState("Live · Listening")
            startMicStreaming(ws)
            return
        }

        val serverContent = json.optJSONObject("serverContent")
        if (serverContent != null) {
            if (serverContent.optBoolean("interrupted", false)) {
                interruptPlayback()
                onState("Live · Listening")
            }

            serverContent.optJSONObject("inputTranscription")?.optString("text")?.takeIf { it.isNotBlank() }?.let {
                onUserTranscript(it)
            }
            serverContent.optJSONObject("outputTranscription")?.optString("text")?.takeIf { it.isNotBlank() }?.let {
                onAssistantTranscript(it)
            }

            val parts = serverContent.optJSONObject("modelTurn")?.optJSONArray("parts")
            if (parts != null) {
                for (i in 0 until parts.length()) {
                    val part = parts.optJSONObject(i) ?: continue
                    val inline = part.optJSONObject("inlineData")
                    if (inline != null) {
                        val b64 = inline.optString("data", "")
                        if (b64.isNotBlank()) {
                            val pcm = Base64.decode(b64, Base64.DEFAULT)
                            onState("Live · Speaking")
                            writeAudio(pcm)
                        }
                    }
                }
            }

            if (serverContent.optBoolean("turnComplete", false)) {
                onState("Live · Listening")
                onTurnComplete()
            }
        }

        val toolCall = json.optJSONObject("toolCall")
        val calls = toolCall?.optJSONArray("functionCalls")
        if (calls != null && calls.length() > 0) {
            // Execute tools off OkHttp's WebSocket reader thread so slow actions
            // (camera capture, accessibility UI automation, phone commands) never stall incoming frames.
            val callItems = mutableListOf<Triple<String, String, JSONObject>>()
            for (i in 0 until calls.length()) {
                val fc = calls.optJSONObject(i) ?: continue
                callItems.add(
                    Triple(
                        fc.optString("id", ""),
                        fc.optString("name", ""),
                        fc.optJSONObject("args") ?: JSONObject()
                    )
                )
            }
            if (callItems.isNotEmpty() && !toolExecutor.isShutdown) {
                toolExecutor.execute {
                    if (closed || webSocket !== ws) return@execute
                    val responses = JSONArray()
                    for ((id, name, args) in callItems) {
                        if (closed || webSocket !== ws) return@execute
                        val outcome = runCatching { onToolCall(name, args) }.getOrElse { "Action failed: ${it.message}" }
                        responses.put(
                            JSONObject()
                                .put("id", id)
                                .put("name", name)
                                .put("response", JSONObject().put("result", outcome))
                        )
                    }
                    if (!closed && webSocket === ws) {
                        ws.send(JSONObject().put("toolResponse", JSONObject().put("functionResponses", responses)).toString())
                    }
                }
            }
        }
    }

    private fun initAudioTrack() {
        val sampleRate = 24000
        val minBuf = AudioTrack.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_OUT_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(4800)

        synchronized(trackLock) {
            audioTrack = AudioTrack.Builder()
                .setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .build()
                )
                .setAudioFormat(
                    AudioFormat.Builder()
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setSampleRate(sampleRate)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .build()
                )
                .setBufferSizeInBytes(minBuf * 2)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .build()
            audioTrack?.play()
        }
    }

    private fun startPlaybackThread() {
        playbackThread?.interrupt()
        playbackThread = thread(name = "SimmuGeminiLiveAudioOut", isDaemon = true) {
            try {
                while (!closed) {
                    val pcmBytes = audioQueue.poll(200, TimeUnit.MILLISECONDS) ?: continue
                    if (closed) break
                    val now = System.currentTimeMillis()
                    lastSpeakerAudioAtMs = now
                    val chunkMs = (pcmBytes.size / 48L).coerceAtLeast(30L)
                    speakerMuteUntilMs = now + chunkMs + 320L
                    if (pcmBytes.size >= 2) {
                        var sum = 0.0
                        var count = 0
                        var i = 0
                        while (i + 1 < pcmBytes.size) {
                            val sample = ((pcmBytes[i + 1].toInt() shl 8) or (pcmBytes[i].toInt() and 0xFF)).toShort().toDouble()
                            sum += sample * sample
                            count++
                            i += 2
                        }
                        if (count > 0) {
                            val rms = (sqrt(sum / count) / 14000.0).toFloat().coerceIn(0f, 1f)
                            onAmplitude(rms)
                        }
                    }
                    synchronized(trackLock) {
                        audioTrack?.write(pcmBytes, 0, pcmBytes.size)
                    }
                    lastSpeakerAudioAtMs = System.currentTimeMillis()
                    speakerMuteUntilMs = lastSpeakerAudioAtMs + 280L
                }
            } catch (_: InterruptedException) {
                // Clean shutdown
            } catch (_: Exception) {
                // Clean shutdown
            }
        }
    }

    private fun writeAudio(pcmBytes: ByteArray) {
        if (closed || pcmBytes.isEmpty()) return
        val now = System.currentTimeMillis()
        lastSpeakerAudioAtMs = now
        speakerMuteUntilMs = maxOf(speakerMuteUntilMs, now + 320L)
        if (!audioQueue.offer(pcmBytes)) {
            audioQueue.poll()
            audioQueue.offer(pcmBytes)
        }
    }

    private fun startMicStreaming(ws: WebSocket) {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            onError("Microphone permission is required for Gemini Live.")
            return
        }
        stopMicStreaming()
        val sampleRate = 16000
        val minBytes = AudioRecord.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(3200)

        // Retry briefly in case WakeWordService is still releasing its AudioRecord
        var record: AudioRecord? = null
        for (attempt in 0 until 4) {
            val candidate = AudioRecord(
                MediaRecorder.AudioSource.VOICE_COMMUNICATION,
                sampleRate,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                minBytes * 2
            )
            if (candidate.state == AudioRecord.STATE_INITIALIZED) {
                record = candidate
                break
            }
            candidate.release()
            try { Thread.sleep(180L) } catch (_: Exception) {}
        }
        if (record == null) {
            onError("Could not initialize Galaxy S24 microphone.")
            return
        }
        if (AcousticEchoCanceler.isAvailable()) {
            echoCanceler = runCatching {
                AcousticEchoCanceler.create(record.audioSessionId)?.apply { enabled = true }
            }.getOrNull()
        }
        if (NoiseSuppressor.isAvailable()) {
            noiseSuppressor = runCatching {
                NoiseSuppressor.create(record.audioSessionId)?.apply { enabled = true }
            }.getOrNull()
        }
        audioRecord = record
        record.startRecording()

        micThread = thread(name = "SimmuGeminiLiveMic", isDaemon = true) {
            val buffer = ByteArray(3200)
            try {
                while (!closed && webSocket === ws) {
                    val read = record.read(buffer, 0, buffer.size)
                    if (read > 0 && !muted) {
                        var sum = 0.0
                        var i = 0
                        while (i + 1 < read) {
                            val s = ((buffer[i + 1].toInt() shl 8) or (buffer[i].toInt() and 0xFF)).toShort().toDouble()
                            sum += s * s
                            i += 2
                        }
                        val rms = (sqrt(sum / (read / 2)) / 10000.0).toFloat().coerceIn(0f, 1f)
                        val nowMs = System.currentTimeMillis()
                        val speakerActive = audioQueue.isNotEmpty() || nowMs < speakerMuteUntilMs || (nowMs - lastSpeakerAudioAtMs) < 350L
                        // Half-duplex echo gate: avoid looping Simmu's loudspeaker voice back as user speech
                        if (speakerActive) {
                            onAmplitude(0f)
                            continue
                        }
                        onAmplitude(rms)

                        val chunk = if (read == buffer.size) buffer else buffer.copyOf(read)
                        val b64 = Base64.encodeToString(chunk, Base64.NO_WRAP)
                        val payload = JSONObject().put(
                            "realtimeInput",
                            JSONObject().put(
                                "audio",
                                JSONObject()
                                    .put("data", b64)
                                    .put("mimeType", "audio/pcm;rate=16000")
                            )
                        )
                        ws.send(payload.toString())
                    }
                }
            } catch (_: Exception) {
                // Clean shutdown
            }
        }
    }

    private companion object {
        const val TAG = "SimmuGeminiLive"
    }
}
