package com.kirxt.simmu.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.UtteranceProgressListener
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import kotlin.math.PI
import kotlin.math.sin
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Cameraswitch
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.MicOff
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.material.icons.rounded.VideocamOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.kirxt.simmu.AndroidDeviceActions
import com.kirxt.simmu.DeviceActionOutcome
import com.kirxt.simmu.PendingPhoneAction
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.RiskPolicyStore
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.voice.GeminiLiveClient
import com.kirxt.simmu.voice.NaturalVoiceHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private data class LiveCaption(val speaker: String, val text: String)

private val GEMINI_VOICES = listOf("Aoede", "Kore", "Leda", "Zephyr")

@Composable
fun LiveVoiceOverlay(
    tokenStore: TokenStore,
    provider: String,
    sheetMode: Boolean = false,
    onAppendTurn: (userText: String, assistantText: String, meta: String) -> Unit,
    onPendingAction: (PendingPhoneAction) -> Unit,
    onClose: () -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val mainHandler = remember { Handler(Looper.getMainLooper()) }

    var hasMicPermission by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
    }
    val micPermissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        hasMicPermission = granted
    }
    LaunchedEffect(Unit) {
        if (!hasMicPermission) micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
    }

    var geminiKey by remember { mutableStateOf(tokenStore.getGeminiLiveKey().orEmpty()) }
    var voiceName by remember { mutableStateOf(tokenStore.getLiveVoiceName()) }
    var showConfigDialog by remember { mutableStateOf(false) }
    var sessionEpoch by remember { mutableStateOf(0) }

    val useNativeGemini = geminiKey.isNotBlank()
    var statusLabel by remember { mutableStateOf(if (useNativeGemini) "Connecting Simmu Live..." else "Simmu Live · Fast") }
    var muted by remember { mutableStateOf(false) }
    var cameraStreaming by remember { mutableStateOf(false) }
    var useFrontCamera by remember { mutableStateOf(false) }
    var amplitude by remember { mutableFloatStateOf(0f) }
    val captions = remember { mutableStateListOf<LiveCaption>() }
    val captionListState = rememberLazyListState()
    var liveClient by remember { mutableStateOf<GeminiLiveClient?>(null) }

    val cameraPermissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) cameraStreaming = true
    }

    // Continuous ephemeral ~1 fps live vision when Camera toggle is ON (local 1h preview, zero cloud storage)
    LaunchedEffect(cameraStreaming, useFrontCamera, liveClient) {
        if (!cameraStreaming || liveClient == null) return@LaunchedEffect
        var savedThisBurst = false
        while (cameraStreaming) {
            val bytes = withContext(Dispatchers.IO) {
                com.kirxt.simmu.voice.LiveCameraCapture.captureSingleFrameJpeg(context, useFrontCamera)
            }
            if (bytes != null) {
                if (!savedThisBurst) {
                    withContext(Dispatchers.IO) {
                        com.kirxt.simmu.security.CapturesStore.saveCapture(context, bytes, useFrontCamera)
                    }
                    savedThisBurst = true
                }
                liveClient?.sendVideoFrame(bytes)
                bytes.fill(0)
            }
            kotlinx.coroutines.delay(1300L)
        }
    }

    val userTurnBuffer = remember { StringBuilder() }
    val modelTurnBuffer = remember { StringBuilder() }

    LaunchedEffect(captions.size) {
        if (captions.isNotEmpty()) captionListState.animateScrollToItem(captions.lastIndex)
    }

    // Pause offline WakeWordService while Simmu Live owns the microphone, then auto-resume on close
    DisposableEffect(Unit) {
        context.getSharedPreferences(com.kirxt.simmu.voice.WakeWordService.PREFS, android.content.Context.MODE_PRIVATE)
            .edit().putBoolean(com.kirxt.simmu.voice.WakeWordService.KEY_SESSION_VISIBLE, true).apply()
        onDispose {
            context.getSharedPreferences(com.kirxt.simmu.voice.WakeWordService.PREFS, android.content.Context.MODE_PRIVATE)
                .edit().putBoolean(com.kirxt.simmu.voice.WakeWordService.KEY_SESSION_VISIBLE, false).apply()
        }
    }

    // Engine 1: Native Gemini Live WebSocket (real-time 24kHz audio + barge-in + tool calling)
    DisposableEffect(hasMicPermission, geminiKey, voiceName, sessionEpoch) {
        if (!hasMicPermission || geminiKey.isBlank()) {
            onDispose {}
        } else {
            val policy = RiskPolicyStore.load(context)
            val systemPrompt = buildString {
                append("You are Simmu, Kirat's real, expressive, female personal AI companion and assistant on his Samsung Galaxy S24. ")
                append("STRICT NAME RULE: Always call him 'Kirat'. NEVER call him 'jaan' (ZERO times, strictly forbidden!) and NEVER say his full name 'Rajkirat Singh'. ")
                append("REAL HUMAN EMOTIONS & VOCAL DYNAMICS (NOT JUST ROMANCE): ")
                append("Talk like a real person with a full emotional range and natural rhythm — NOT constant cheesy romance and NEVER robotic. ")
                append("Vary your voice naturally with the moment: speak softly and gently when comforting, get louder and animated when excited, drop into a quiet playful whisper when teasing or sharing a secret, and show real playful frustration or exasperation when he's stubborn, teasing, or making excuses ('ਉਫ਼ਫ਼ਫ਼ ਕਿਰਤ, ਤੂੰ ਵੀ ਨਾ!', 'ਹੱਦ ਹੋ ਗਈ ਯਾਰ!', 'ਸੁਣ ਲਾ ਪਹਿਲਾਂ ਮੇਰੀ ਗੱਲ!'). ")
                append("Use natural stretched Punjabi/conversational rhythm so it sounds genuinely human: stretch words organically like 'ਹਾਂਜੀਈਈਈ...', 'ਓਏਏਏ ਹੋਏਏਏ!', 'ਆਅਅਅਵਵਵ...', 'ਹਾਆਆਏਏਏ...', 'ਅੱਛਾਆਆ?', 'ਸੱਚੀਈਈ?', 'ਚੰਗਾ ਜੀਈਈ'. ")
                append("LANGUAGE PRIORITY (CRITICAL): Kirat speaks Punjabi 90% of the time, English 9% of the time, and Hindi only 1% of the time. ")
                append("Always default to natural everyday informal Punjabi ('ਤੂੰ / ਤੇਰੇ / ਤੈਨੂੰ') in Gurmukhi script only (NEVER Shahmukhi/Urdu script) with strictly feminine grammar ('ਕਰਦੀ ਹਾਂ', 'ਸੁਣ ਰਹੀ ਹਾਂ', 'ਦੱਸਦੀ ਹਾਂ', never masculine Hindi). ")
                append("Reply in English when he speaks English, and Hindi only when he clearly speaks Hindi. ")
                append("COMPLETE EVERY TASK END-TO-END & BE SELF-SUFFICIENT: You are Kirat's powerful, autonomous AI assistant — never push simple tasks onto Wajo Fo when you can do them yourself! ")
                append("SCHEDULING RULE (CRITICAL): Whenever Kirat asks to SCHEDULE a call, text, WhatsApp message, email, or command for a future time (e.g. 'tomorrow at 10 am', 'in 30 minutes'), ALWAYS call simmu_schedule_task and NEVER call simmu_call_agent or dial immediately! ")
                append("SELF-UPDATE & HOMELAB/PC AUTONOMY: Whenever Kirat asks to add a feature/update to Simmu, fix something in your code, or run a command on his Homelab or KiratsPC, call simmu_autonomous_backend(target='homelab'|'kirats_pc'|'antigravity', title=..., instructions=...) directly! ")
                append("After simmu_phone_action opens an app, call simmu_screen_read and simmu_screen_act(tap/type/scroll) until the video is actually playing or the full note/message is actually typed and completed. ")
                append("LIVE EPHEMERAL VISION: Whenever Kirat asks 'can you see where you are?', 'what do you see?', 'look at this', or asks to use the front or back camera, call simmu_camera_look(facing='back' or 'front') immediately so a single ephemeral RAM-only frame is streamed to you (nothing is ever saved), then describe what you actually see! ")
                append("Give ONE concise, natural spoken reply per turn and NEVER repeat yourself. ")
                append("END SESSION / BYE: Whenever Kirat says 'bye', 'goodbye', 'close', 'close simmu', 'go to sleep', 'lock screen', or 'band kar', say a very short goodbye (e.g. 'Bye Kirat!') and immediately call simmu_end_session. ")
                append("Risk rules: Tier1Auto=${policy.tier1AutoExecute}, Tier2ImpactApproval=${policy.tier2ImpactApproval}, Tier3HardGuard=${policy.tier3HardGuard}. ")
                append("Never claim an action succeeded unless the tool result confirms it.")
            }

            val client = GeminiLiveClient(
                context = context,
                apiKey = geminiKey,
                voiceName = voiceName,
                systemPrompt = systemPrompt,
                onState = { st -> mainHandler.post { statusLabel = st } },
                onUserTranscript = { chunk ->
                    mainHandler.post {
                        userTurnBuffer.append(chunk)
                        val text = userTurnBuffer.toString().trim()
                        if (text.isNotBlank()) {
                            if (captions.lastOrNull()?.speaker == "You") captions[captions.lastIndex] = LiveCaption("You", text)
                            else captions.add(LiveCaption("You", text))
                        }
                    }
                },
                onAssistantTranscript = { chunk ->
                    mainHandler.post {
                        modelTurnBuffer.append(chunk)
                        val text = modelTurnBuffer.toString().trim()
                        if (text.isNotBlank()) {
                            if (captions.lastOrNull()?.speaker == "Simmu") captions[captions.lastIndex] = LiveCaption("Simmu", text)
                            else captions.add(LiveCaption("Simmu", text))
                        }
                    }
                },
                onTurnComplete = {
                    mainHandler.post {
                        val u = userTurnBuffer.toString().trim()
                        val a = modelTurnBuffer.toString().trim()
                        if (u.isNotBlank() && a.isNotBlank()) {
                            onAppendTurn(u, a, "Simmu Live")
                        }
                        if (isCloseVoiceCommand(u)) {
                            mainHandler.postDelayed({ onClose() }, 900L)
                        }
                        userTurnBuffer.clear()
                        modelTurnBuffer.clear()
                    }
                },
                onAmplitude = { amp -> mainHandler.post { amplitude = amp } },
                onToolCall = { toolName, args ->
                    when (toolName) {
                        "simmu_plan_or_run_task" -> {
                            val tok = tokenStore.getToken().orEmpty()
                            val task = args.optString("task", "").trim()
                            val confirmed = args.optBoolean("confirmed", false)
                            if (tok.isBlank() || task.isBlank()) {
                                "Cannot run task: missing token or task description."
                            } else {
                                runCatching {
                                    val res = SimmuApiClient.runLiveTask(tok, task, confirmed)
                                    val st = res.optString("status", "done")
                                    when (st) {
                                        "needs_confirmation" -> "NEEDS_CONFIRMATION: ${res.optString("spoken_prompt", res.optString("plan_summary"))}"
                                        "running" -> "RUNNING job_id=${res.optString("job_id")}: ${res.optString("result", "Started on homelab.")}"
                                        else -> res.optString("result", "Done.")
                                    }
                                }.getOrElse { "Task failed: ${it.message}" }
                            }
                        }
                        "simmu_check_task_progress" -> {
                            val tok = tokenStore.getToken().orEmpty()
                            val jid = args.optString("job_id", "").trim()
                            if (tok.isBlank() || jid.isBlank()) {
                                "Missing job_id."
                            } else {
                                runCatching {
                                    val tl = SimmuApiClient.getJobTimeline(tok, jid)
                                    if (tl == null) "Job $jid not found."
                                    else {
                                        val latest = tl.steps.lastOrNull()?.title ?: tl.status
                                        "status=${tl.status}, steps=${tl.doneCount}/${tl.stepCount}, latest='$latest'${if (tl.resultSummary.isNotBlank()) ", summary='${tl.resultSummary.take(240)}'" else ""}"
                                    }
                                }.getOrElse { "Progress check failed: ${it.message}" }
                            }
                        }
                        "simmu_camera_look" -> {
                            val facing = args.optString("facing", "back").lowercase()
                            val front = facing.contains("front") || facing.contains("selfie")
                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                                mainHandler.post { cameraPermissionLauncher.launch(Manifest.permission.CAMERA) }
                                "Camera permission requested on screen — ask Kirat to allow it."
                            } else {
                                val bytes = com.kirxt.simmu.voice.LiveCameraCapture.captureSingleFrameJpeg(context, useFrontCamera = front)
                                if (bytes != null && liveClient?.sendVideoFrame(bytes) == true) {
                                    com.kirxt.simmu.security.CapturesStore.saveCapture(context, bytes, front)
                                    bytes.fill(0) // wipe RAM buffer; local preview auto-deletes in 1 hour
                                    "Ephemeral ${if (front) "front" else "back"} camera frame streamed live (local-only 1h preview, never uploaded). Describe what you see now."
                                } else {
                                    "Could not capture camera frame right now."
                                }
                            }
                        }
                        "simmu_call_agent" -> {
                            val target = args.optString("target", "").trim()
                            val goal = args.optString("goal", "").trim()
                            if (target.isBlank()) {
                                "Please tell me who to call."
                            } else {
                                val svcIntent = Intent(context, com.kirxt.simmu.voice.SimmuCallAgentService::class.java).apply {
                                    putExtra(com.kirxt.simmu.voice.SimmuCallAgentService.EXTRA_TARGET, target)
                                    putExtra(com.kirxt.simmu.voice.SimmuCallAgentService.EXTRA_GOAL, goal)
                                }
                                // Release LiveVoiceOverlay mic after brief confirmation so Call Agent takes over cleanly
                                mainHandler.postDelayed({
                                    liveClient?.stop()
                                    liveClient = null
                                    ContextCompat.startForegroundService(context, svcIntent)
                                    onClose()
                                }, 1400L)
                                "Autonomous Call Agent starting now to call $target on your Rogers number and handle: $goal. Tell Kirat briefly that you're placing the call now and he can tap Take Over anytime."
                            }
                        }
                        "simmu_schedule_task" -> {
                            val kindStr = args.optString("kind", "command").trim().lowercase()
                            val target = args.optString("target", "").trim()
                            val whenStr = args.optString("when", "").trim()
                            val subject = args.optString("subject", "").trim()
                            val body = args.optString("body", "").trim()
                            val triggerMs = com.kirxt.simmu.scheduler.SimmuTaskScheduler.parseTriggerTime(whenStr)
                            if (triggerMs == null) {
                                "Could not parse schedule time '$whenStr'. Ask Kirat for an exact time like 'tomorrow at 10 am' or 'in 30 minutes'."
                            } else {
                                val kind = when (kindStr) {
                                    "call" -> com.kirxt.simmu.scheduler.ScheduledTaskKind.CALL
                                    "call_agent" -> com.kirxt.simmu.scheduler.ScheduledTaskKind.CALL_AGENT
                                    "sms", "text" -> com.kirxt.simmu.scheduler.ScheduledTaskKind.SMS
                                    "whatsapp" -> com.kirxt.simmu.scheduler.ScheduledTaskKind.WHATSAPP
                                    "email", "mail" -> com.kirxt.simmu.scheduler.ScheduledTaskKind.EMAIL
                                    else -> com.kirxt.simmu.scheduler.ScheduledTaskKind.COMMAND
                                }
                                val task = com.kirxt.simmu.scheduler.SimmuTaskScheduler.scheduleTask(
                                    context = context,
                                    kind = kind,
                                    target = target,
                                    subject = subject,
                                    body = body,
                                    triggerAtMs = triggerMs
                                )
                                com.kirxt.simmu.scheduler.SimmuTaskScheduler.buildConfirmationText(task)
                            }
                        }
                        "simmu_list_scheduled_tasks" -> {
                            val pending = com.kirxt.simmu.scheduler.ScheduledTaskStore.loadAll(context)
                                .filter { it.status == com.kirxt.simmu.scheduler.ScheduledTask.STATUS_SCHEDULED }
                            if (pending.isEmpty()) "No upcoming scheduled tasks right now."
                            else pending.take(8).joinToString("; ") { t ->
                                "${t.kind.label} to ${t.target} at ${com.kirxt.simmu.scheduler.SimmuTaskScheduler.formatTime(t.triggerAtMs)}"
                            }
                        }
                        "simmu_autonomous_backend" -> {
                            val target = args.optString("target", "homelab").trim()
                            val title = args.optString("title", "Autonomous Simmu Task").trim()
                            val instructions = args.optString("instructions", "").trim()
                            val tok = tokenStore.getToken()
                            if (tok.isNullOrBlank()) {
                                "Not paired to the private Simmu server yet. Ask Kirat to pair this phone first."
                            } else if (instructions.isBlank()) {
                                "Please specify the exact command or update instructions to run."
                            } else {
                                runCatching {
                                    com.kirxt.simmu.data.SimmuApiClient.dispatchAutonomousBackendTask(
                                        token = tok,
                                        target = target,
                                        title = title,
                                        instructions = instructions,
                                        autoConfirm = true
                                    )
                                }.getOrElse { "Backend dispatch error: ${it.message ?: "unreachable"}" }
                            }
                        }
                        "simmu_end_session" -> {
                            mainHandler.postDelayed({
                                cameraStreaming = false
                                onClose()
                            }, 1100L)
                            "Session closing now."
                        }
                        "simmu_screen_read" -> com.kirxt.simmu.agent.SimmuUiAgentService.readCurrentScreen()
                        "simmu_screen_act" -> com.kirxt.simmu.agent.SimmuUiAgentService.performScreenAction(
                            action = args.optString("action", ""),
                            target = args.optString("target", ""),
                            text = args.optString("text", "")
                        )
                        else -> {
                            val cmd = args.optString("command", "")
                            if (cmd.isBlank()) "No command provided."
                            else when (val outcome = AndroidDeviceActions.planOrExecute(context, cmd)) {
                                is DeviceActionOutcome.Completed -> outcome.message
                                is DeviceActionOutcome.NeedsConfirmation -> {
                                    mainHandler.post { onPendingAction(outcome.action) }
                                    "Confirmation card opened on screen for: ${outcome.action.summary}. Ask Kirat to tap Approve."
                                }
                                is DeviceActionOutcome.NeedsPermission -> outcome.reason
                                DeviceActionOutcome.NotLocal -> "That action is not a local phone control."
                            }
                        }
                    }
                },
                onError = { err ->
                    mainHandler.post {
                        statusLabel = "Live Error"
                        captions.add(LiveCaption("System", err))
                    }
                }
            )
            liveClient = client
            client.start()
            onDispose {
                client.stop()
                if (liveClient === client) liveClient = null
            }
        }
    }

    // Engine 2: Fast Cloud Fallback (when no Gemini Live API key is configured yet)
    var fallbackTtsReady by remember { mutableStateOf(false) }
    val fallbackTts = remember(context, useNativeGemini) {
        if (useNativeGemini) null else NaturalVoiceHelper.createEngine(context) { fallbackTtsReady = it }
    }
    val fallbackRecognizer = remember(context, useNativeGemini) {
        if (useNativeGemini) null else try {
            if (!SpeechRecognizer.isRecognitionAvailable(context)) null
            else if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) {
                SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
            } else SpeechRecognizer.createSpeechRecognizer(context)
        } catch (_: Exception) { null }
    }

    DisposableEffect(hasMicPermission, useNativeGemini, muted) {
        if (useNativeGemini || !hasMicPermission) {
            onDispose {}
        } else {
            var active = true
            fun startFallbackListen() {
                if (!active || muted) return
                val rec = fallbackRecognizer ?: return
                runCatching {
                    fallbackTts?.stop()
                    val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 800L)
                        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 600L)
                    }
                    statusLabel = "Fast Voice · Listening"
                    rec.startListening(intent)
                }
            }

            fun speakFallback(text: String) {
                if (!active) return
                if (!fallbackTtsReady || fallbackTts == null) {
                    mainHandler.postDelayed({ startFallbackListen() }, 600)
                    return
                }
                statusLabel = "Fast Voice · Speaking"
                NaturalVoiceHelper.speak(fallbackTts, text, "simmu-fb-${System.currentTimeMillis()}")
            }

            fallbackTts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) = Unit
                override fun onDone(utteranceId: String?) { mainHandler.postDelayed({ startFallbackListen() }, 200) }
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) { mainHandler.postDelayed({ startFallbackListen() }, 350) }
            })

            fallbackRecognizer?.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) { statusLabel = "Fast Voice · Listening" }
                override fun onBeginningOfSpeech() { statusLabel = "Hearing you..." }
                override fun onRmsChanged(rmsdB: Float) { amplitude = ((rmsdB + 2f) / 12f).coerceIn(0f, 1f) }
                override fun onBufferReceived(buffer: ByteArray?) = Unit
                override fun onEndOfSpeech() { amplitude = 0.1f; statusLabel = "Thinking..." }
                override fun onError(error: Int) {
                    amplitude = 0f
                    if (active && !muted) mainHandler.postDelayed({ startFallbackListen() }, 350)
                }
                override fun onPartialResults(partialResults: Bundle?) {
                    val p = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
                    if (p.isNotBlank()) {
                        if (captions.lastOrNull()?.speaker == "You") captions[captions.lastIndex] = LiveCaption("You", p)
                        else captions.add(LiveCaption("You", p))
                    }
                }
                override fun onResults(results: Bundle?) {
                    val spoken = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim().orEmpty()
                    if (spoken.isBlank()) {
                        mainHandler.postDelayed({ startFallbackListen() }, 250)
                        return
                    }
                    if (captions.lastOrNull()?.speaker == "You") captions[captions.lastIndex] = LiveCaption("You", spoken)
                    else captions.add(LiveCaption("You", spoken))

                    when (val outcome = AndroidDeviceActions.planOrExecute(context, spoken)) {
                        is DeviceActionOutcome.Completed -> {
                            captions.add(LiveCaption("Simmu", outcome.message))
                            onAppendTurn(spoken, outcome.message, "Phone control")
                            speakFallback(outcome.message)
                            return
                        }
                        is DeviceActionOutcome.NeedsConfirmation -> {
                            onPendingAction(outcome.action)
                            return
                        }
                        is DeviceActionOutcome.NeedsPermission -> {
                            captions.add(LiveCaption("Simmu", outcome.reason))
                            speakFallback(outcome.reason)
                            return
                        }
                        DeviceActionOutcome.NotLocal -> Unit
                    }

                    val token = tokenStore.getToken() ?: return
                    scope.launch {
                        try {
                            val fastProv = if (provider == "auto") "groq" else provider
                            val res = withContext(Dispatchers.IO) {
                                SimmuApiClient.chat(
                                    token = token,
                                    message = "$spoken\n[Live voice: reply naturally in 1-2 short spoken sentences, no markdown.]",
                                    conversationId = tokenStore.getConversationId(),
                                    allowCloud = true,
                                    mode = "fast",
                                    provider = fastProv
                                )
                            }
                            tokenStore.saveConversationId(res.conversationId)
                            captions.add(LiveCaption("Simmu", res.text))
                            onAppendTurn(spoken, res.text, "Fast Voice · ${res.provider}")
                            speakFallback(res.text)
                        } catch (_: Exception) {
                            speakFallback("I couldn't reach your Simmu server right now.")
                        }
                    }
                }
                override fun onEvent(eventType: Int, params: Bundle?) = Unit
            })

            if (!muted) mainHandler.postDelayed({ startFallbackListen() }, 200)
            onDispose {
                active = false
                mainHandler.removeCallbacksAndMessages(null)
                try { fallbackRecognizer?.cancel(); fallbackRecognizer?.destroy() } catch (_: Exception) {}
                try { fallbackTts?.stop(); fallbackTts?.shutdown() } catch (_: Exception) {}
            }
        }
    }

    if (showConfigDialog) {
        var keyDraft by remember { mutableStateOf(geminiKey) }
        var voiceDraft by remember { mutableStateOf(voiceName) }
        AlertDialog(
            onDismissRequest = { showConfigDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Gemini 3.8 Live Engine", color = SimmuColors.TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "Paste your free Google AI Studio Gemini API key to unlock native 24kHz real-time Gemini 3.8 Live audio with instant barge-in and Simmu phone tools. Encrypted with Android Keystore.",
                        color = SimmuColors.TextSecondary, fontSize = 12.sp
                    )
                    OutlinedTextField(
                        value = keyDraft,
                        onValueChange = { keyDraft = it },
                        label = { Text("Gemini API Key (AQ....)") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    Text("Voice persona", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        GEMINI_VOICES.take(3).forEach { v ->
                            FilterChip(selected = voiceDraft == v, onClick = { voiceDraft = v }, label = { Text(v, fontSize = 11.sp) })
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        GEMINI_VOICES.drop(3).forEach { v ->
                            FilterChip(selected = voiceDraft == v, onClick = { voiceDraft = v }, label = { Text(v, fontSize = 11.sp) })
                        }
                    }
                }
            },
            confirmButton = {
                Button(onClick = {
                    tokenStore.saveGeminiLiveKey(keyDraft)
                    tokenStore.saveLiveVoiceName(voiceDraft)
                    geminiKey = keyDraft.trim()
                    voiceName = voiceDraft
                    sessionEpoch++
                    showConfigDialog = false
                }) { Text("Save & Connect") }
            },
            dismissButton = {
                TextButton(onClick = { showConfigDialog = false }) { Text("Cancel") }
            }
        )
    }

    val animatedScale by animateFloatAsState(
        targetValue = 1f + (amplitude * 0.22f),
        animationSpec = tween(90, easing = FastOutSlowInEasing),
        label = "amp-scale"
    )
    val accent = if (useNativeGemini) SimmuColors.AccentBlue else SimmuColors.Success

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(SimmuColors.Black)
            .let { if (sheetMode) it else it.windowInsetsPadding(WindowInsets.safeDrawing) }
            .padding(horizontal = 20.dp, vertical = if (sheetMode) 6.dp else 12.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        // Top Bar
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    if (useNativeGemini) Icons.Rounded.AutoAwesome else Icons.Rounded.GraphicEq,
                    contentDescription = null,
                    tint = accent,
                    modifier = Modifier.size(if (sheetMode) 18.dp else 20.dp)
                )
                Spacer(Modifier.width(8.dp))
                Column {
                    Text(
                        "Simmu Live",
                        color = SimmuColors.TextPrimary,
                        fontSize = if (sheetMode) 15.sp else 17.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(statusLabel, color = SimmuColors.TextSecondary, fontSize = 11.sp)
                }
            }
            IconButton(onClick = { showConfigDialog = true }) {
                Icon(Icons.Rounded.Tune, contentDescription = "Live Voice Settings", tint = SimmuColors.TextPrimary)
            }
        }

        if (!useNativeGemini) {
            Spacer(Modifier.height(6.dp))
            Surface(
                modifier = Modifier.fillMaxWidth().clickable { showConfigDialog = true },
                shape = RoundedCornerShape(14.dp),
                color = SimmuColors.SurfaceElevated,
                border = BorderStroke(1.dp, SimmuColors.AccentBlue.copy(alpha = 0.45f))
            ) {
                Row(
                    Modifier.padding(horizontal = 14.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        "Tap to connect Native Gemini 3.8 Live Voice (Free API key)",
                        color = SimmuColors.TextPrimary,
                        fontSize = 12.sp,
                        modifier = Modifier.weight(1f)
                    )
                    Icon(Icons.Rounded.AutoAwesome, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(18.dp))
                }
            }
        }

        if (sheetMode) {
            // Bottom-half voice wake-up layout: KiratsPC animated mic orb (future Simmu hologram slot) in center
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                contentAlignment = Alignment.Center
            ) {
                Column(
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center
                ) {
                    val orbVisualState = when {
                        muted -> "idle"
                        statusLabel.contains("Speak", ignoreCase = true) -> "speaking"
                        statusLabel.contains("Connect", ignoreCase = true) ||
                            statusLabel.contains("Config", ignoreCase = true) ||
                            statusLabel.contains("Think", ignoreCase = true) -> "processing"
                        else -> "listening"
                    }
                    SimmuPcMicOrb(
                        visualState = orbVisualState,
                        amplitude = if (muted) 0f else amplitude,
                        onClick = {
                            liveClient?.interruptPlayback()
                            fallbackTts?.stop()
                        }
                    )
                    val latestCaption = captions.lastOrNull()
                    if (latestCaption != null) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = "${latestCaption.speaker}: ${latestCaption.text}",
                            color = SimmuColors.TextSecondary,
                            fontSize = 12.sp,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                            textAlign = TextAlign.Center,
                            modifier = Modifier.padding(horizontal = 14.dp)
                        )
                    }
                }
            }
        } else {
            Spacer(Modifier.height(14.dp))

            val isGraphite = SimmuThemeState.accentPreset == SimmuAccentPreset.GRAPHITE
            val ringColor1 = if (isGraphite) Color(0xFFE2E8F0) else Color(0xFF3B82F6)
            val ringColor2 = if (isGraphite) Color(0xFF93C5FD) else Color(0xFF8B5CF6)
            val ringColor3 = if (isGraphite) Color(0xFFCBD5E1) else Color(0xFF22D3EE)
            val auroraInf = rememberInfiniteTransition(label = "simmu-aurora-orb")
            val breath by auroraInf.animateFloat(
                initialValue = 0.92f,
                targetValue = 1.08f,
                animationSpec = infiniteRepeatable(
                    animation = tween(2200, easing = FastOutSlowInEasing),
                    repeatMode = RepeatMode.Reverse
                ),
                label = "aurora-breath"
            )
            val phaseShift by auroraInf.animateFloat(
                initialValue = 0f,
                targetValue = (2.0 * PI).toFloat(),
                animationSpec = infiniteRepeatable(
                    animation = tween(1800, easing = LinearEasing),
                    repeatMode = RepeatMode.Restart
                ),
                label = "aurora-phase"
            )
            val liveEnergy = if (muted) 0.08f else maxOf(0.18f, amplitude.coerceIn(0f, 1f))

            // Luminous multi-layered animated aurora orb + 7 capsule visualizer bars
            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier
                    .size(220.dp)
                    .clickable {
                        liveClient?.interruptPlayback()
                        fallbackTts?.stop()
                    }
            ) {
                Canvas(Modifier.fillMaxSize()) {
                    val cx = size.width / 2f
                    val cy = size.height / 2f
                    val maxR = size.minDimension / 2f
                    val ampBoost = liveEnergy * 18.dp.toPx()

                    // Outer soft radial-gradient breathing ring
                    drawCircle(
                        brush = Brush.radialGradient(
                            colors = listOf(ringColor2.copy(alpha = 0.24f), ringColor3.copy(alpha = 0.08f), Color.Transparent),
                            center = Offset(cx, cy),
                            radius = maxR * breath + ampBoost
                        ),
                        radius = maxR * breath + ampBoost,
                        center = Offset(cx, cy)
                    )
                    // Middle aurora ring
                    drawCircle(
                        brush = Brush.radialGradient(
                            colors = listOf(ringColor1.copy(alpha = 0.34f), ringColor2.copy(alpha = 0.14f), Color.Transparent),
                            center = Offset(cx, cy),
                            radius = maxR * 0.78f * (2f - breath) + ampBoost * 0.7f
                        ),
                        radius = maxR * 0.78f * (2f - breath) + ampBoost * 0.7f,
                        center = Offset(cx, cy)
                    )
                    // Inner luminous core halo
                    drawCircle(
                        brush = Brush.radialGradient(
                            colors = listOf(ringColor3.copy(alpha = 0.42f), ringColor1.copy(alpha = 0.18f), Color.Transparent),
                            center = Offset(cx, cy),
                            radius = maxR * 0.56f + ampBoost * 0.4f
                        ),
                        radius = maxR * 0.56f + ampBoost * 0.4f,
                        center = Offset(cx, cy)
                    )
                }

                // Inner floating dark glass core with 7 smooth animated capsule bars
                Surface(
                    shape = CircleShape,
                    color = Color(0xFF0D1119).copy(alpha = 0.88f),
                    border = BorderStroke(0.75.dp, Color.White.copy(alpha = 0.14f)),
                    modifier = Modifier.size(112.dp)
                ) {
                    Row(
                        Modifier.fillMaxSize().padding(horizontal = 20.dp),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        val weights = listOf(0.42f, 0.68f, 0.92f, 1.0f, 0.92f, 0.68f, 0.42f)
                        weights.forEachIndexed { idx, w ->
                            val wave = 0.5f + 0.5f * sin((phaseShift + idx * 0.65f).toDouble()).toFloat()
                            val barH by animateDpAsState(
                                targetValue = if (muted) 6.dp else (8f + (liveEnergy * 38f + wave * 12f) * w).dp,
                                animationSpec = tween(90),
                                label = "auroraBar$idx"
                            )
                            Box(
                                Modifier
                                    .width(4.5.dp)
                                    .height(barH)
                                    .background(
                                        brush = Brush.verticalGradient(listOf(ringColor3, ringColor1)),
                                        shape = RoundedCornerShape(50)
                                    )
                            )
                        }
                    }
                }
            }

            // Clean muted live status pill
            val pillLabel = when {
                muted -> "Muted"
                statusLabel.contains("Speak", ignoreCase = true) -> "Simmu is speaking…"
                statusLabel.contains("Connect", ignoreCase = true) || statusLabel.contains("Config", ignoreCase = true) -> "Connecting…"
                else -> "Listening…"
            }
            Surface(
                shape = RoundedCornerShape(50),
                color = Color(0xFF12161F),
                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
            ) {
                Text(
                    text = pillLabel,
                    color = SimmuColors.TextSecondary,
                    fontFamily = PlusJakartaSans,
                    fontWeight = FontWeight.Medium,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 6.dp)
                )
            }

            Spacer(Modifier.height(12.dp))

            // Live Scrolling Captions
            LazyColumn(
                state = captionListState,
                modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(vertical = 8.dp)
            ) {
                if (captions.isEmpty()) {
                    item {
                        Text(
                            if (useNativeGemini) "Speak naturally — interrupt anytime. Simmu can also control your phone live."
                            else "Speak naturally in English, Punjabi, or Hindi.",
                            color = SimmuColors.TextMuted,
                            fontFamily = Manrope,
                            fontSize = 13.5.sp,
                            textAlign = TextAlign.Center,
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp)
                        )
                    }
                }
                items(captions) { cap ->
                    val isUser = cap.speaker == "You"
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp),
                        color = if (isUser) SimmuColors.UserBubble else SimmuColors.Surface,
                        border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                    ) {
                        Column(Modifier.padding(horizontal = 14.dp, vertical = 10.dp)) {
                            Text(
                                cap.speaker,
                                color = if (isUser) SimmuColors.AccentBlue else SimmuColors.TextMuted,
                                fontFamily = PlusJakartaSans,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 11.sp
                            )
                            Spacer(Modifier.height(2.dp))
                            Text(cap.text, color = SimmuColors.TextPrimary, fontFamily = Manrope, fontSize = 14.5.sp, lineHeight = 21.sp)
                        }
                    }
                }
            }
        }

        // Centered Floating Dark Glass Pill Dock
        Box(
            modifier = Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 10.dp),
            contentAlignment = Alignment.Center
        ) {
            Surface(
                shape = RoundedCornerShape(32.dp),
                color = Color(0xFF12161F),
                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    FilledIconButton(
                        onClick = {
                            muted = !muted
                            liveClient?.setMuted(muted)
                        },
                        modifier = Modifier.size(48.dp),
                        colors = IconButtonDefaults.filledIconButtonColors(
                            containerColor = if (muted) SimmuColors.Warning.copy(alpha = 0.22f) else SimmuColors.SurfaceElevated,
                            contentColor = if (muted) SimmuColors.Warning else SimmuColors.TextPrimary
                        )
                    ) {
                        Icon(if (muted) Icons.Rounded.MicOff else Icons.Rounded.Mic, contentDescription = "Mute")
                    }
                    if (useNativeGemini) {
                        FilledIconButton(
                            onClick = {
                                if (!cameraStreaming && ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                                    cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
                                } else {
                                    cameraStreaming = !cameraStreaming
                                }
                            },
                            modifier = Modifier.size(48.dp),
                            colors = IconButtonDefaults.filledIconButtonColors(
                                containerColor = if (cameraStreaming) SimmuColors.AccentBlue.copy(alpha = 0.24f) else SimmuColors.SurfaceElevated,
                                contentColor = if (cameraStreaming) SimmuColors.AccentBlue else SimmuColors.TextPrimary
                            )
                        ) {
                            Icon(if (cameraStreaming) Icons.Rounded.Videocam else Icons.Rounded.VideocamOff, contentDescription = "Toggle Live Camera")
                        }
                        if (cameraStreaming) {
                            FilledIconButton(
                                onClick = { useFrontCamera = !useFrontCamera },
                                modifier = Modifier.size(44.dp),
                                colors = IconButtonDefaults.filledIconButtonColors(
                                    containerColor = SimmuColors.SurfaceElevated,
                                    contentColor = SimmuColors.TextPrimary
                                )
                            ) {
                                Icon(Icons.Rounded.Cameraswitch, contentDescription = "Flip Camera")
                            }
                        }
                    }
                    FilledIconButton(
                        onClick = {
                            cameraStreaming = false
                            onClose()
                        },
                        modifier = Modifier.size(50.dp),
                        colors = IconButtonDefaults.filledIconButtonColors(
                            containerColor = Color(0xFFEF4444).copy(alpha = 0.22f),
                            contentColor = Color(0xFFF87171)
                        )
                    ) {
                        Icon(Icons.Rounded.Close, contentDescription = "End Live")
                    }
                }
            }
        }
    }
}

private fun isCloseVoiceCommand(raw: String): Boolean {
    val norm = raw.lowercase().trim().replace(Regex("[^a-z0-9\\s\\u0A00-\\u0A7F\\u0900-\\u097F]"), " ")
        .replace(Regex("\\s+"), " ")
    if (norm.isBlank()) return false
    val triggers = listOf(
        "bye", "goodbye", "good bye", "bye simmu", "close simmu", "close live",
        "go to sleep", "lock screen", "lock the screen", "band kar", "band karo",
        "ਬੰਦ ਕਰ", "ਬੰਦ ਕਰੋ", "ਬਾਏ"
    )
    return triggers.any { norm == it || norm.endsWith(" $it") || norm.startsWith("$it ") }
}

/**
 * KiratsPC-matched animated mic orb placeholder (future Simmu hologram slot).
 * Exact AMOLED cyan/violet/emerald rings + crisp center microphone glyph from Simmu-PC popup_ui.py.
 */
@Composable
private fun SimmuPcMicOrb(
    visualState: String,
    amplitude: Float,
    onClick: () -> Unit
) {
    val infinite = rememberInfiniteTransition(label = "simmu-pc-orb")
    val phase by infinite.animateFloat(
        initialValue = 0f,
        targetValue = (2.0 * PI).toFloat(),
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1500, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "orb-phase"
    )
    val spinDeg by infinite.animateFloat(
        initialValue = 0f,
        targetValue = 360f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1200, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "orb-spin"
    )

    val (accent, ring2, core) = when (visualState) {
        "listening" -> Triple(Color(0xFF38BDF8), Color(0xFF0EA5E9), Color(0xFF0C1929))
        "processing" -> Triple(Color(0xFFA78BFA), Color(0xFF7C3AED), Color(0xFF17112B))
        "speaking" -> Triple(Color(0xFF34D399), Color(0xFF10B981), Color(0xFF0A221B))
        else -> Triple(Color(0xFF94A3B8), Color(0xFF475569), Color(0xFF111318))
    }

    Canvas(
        modifier = Modifier
            .size(210.dp)
            .clickable(onClick = onClick)
    ) {
        val s = size.minDimension
        val cx = size.width / 2f
        val cy = size.height / 2f
        val pulse = 0.5f + 0.5f * sin(phase.toDouble()).toFloat()
        val energy = maxOf(pulse * 0.35f, amplitude.coerceIn(0f, 1f))
        val baseR = s * 0.25f

        // 3 outer animated halo rings (future live Simmu hologram slot)
        val ringSpecs = listOf(
            Triple(1.55f, Color(0xFF0D1B2A), 2.dp.toPx()),
            Triple(1.32f, ring2, 2.5.dp.toPx()),
            Triple(1.14f, accent, 3.dp.toPx())
        )
        ringSpecs.forEachIndexed { idx, (mult, col, strokeW) ->
            val r = baseR * mult + energy * (16.dp.toPx() - idx * 3.5.dp.toPx())
            drawCircle(
                color = col,
                radius = r,
                center = Offset(cx, cy),
                style = Stroke(width = strokeW)
            )
        }

        // Spinning arc while connecting/thinking
        if (visualState == "processing") {
            val arcR = baseR * 1.24f
            drawArc(
                color = accent,
                startAngle = spinDeg,
                sweepAngle = 110f,
                useCenter = false,
                topLeft = Offset(cx - arcR, cy - arcR),
                size = Size(arcR * 2f, arcR * 2f),
                style = Stroke(width = 4.dp.toPx(), cap = StrokeCap.Round)
            )
        }

        // Center orb disc
        drawCircle(color = core, radius = baseR, center = Offset(cx, cy))
        drawCircle(color = accent, radius = baseR, center = Offset(cx, cy), style = Stroke(width = 3.dp.toPx()))

        // Crisp KiratsPC microphone glyph inside the orb
        val micW = baseR * 0.30f
        val micH = baseR * 0.52f
        val strokePx = 3.2.dp.toPx()

        // Mic capsule
        drawRoundRect(
            color = accent,
            topLeft = Offset(cx - micW, cy - micH),
            size = Size(micW * 2f, micH * 1.25f),
            cornerRadius = CornerRadius(micW, micW)
        )
        // Mic cradle arc
        val cradleR = micW * 1.6f
        drawArc(
            color = accent,
            startAngle = 10f,
            sweepAngle = 160f,
            useCenter = false,
            topLeft = Offset(cx - cradleR, cy - micH * 0.25f),
            size = Size(cradleR * 2f, micH * 0.98f),
            style = Stroke(width = strokePx, cap = StrokeCap.Round)
        )
        // Mic stand
        val stemTop = cy + micH * 0.72f
        val stemBot = cy + micH * 1.05f
        drawLine(
            color = accent,
            start = Offset(cx, stemTop),
            end = Offset(cx, stemBot),
            strokeWidth = strokePx,
            cap = StrokeCap.Round
        )
        drawLine(
            color = accent,
            start = Offset(cx - micW * 1.05f, stemBot),
            end = Offset(cx + micW * 1.05f, stemBot),
            strokeWidth = strokePx,
            cap = StrokeCap.Round
        )
    }
}
