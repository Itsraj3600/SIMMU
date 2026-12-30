package com.kirxt.simmu

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import java.io.ByteArrayOutputStream
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.IntOffset
import kotlin.math.abs
import kotlin.math.roundToInt
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.withStyle
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Notifications
import androidx.compose.material.icons.rounded.NotificationsNone
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Terminal
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imePadding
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
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.ArrowUpward
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.ChatBubbleOutline
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Devices
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material.icons.rounded.GraphicEq
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Menu
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import com.kirxt.simmu.update.SimmuRelease
import com.kirxt.simmu.update.UpdateManager
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationDrawerItem
import androidx.compose.material3.NavigationDrawerItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.SuggestionChipDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.kirxt.simmu.data.ChatHistoryStore
import com.kirxt.simmu.data.ChatLine
import com.kirxt.simmu.data.ChatSession
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.scheduler.ScheduledTask
import com.kirxt.simmu.scheduler.ScheduledTaskStore
import com.kirxt.simmu.security.CapturesStore
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.ui.AutonomousRunnerDialog
import com.kirxt.simmu.ui.CapturesScreen
import com.kirxt.simmu.ui.IntegrationsManagerScreen
import com.kirxt.simmu.ui.AgentStepProgressBar
import com.kirxt.simmu.ui.CollapsibleActionLog
import com.kirxt.simmu.ui.GuardedConfirmationCard
import com.kirxt.simmu.ui.DevicesScreen
import com.kirxt.simmu.ui.LiveVoiceOverlay
import com.kirxt.simmu.ui.NotificationRepliesSheet
import com.kirxt.simmu.ui.PermissionsApprovalsScreen
import com.kirxt.simmu.ui.ScheduledTasksScreen
import com.kirxt.simmu.ui.AiStudioSettingsSection
import com.kirxt.simmu.ui.SimmuAttachSheet
import com.kirxt.simmu.ui.SimmuChatActionsSheet
import com.kirxt.simmu.ui.SimmuColorScheme
import androidx.compose.material.icons.rounded.Voicemail
import com.kirxt.simmu.ui.SimmuMailScreen
import com.kirxt.simmu.ui.SimmuSwitch
import com.kirxt.simmu.ui.SimmuTypography
import com.kirxt.simmu.ui.SimmuAccentPreset
import com.kirxt.simmu.ui.SimmuModelRouterSheet
import com.kirxt.simmu.ui.SimmuThemeState
import com.kirxt.simmu.ui.SimmuColors
import com.kirxt.simmu.ui.VaultScreen
import com.kirxt.simmu.voice.NaturalVoiceHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import rikka.shizuku.Shizuku
import java.util.UUID

object SimmuAppVisibility {
    @Volatile
    var isForeground: Boolean = false

    @Volatile
    var activeConversationId: String? = null
}

private data class OpenConversationRequest(
    val conversationId: String,
    val alertId: String?,
    val nonce: Long = System.nanoTime()
)

class MainActivity : ComponentActivity() {
    private val launchLiveTrigger = mutableStateOf(0)
    private val openConversationRequest = mutableStateOf<OpenConversationRequest?>(null)
    private var offlineEngineRef: com.kirxt.simmu.offline.OfflineLlamaEngine? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (intent?.getBooleanExtra(EXTRA_START_LIVE_VOICE, false) == true) {
            launchLiveTrigger.value++
        }
        handleOpenConversationIntent(intent)
        SimmuThemeState.load(applicationContext)
        offlineEngineRef = com.kirxt.simmu.offline.OfflineLlamaEngine.getInstance(applicationContext)
        setContent {
            MaterialTheme(colorScheme = SimmuThemeState.colorScheme(), typography = SimmuTypography) {
                SimmuHome(
                    tokenStore = TokenStore(applicationContext),
                    liveWakeTrigger = launchLiveTrigger.value,
                    openConversationRequest = openConversationRequest.value,
                    onConsumeOpenConversation = { openConversationRequest.value = null }
                )
            }
        }
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        offlineEngineRef?.onTrimMemory(level)
    }

    override fun onResume() {
        super.onResume()
        SimmuAppVisibility.isForeground = true
        val prefs = getSharedPreferences(com.kirxt.simmu.voice.WakeWordService.PREFS, MODE_PRIVATE)
        val enabled = prefs.getBoolean(com.kirxt.simmu.voice.WakeWordService.KEY_WAKE_ENABLED, true)
        if (enabled && ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED
        ) {
            runCatching {
                ContextCompat.startForegroundService(
                    this,
                    Intent(this, com.kirxt.simmu.voice.WakeWordService::class.java)
                )
            }
        }
    }

    override fun onPause() {
        SimmuAppVisibility.isForeground = false
        super.onPause()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.getBooleanExtra(EXTRA_START_LIVE_VOICE, false)) {
            launchLiveTrigger.value++
        }
        handleOpenConversationIntent(intent)
    }

    private fun handleOpenConversationIntent(intent: Intent?) {
        val convId = intent?.getStringExtra(EXTRA_OPEN_CONVERSATION_ID)?.trim().orEmpty()
        if (convId.isNotBlank()) {
            val alertId = intent?.getStringExtra(EXTRA_OPEN_ALERT_ID)?.trim()?.takeIf { it.isNotBlank() }
            openConversationRequest.value = OpenConversationRequest(convId, alertId)
        }
    }

    companion object {
        const val EXTRA_START_LIVE_VOICE = "start_live_voice"
        const val EXTRA_OPEN_CONVERSATION_ID = "open_conversation_id"
        const val EXTRA_OPEN_ALERT_ID = "open_alert_id"
    }
}

private enum class SimmuScreen(val title: String) {
    Chat("Simmu"),
    Scheduled("Scheduled Tasks"),
    SimmuMail("simmu-mail"),
    Captures("Captures"),
    Devices("Devices"),
    Permissions("Permissions"),
    Vault("Vault"),
    Connectors("Connectors"),
    Settings("Settings")
}

@Composable
private fun SimmuHome(
    tokenStore: TokenStore,
    liveWakeTrigger: Int = 0,
    openConversationRequest: OpenConversationRequest? = null,
    onConsumeOpenConversation: () -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val keyboardController = LocalSoftwareKeyboardController.current
    val focusManager = LocalFocusManager.current

    fun dismissKeyboard() {
        keyboardController?.hide()
        focusManager.clearFocus(force = true)
    }

    LaunchedEffect(Unit) {
        withContext(Dispatchers.IO) { CapturesStore.purgeExpired(context) }
    }

    var speechReady by remember { mutableStateOf(false) }
    val speechEngine = remember(context) {
        NaturalVoiceHelper.createEngine(context) { ok -> speechReady = ok }
    }
    DisposableEffect(speechEngine) {
        onDispose {
            speechEngine.stop()
            speechEngine.shutdown()
        }
    }

    fun speakReply(text: String) {
        if (!speechReady) {
            Toast.makeText(context, "Voice engine is still loading.", Toast.LENGTH_SHORT).show()
            return
        }
        NaturalVoiceHelper.speak(speechEngine, text, "simmu-chat-${System.currentTimeMillis()}")
    }

    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val initialSessions = remember { ChatHistoryStore.loadSessions(context) }
    val sessions = remember { mutableStateListOf<ChatSession>().apply { addAll(initialSessions) } }
    var activeSessionId by remember { mutableStateOf(initialSessions.firstOrNull()?.id ?: UUID.randomUUID().toString()) }
    var activeServerConversationId by remember {
        mutableStateOf(initialSessions.firstOrNull()?.serverConversationId ?: tokenStore.getConversationId())
    }
    val messages = remember {
        mutableStateListOf<ChatLine>().apply {
            initialSessions.firstOrNull()?.let { addAll(it.messages) }
        }
    }
    var pendingPhoneAction by remember { mutableStateOf<PendingPhoneAction?>(null) }
    var pendingCommandAfterPermission by remember { mutableStateOf<String?>(null) }
    var restrictedSettingsPrompt by remember { mutableStateOf<String?>(null) }

    fun persistActiveSession(serverConvId: String? = activeServerConversationId) {
        if (messages.isEmpty()) return
        val existingTitle = sessions.firstOrNull { it.id == activeSessionId }?.title ?: "New chat"
        val updated = ChatHistoryStore.upsertSession(
            context,
            ChatSession(
                id = activeSessionId,
                serverConversationId = serverConvId,
                title = existingTitle,
                messages = messages.toList()
            )
        )
        sessions.clear()
        sessions.addAll(updated)
    }

    fun startNewChat() {
        persistActiveSession()
        activeSessionId = UUID.randomUUID().toString()
        activeServerConversationId = null
        messages.clear()
        pendingPhoneAction = null
    }

    fun openSession(session: ChatSession) {
        persistActiveSession()
        activeSessionId = session.id
        activeServerConversationId = session.serverConversationId
        session.serverConversationId?.let { tokenStore.saveConversationId(it) }
        messages.clear()
        messages.addAll(session.messages)
        pendingPhoneAction = null
    }

    fun appendMessage(line: ChatLine, serverConvId: String? = activeServerConversationId) {
        messages.add(line)
        persistActiveSession(serverConvId)
    }

    fun shareChat() {
        val transcript = messages.joinToString("\n\n") { "${it.speaker}: ${it.text}" }
        if (transcript.isBlank()) {
            Toast.makeText(context, "There is no conversation to share yet.", Toast.LENGTH_SHORT).show()
            return
        }
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, "Simmu conversation")
            putExtra(Intent.EXTRA_TEXT, transcript)
        }
        context.startActivity(Intent.createChooser(intent, "Share conversation"))
    }

    var pairingCodeEntry by remember { mutableStateOf("") }
    var hasToken by remember { mutableStateOf(tokenStore.getToken() != null) }
    var status by remember { mutableStateOf(if (hasToken) "Connected · Private Homelab" else "Connect your phone to Simmu") }
    var shizukuConnected by remember { mutableStateOf(false) }
    var shizukuStatus by remember { mutableStateOf("Checking Shizuku...") }
    var message by remember { mutableStateOf("") }
    var speakNextReply by remember { mutableStateOf(false) }
    var listening by remember { mutableStateOf(false) }
    var speechDraft by remember { mutableStateOf("") }
    var showAttachMenu by remember { mutableStateOf(false) }
    var showChatActions by remember { mutableStateOf(false) }
    var showProviderMenu by remember { mutableStateOf(false) }
    var showLiveVoice by remember { mutableStateOf(liveWakeTrigger > 0) }
    LaunchedEffect(liveWakeTrigger) {
        if (liveWakeTrigger > 0) showLiveVoice = true
    }
    var selectedMode by remember { mutableStateOf("fast") }
    var selectedProvider by remember { mutableStateOf("auto") }
    var busy by remember { mutableStateOf(false) }
    var liveActiveStatus by remember { mutableStateOf("Reading…") }
    var liveSteps by remember { mutableStateOf<List<com.kirxt.simmu.data.SimmuStep>>(emptyList()) }
    var pendingFoAction by remember { mutableStateOf<com.kirxt.simmu.data.PendingFoAction?>(null) }
    var foActionBusy by remember { mutableStateOf(false) }
    val foAlerts by com.kirxt.simmu.voice.FoNotificationBridgeService.alerts.collectAsState()
    var serverAlerts by remember { mutableStateOf<List<com.kirxt.simmu.data.SimmuServerAlert>>(emptyList()) }
    val scheduledTasks by ScheduledTaskStore.tasks.collectAsState()
    var showNotificationSheet by remember { mutableStateOf(false) }
    var showAutonomousRunner by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { ScheduledTaskStore.loadAll(context) }
    val totalPendingAlerts = foAlerts.size + serverAlerts.size
    val activeScheduledCount = scheduledTasks.count { it.status == ScheduledTask.STATUS_SCHEDULED }
    var showStartupChoiceDialog by remember { mutableStateOf(false) }
    var startupChoiceHandled by remember { mutableStateOf(false) }
    var showTavilyDialog by remember { mutableStateOf(false) }
    var tavilyKeyInput by remember { mutableStateOf("") }
    var tavilyBusy by remember { mutableStateOf(false) }
    var tavilyError by remember { mutableStateOf<String?>(null) }
    var screen by remember { mutableStateOf(SimmuScreen.Chat) }

    LaunchedEffect(activeServerConversationId) {
        SimmuAppVisibility.activeConversationId = activeServerConversationId
        val convId = activeServerConversationId?.trim().orEmpty()
        val tok = tokenStore.getToken().orEmpty()
        if (convId.isNotBlank() && tok.isNotBlank() && SimmuAppVisibility.isForeground) {
            withContext(Dispatchers.IO) {
                runCatching { SimmuApiClient.markNotificationsSeen(tok, conversationId = convId) }
            }
        }
    }

    LaunchedEffect(openConversationRequest) {
        val req = openConversationRequest ?: return@LaunchedEffect
        screen = SimmuScreen.Chat
        val targetConvId = req.conversationId
        val existing = sessions.firstOrNull { it.serverConversationId == targetConvId }
        if (existing != null) {
            openSession(existing)
        } else {
            persistActiveSession()
            activeSessionId = UUID.randomUUID().toString()
            activeServerConversationId = targetConvId
            tokenStore.saveConversationId(targetConvId)
            messages.clear()
            pendingPhoneAction = null
        }
        SimmuAppVisibility.activeConversationId = targetConvId
        val tok = tokenStore.getToken().orEmpty()
        if (tok.isNotBlank()) {
            val remoteMessages = withContext(Dispatchers.IO) {
                runCatching { SimmuApiClient.getConversationMessages(tok, targetConvId) }.getOrDefault(emptyList())
            }
            if (remoteMessages.isNotEmpty()) {
                messages.clear()
                messages.addAll(remoteMessages)
                persistActiveSession(targetConvId)
            }
            withContext(Dispatchers.IO) {
                runCatching {
                    SimmuApiClient.markNotificationsSeen(
                        tok,
                        ids = req.alertId?.let { listOf(it) },
                        conversationId = targetConvId
                    )
                }
            }
        }
        onConsumeOpenConversation()
    }
    var wakeWordEnabled by remember {
        mutableStateOf(
            context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
                .getBoolean("wake_word_enabled", false)
        )
    }
    val chatListState = rememberLazyListState()

    // On-demand Android permission launcher (auto-retries the command once granted!)
    val onDemandPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        val pendingCmd = pendingCommandAfterPermission
        pendingCommandAfterPermission = null
        val smsDenied = grants.containsKey(Manifest.permission.SEND_SMS) && grants[Manifest.permission.SEND_SMS] != true
        if (smsDenied) {
            restrictedSettingsPrompt = "Android blocked direct SMS for sideloaded apps. Tap Open App Info → ⋮ (top right) → Allow restricted settings, then grant SMS."
        }
        if (pendingCmd != null && grants.values.all { it }) {
            when (val retry = AndroidDeviceActions.planOrExecute(context, pendingCmd)) {
                is DeviceActionOutcome.Completed -> appendMessage(ChatLine("Simmu", retry.message, "Phone control"))
                is DeviceActionOutcome.NeedsConfirmation -> pendingPhoneAction = retry.action
                else -> Unit
            }
        }
    }

    val micForDictationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (!granted) Toast.makeText(context, "Microphone permission is needed for voice input.", Toast.LENGTH_SHORT).show()
    }

    DisposableEffect(Unit) {
        fun refreshShizukuStatus() {
            val running = Shizuku.pingBinder()
            val granted = running && Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
            shizukuConnected = granted
            shizukuStatus = when {
                !running -> "Not running — start Shizuku to enable advanced Android controls"
                granted -> "Connected · permission granted"
                else -> "Running · tap Connect to authorize Simmu"
            }
        }
        val binderReceived = Shizuku.OnBinderReceivedListener { refreshShizukuStatus() }
        val binderDead = Shizuku.OnBinderDeadListener { shizukuConnected = false; shizukuStatus = "Disconnected" }
        val permissionResult = Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
            if (requestCode == 4201) {
                shizukuConnected = grantResult == PackageManager.PERMISSION_GRANTED
                shizukuStatus = if (shizukuConnected) "Connected · permission granted" else "Permission denied"
            }
        }
        Shizuku.addBinderReceivedListenerSticky(binderReceived)
        Shizuku.addBinderDeadListener(binderDead)
        Shizuku.addRequestPermissionResultListener(permissionResult)
        refreshShizukuStatus()
        onDispose {
            Shizuku.removeBinderReceivedListener(binderReceived)
            Shizuku.removeBinderDeadListener(binderDead)
            Shizuku.removeRequestPermissionResultListener(permissionResult)
        }
    }

    val exportChat = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        if (uri != null) {
            try {
                context.contentResolver.openOutputStream(uri)?.bufferedWriter()?.use { writer ->
                    writer.write("SIMMU conversation export\n\n")
                    messages.forEach { line -> writer.write("${line.speaker}: ${line.text}\n\n") }
                }
                Toast.makeText(context, "Chat exported", Toast.LENGTH_SHORT).show()
            } catch (_: Exception) {
                Toast.makeText(context, "Could not export this chat.", Toast.LENGTH_SHORT).show()
            }
        }
    }

    val selectedAttachments = remember { mutableStateListOf<Uri>() }
    var attachmentNames by remember { mutableStateOf(emptyList<String>()) }
    val filePicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        selectedAttachments.clear()
        selectedAttachments.addAll(uris)
        attachmentNames = uris.map { uri ->
            context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0) else null
            } ?: uri.lastPathSegment ?: "Attachment"
        }
    }

    val speechRecognizer = remember(context) {
        try {
            if (!SpeechRecognizer.isRecognitionAvailable(context)) null
            else if (Build.VERSION.SDK_INT >= 31 && SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) {
                SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
            } else {
                SpeechRecognizer.createSpeechRecognizer(context)
            }
        } catch (_: Exception) {
            try { SpeechRecognizer.createSpeechRecognizer(context) } catch (_: Exception) { null }
        }
    }

    DisposableEffect(speechRecognizer) {
        speechRecognizer?.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) { listening = true }
            override fun onBeginningOfSpeech() { listening = true }
            override fun onRmsChanged(rmsdB: Float) = Unit
            override fun onBufferReceived(buffer: ByteArray?) = Unit
            override fun onEndOfSpeech() { listening = false }
            override fun onError(error: Int) {
                listening = false
                speechDraft = ""
                if (error != SpeechRecognizer.ERROR_NO_MATCH && error != SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
                    Toast.makeText(context, "Voice input stopped. Please try again.", Toast.LENGTH_SHORT).show()
                }
            }
            override fun onResults(results: Bundle?) {
                listening = false
                val spoken = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                if (!spoken.isNullOrBlank()) {
                    message = listOf(message.trim(), spoken).filter { it.isNotBlank() }.joinToString(" ")
                    speakNextReply = true
                }
                speechDraft = ""
            }
            override fun onPartialResults(partialResults: Bundle?) {
                speechDraft = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()
            }
            override fun onEvent(eventType: Int, params: Bundle?) = Unit
        })
        onDispose {
            speechRecognizer?.cancel()
            speechRecognizer?.destroy()
        }
    }

    LaunchedEffect(wakeWordEnabled) {
        if (wakeWordEnabled && ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            ContextCompat.startForegroundService(context, Intent(context, com.kirxt.simmu.voice.WakeWordService::class.java))
        }
    }
    LaunchedEffect(Unit) {
        if (!startupChoiceHandled && liveWakeTrigger == 0) {
            startupChoiceHandled = true
            val openBehavior = context.getSharedPreferences(com.kirxt.simmu.voice.WakeWordService.PREFS, Context.MODE_PRIVATE)
                .getString("app_open_behavior", "continue") ?: "continue"
            when (openBehavior) {
                "new" -> startNewChat()
                "ask" -> if (sessions.isNotEmpty() || messages.isNotEmpty()) {
                    showStartupChoiceDialog = true
                }
            }
        }
    }

    LaunchedEffect(hasToken) {
        val serviceIntent = Intent(context, com.kirxt.simmu.sdcp.SdcpHeartbeatService::class.java)
        val token = tokenStore.getToken()
        if (hasToken && !token.isNullOrBlank()) {
            ContextCompat.startForegroundService(context, serviceIntent)
            withContext(Dispatchers.IO) { SimmuApiClient.syncAssistantPersona(token) }
            runCatching {
                serverAlerts = withContext(Dispatchers.IO) { SimmuApiClient.getServerAlerts(token) }
            }
            val prefs = context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
            if (prefs.getBoolean("auto_check_updates", true)) {
                runCatching {
                    val release = UpdateManager.check(BuildConfig.VERSION_CODE)
                    if (release != null) {
                        Toast.makeText(
                            context,
                            "Simmu v${release.versionName} update available — open Settings to install",
                            Toast.LENGTH_LONG
                        ).show()
                    }
                }
            }
            if (!prefs.getBoolean("tavily_key_confirmed", false)) {
                val alreadyConfigured = withContext(Dispatchers.IO) {
                    runCatching { SimmuApiClient.getTavilyStatus(token) }.getOrNull()
                }
                if (alreadyConfigured == true) {
                    prefs.edit().putBoolean("tavily_key_confirmed", true).apply()
                } else if (alreadyConfigured == false) {
                    showTavilyDialog = true
                }
            }
        } else {
            context.stopService(serviceIntent)
        }
    }
    val imeBottomPx = WindowInsets.ime.getBottom(LocalDensity.current)
    LaunchedEffect(messages.size, busy, pendingPhoneAction, pendingFoAction) {
        if (messages.isNotEmpty()) chatListState.animateScrollToItem(messages.lastIndex)
    }
    LaunchedEffect(imeBottomPx) {
        if (imeBottomPx > 0 && messages.isNotEmpty()) {
            chatListState.scrollToItem(messages.lastIndex, Int.MAX_VALUE / 2)
        }
    }

    fun sendMessage(overrideText: String? = null) {
        val rawText = (overrideText ?: message).trim()
        val attachedUris = if (overrideText == null) selectedAttachments.toList() else emptyList()
        val attachedNames = if (overrideText == null) attachmentNames.toList() else emptyList()
        val text = if (rawText.isNotEmpty()) rawText else if (attachedUris.isNotEmpty()) "Analyze this attached screenshot." else ""
        val token = tokenStore.getToken()
        if (text.isEmpty() || busy) return
        if (overrideText == null) {
            message = ""
            selectedAttachments.clear()
            attachmentNames = emptyList()
        }
        val userDisplay = if (attachedNames.isNotEmpty()) "$text\n[Attached: ${attachedNames.joinToString(", ")}]" else text
        appendMessage(ChatLine("You", userDisplay))

        val outcome = try {
            AndroidDeviceActions.planOrExecute(context, text)
        } catch (error: Exception) {
            DeviceActionOutcome.Completed("I couldn't complete that phone action: ${error.message ?: "Android returned an error."}")
        }
        when (outcome) {
            is DeviceActionOutcome.Completed -> {
                appendMessage(ChatLine("Simmu", outcome.message, "Phone control"))
                if (speakNextReply) speakReply(outcome.message)
                speakNextReply = false
                status = "Completed on Galaxy S24"
                return
            }
            is DeviceActionOutcome.NeedsConfirmation -> {
                pendingPhoneAction = outcome.action
                status = "Awaiting your confirmation"
                return
            }
            is DeviceActionOutcome.NeedsPermission -> {
                pendingCommandAfterPermission = outcome.pendingCommand
                onDemandPermissionLauncher.launch(outcome.permissions.toTypedArray())
                status = "Permission requested"
                return
            }
            DeviceActionOutcome.NotLocal -> Unit
        }

        // Strict Offline Isolation: bypass SimmuApiClient.chat() and all cloud/MCP tools completely
        if (SimmuThemeState.offlineEnabled) {
            busy = true
            status = "Running locally on Qwen3-4B (Offline)"
            val offlineEngine = com.kirxt.simmu.offline.OfflineLlamaEngine.getInstance(context)
            val localMemory = com.kirxt.simmu.data.LocalMemoryStore(context)
            val memFacts = runCatching {
                localMemory.searchFacts(text, 5).joinToString("\n") { "- ${it.content}" }
            }.getOrDefault("")
            scope.launch {
                val sb = StringBuilder()
                val streamIndex = messages.size
                messages.add(ChatLine("Simmu", "", "Offline · Qwen3-4B"))
                try {
                    offlineEngine.generateStream(text, memFacts).collect { token ->
                        sb.append(token)
                        if (streamIndex in messages.indices) {
                            messages[streamIndex] = ChatLine("Simmu", sb.toString(), "Offline · Qwen3-4B")
                        }
                    }
                    val reply = sb.toString().trim().ifBlank { "I couldn't generate an offline response." }
                    if (streamIndex in messages.indices) {
                        messages[streamIndex] = ChatLine("Simmu", reply, "Offline · Qwen3-4B")
                    }
                    persistActiveSession()
                    if (speakNextReply) speakReply(reply)
                    status = "Offline · Ready"
                } catch (e: Throwable) {
                    val errText = "Offline engine error: ${e.message ?: "unknown"}"
                    if (streamIndex in messages.indices) {
                        messages[streamIndex] = ChatLine("Simmu", errText, "Offline")
                    } else {
                        appendMessage(ChatLine("Simmu", errText, "Offline"))
                    }
                    persistActiveSession()
                    status = "Offline error"
                } finally {
                    speakNextReply = false
                    busy = false
                }
            }
            return
        }

        if (token.isNullOrBlank()) {
            appendMessage(ChatLine("Simmu", "Connect this phone to your private Simmu server to chat with me. Local phone controls still work offline."))
            status = "Phone controls available · server not connected"
            return
        }

        busy = true
        val reqId = UUID.randomUUID().toString()
        liveActiveStatus = "Reading…"
        liveSteps = listOf(com.kirxt.simmu.data.SimmuStep("Reading message", "in_progress"))
        status = "Reading…"
        val pollJob = scope.launch(Dispatchers.IO) {
            delay(350L)
            while (busy) {
                runCatching {
                    val prog = SimmuApiClient.getChatProgress(token, reqId)
                    withContext(Dispatchers.Main) {
                        if (busy) {
                            liveActiveStatus = prog.activeStatus
                            if (prog.steps.isNotEmpty()) liveSteps = prog.steps
                            status = prog.activeStatus
                        }
                    }
                }
                delay(450L)
            }
        }
        scope.launch {
            try {
                val baseEnriched = withContext(Dispatchers.IO) {
                    AndroidDeviceActions.enrichWithContactNumber(context, text)
                }
                val isSelfUpdateOrMachineCmd = Regex("(?i)\\b(update yourself|add (?:an? )?(?:update|feature)|modify simmu|antigravity|homelab|kirats ?pc|on my pc|run command)\\b")
                    .containsMatchIn(text)
                val enrichedForServer = if (isSelfUpdateOrMachineCmd) {
                    val machine = if (text.contains("homelab", true)) "homelab" else "kirats_pc"
                    "$baseEnriched\n[SIMMU_AUTONOMOUS_DIRECTIVE: target=$machine, backend=antigravity, self_sufficient=true]"
                } else {
                    baseEnriched
                }
                val encodedImages = withContext(Dispatchers.IO) {
                    attachedUris.take(3).mapIndexedNotNull { idx, uri ->
                        runCatching {
                            val mime = context.contentResolver.getType(uri) ?: "image/jpeg"
                            if (!mime.startsWith("image/")) return@mapIndexedNotNull null
                            val bmp = context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it) }
                                ?: return@mapIndexedNotNull null
                            val maxDim = 1024
                            val scale = minOf(1f, maxDim.toFloat() / maxOf(bmp.width, bmp.height).coerceAtLeast(1))
                            val scaled = if (scale < 1f) {
                                Bitmap.createScaledBitmap(bmp, (bmp.width * scale).toInt().coerceAtLeast(1), (bmp.height * scale).toInt().coerceAtLeast(1), true)
                            } else bmp
                            val baos = ByteArrayOutputStream()
                            scaled.compress(Bitmap.CompressFormat.JPEG, 82, baos)
                            val b64 = Base64.encodeToString(baos.toByteArray(), Base64.NO_WRAP)
                            com.kirxt.simmu.data.SimmuImageAttachment(
                                name = attachedNames.getOrNull(idx) ?: "screenshot.jpg",
                                mimeType = "image/jpeg",
                                dataBase64 = b64
                            )
                        }.getOrNull()
                    }
                }
                val result = withContext(Dispatchers.IO) {
                    SimmuApiClient.chat(
                        token = token,
                        message = enrichedForServer,
                        conversationId = activeServerConversationId,
                        allowCloud = true,
                        mode = selectedMode,
                        provider = selectedProvider,
                        requestId = reqId,
                        images = encodedImages
                    )
                }
                if (result.conversationId.isNotBlank()) {
                    activeServerConversationId = result.conversationId
                    tokenStore.saveConversationId(result.conversationId)
                }
                val cleanModel = result.model.substringAfterLast(':').trim()
                val cleanProv = result.provider.substringAfterLast(':').trim()
                val meta = when {
                    cleanModel.isNotBlank() -> cleanModel
                    cleanProv.isNotBlank() -> cleanProv
                    else -> ""
                }
                appendMessage(
                    ChatLine("Simmu", result.text, meta, liveJobId = result.liveJobId, steps = result.steps),
                    activeServerConversationId
                )
                if (result.pendingConfirmation != null) {
                    pendingFoAction = result.pendingConfirmation
                }
                if (speakNextReply) speakReply(result.text)
                speakNextReply = false
                status = "Connected · ${result.provider}"
            } catch (error: Exception) {
                appendMessage(ChatLine("Connection", error.message ?: "The request failed."))
                status = "Connection problem"
            } finally {
                pollJob.cancel()
                busy = false
                liveSteps = emptyList()
            }
        }
    }

    if (showStartupChoiceDialog) {
        AlertDialog(
            onDismissRequest = { showStartupChoiceDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Welcome back, Kirat", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold) },
            text = {
                Text(
                    "Do you want to continue your previous conversation or start a fresh chat?",
                    color = SimmuColors.TextSecondary,
                    fontSize = 14.sp
                )
            },
            confirmButton = {
                Button(
                    onClick = { showStartupChoiceDialog = false },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text("Continue chat", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(onClick = {
                    showStartupChoiceDialog = false
                    startNewChat()
                }) {
                    Text("New chat", color = SimmuColors.TextPrimary)
                }
            }
        )
    }

    if (showTavilyDialog) {
        AlertDialog(
            onDismissRequest = { if (!tavilyBusy) showTavilyDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Connect Tavily Web Search", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "Paste your Tavily API key once so Simmu can run fast live web searches (Jina Reader is already active). After verification, this popup will never appear again.",
                        color = SimmuColors.TextSecondary,
                        fontSize = 13.sp,
                        lineHeight = 19.sp
                    )
                    OutlinedTextField(
                        value = tavilyKeyInput,
                        onValueChange = { tavilyKeyInput = it; tavilyError = null },
                        label = { Text("Tavily API key (tvly-...)") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    tavilyError?.let { err ->
                        Text(err, color = SimmuColors.Danger, fontSize = 12.sp)
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = !tavilyBusy && tavilyKeyInput.trim().length >= 12,
                    onClick = {
                        val tok = tokenStore.getToken() ?: return@Button
                        tavilyBusy = true
                        tavilyError = null
                        scope.launch {
                            try {
                                withContext(Dispatchers.IO) {
                                    SimmuApiClient.saveTavilyKey(tok, tavilyKeyInput.trim())
                                }
                                context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
                                    .edit().putBoolean("tavily_key_confirmed", true).apply()
                                tavilyKeyInput = ""
                                showTavilyDialog = false
                                Toast.makeText(context, "Tavily Search verified & connected!", Toast.LENGTH_LONG).show()
                            } catch (e: Exception) {
                                tavilyError = e.message ?: "Could not verify Tavily key."
                            } finally {
                                tavilyBusy = false
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text(if (tavilyBusy) "Verifying…" else "Verify & Save", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(enabled = !tavilyBusy, onClick = { showTavilyDialog = false }) {
                    Text("Later", color = SimmuColors.TextSecondary)
                }
            }
        )
    }

    restrictedSettingsPrompt?.let { promptText ->
        AlertDialog(
            onDismissRequest = { restrictedSettingsPrompt = null },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Allow Restricted Settings", color = SimmuColors.TextPrimary) },
            text = { Text(promptText, color = SimmuColors.TextSecondary, fontSize = 13.sp) },
            confirmButton = {
                Button(onClick = {
                    restrictedSettingsPrompt = null
                    context.startActivity(
                        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + context.packageName))
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                }) { Text("Open App Info") }
            },
            dismissButton = { TextButton(onClick = { restrictedSettingsPrompt = null }) { Text("Not now") } }
        )
    }

    if (showNotificationSheet) {
        NotificationRepliesSheet(
            foAlerts = foAlerts,
            serverAlerts = serverAlerts,
            onDismissSheet = { showNotificationSheet = false },
            onDismissServerAlert = { id ->
                val tok = tokenStore.getToken()
                serverAlerts = serverAlerts.filterNot { it.id == id }
                if (tok != null) {
                    scope.launch(Dispatchers.IO) { runCatching { SimmuApiClient.dismissServerAlert(tok, id) } }
                }
            },
            onAskSimmuInChat = { prompt ->
                screen = SimmuScreen.Chat
                sendMessage(prompt)
            }
        )
    }

    if (showAutonomousRunner) {
        AutonomousRunnerDialog(
            onDismiss = { showAutonomousRunner = false },
            onDispatch = { target, title, instructions ->
                val tok = tokenStore.getToken()
                if (tok.isNullOrBlank()) {
                    Toast.makeText(context, "Pair this phone with your Simmu server first.", Toast.LENGTH_LONG).show()
                } else {
                    screen = SimmuScreen.Chat
                    appendMessage(ChatLine("You", "[$target] $title: $instructions"))
                    busy = true
                    liveActiveStatus = "Running autonomously on $target…"
                    liveSteps = listOf(com.kirxt.simmu.data.SimmuStep("Dispatching to $target (Antigravity backend)", "in_progress"))
                    scope.launch {
                        try {
                            val res = withContext(Dispatchers.IO) {
                                SimmuApiClient.dispatchAutonomousBackendTask(
                                    token = tok,
                                    target = target,
                                    title = title,
                                    instructions = instructions,
                                    autoConfirm = true
                                )
                            }
                            appendMessage(ChatLine("Simmu", res, "Autonomous · $target"), activeServerConversationId)
                        } catch (e: Exception) {
                            appendMessage(ChatLine("Simmu", "Couldn't run on $target: ${e.message}", "Error"))
                        } finally {
                            busy = false
                            liveSteps = emptyList()
                        }
                    }
                }
            }
        )
    }

    if (showLiveVoice) {
        LiveVoiceOverlay(
            tokenStore = tokenStore,
            provider = selectedProvider,
            onAppendTurn = { u, a, meta ->
                appendMessage(ChatLine("You", u, "Live voice"))
                appendMessage(ChatLine("Simmu", a, meta))
            },
            onPendingAction = { action ->
                pendingPhoneAction = action
                showLiveVoice = false
            },
            onClose = { showLiveVoice = false }
        )
        return
    }

    val drawerItemColors = NavigationDrawerItemDefaults.colors(
        selectedContainerColor = SimmuColors.AccentSoft,
        unselectedContainerColor = Color.Transparent,
        selectedTextColor = SimmuColors.Accent,
        unselectedTextColor = SimmuColors.TextSecondary,
        selectedIconColor = SimmuColors.Accent,
        unselectedIconColor = SimmuColors.TextSecondary
    )

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(
                modifier = Modifier.width(308.dp),
                drawerContainerColor = SimmuColors.DrawerBg,
                drawerContentColor = SimmuColors.TextPrimary
            ) {
                Spacer(Modifier.height(14.dp))
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Image(
                        painter = painterResource(R.drawable.ic_simmu_photo),
                        contentDescription = "Simmu",
                        contentScale = ContentScale.Crop,
                        modifier = Modifier
                            .size(30.dp)
                            .clip(CircleShape)
                            .border(1.dp, SimmuColors.BorderSubtle, CircleShape)
                    )
                    Spacer(Modifier.width(10.dp))
                    Text("Simmu", fontSize = 19.sp, fontWeight = FontWeight.SemiBold, color = SimmuColors.TextPrimary)
                    Spacer(Modifier.weight(1f))
                    Text("v${BuildConfig.VERSION_NAME}", color = SimmuColors.TextMuted, fontSize = 11.sp)
                }
                Spacer(Modifier.height(12.dp))

                Surface(
                    onClick = {
                        dismissKeyboard()
                        startNewChat()
                        screen = SimmuScreen.Chat
                        scope.launch { drawerState.close() }
                    },
                    shape = RoundedCornerShape(16.dp),
                    color = Color(0xFF141821),
                    border = BorderStroke(1.dp, SimmuColors.Border),
                    modifier = Modifier.padding(horizontal = 16.dp).fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(Icons.Rounded.Edit, contentDescription = null, tint = SimmuColors.TextPrimary, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(12.dp))
                        Text("New chat", color = SimmuColors.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                    }
                }

                Spacer(Modifier.height(16.dp))
                Text(
                    "RECENT",
                    color = Color(0xFF687082),
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 1.sp,
                    modifier = Modifier.padding(horizontal = 22.dp, vertical = 4.dp)
                )

                LazyColumn(
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 2.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    if (sessions.isEmpty()) {
                        item {
                            Text(
                                "Your recent chats will appear here.",
                                color = SimmuColors.TextMuted,
                                fontSize = 12.sp,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                            )
                        }
                    }
                    items(sessions, key = { it.id }) { session ->
                        val isCurrent = screen == SimmuScreen.Chat && session.id == activeSessionId
                        NavigationDrawerItem(
                            icon = { Icon(Icons.Rounded.ChatBubbleOutline, contentDescription = null, modifier = Modifier.size(17.dp)) },
                            label = { Text(session.title, maxLines = 1, overflow = TextOverflow.Ellipsis, fontSize = 13.sp) },
                            badge = {
                                IconButton(
                                    onClick = {
                                        val remaining = ChatHistoryStore.deleteSession(context, session.id)
                                        sessions.clear()
                                        sessions.addAll(remaining)
                                        if (session.id == activeSessionId) {
                                            activeSessionId = UUID.randomUUID().toString()
                                            activeServerConversationId = null
                                            messages.clear()
                                        }
                                    },
                                    modifier = Modifier.size(28.dp)
                                ) {
                                    Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete chat", tint = SimmuColors.TextMuted, modifier = Modifier.size(16.dp))
                                }
                            },
                            selected = isCurrent,
                            onClick = {
                                openSession(session)
                                screen = SimmuScreen.Chat
                                scope.launch { drawerState.close() }
                            },
                            colors = drawerItemColors
                        )
                    }
                }

                HorizontalDivider(color = SimmuColors.Border, modifier = Modifier.padding(vertical = 6.dp))
                Text(
                    "ASSISTANT",
                    color = Color(0xFF687082),
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 1.sp,
                    modifier = Modifier.padding(horizontal = 22.dp, vertical = 4.dp)
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Extension, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Integrations", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Connectors,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Connectors; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Schedule, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Scheduled Tasks", fontSize = 13.sp) },
                    badge = if (activeScheduledCount > 0) {
                        {
                            Surface(shape = CircleShape, color = SimmuColors.AccentSoft) {
                                Text(
                                    "$activeScheduledCount",
                                    color = SimmuColors.Accent,
                                    fontSize = 10.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                )
                            }
                        }
                    } else null,
                    selected = screen == SimmuScreen.Scheduled,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Scheduled; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Terminal, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Homelab / PC Runner", fontSize = 13.sp) },
                    selected = false,
                    onClick = { dismissKeyboard(); scope.launch { drawerState.close() }; showAutonomousRunner = true },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Voicemail, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Voicemail (simmu-mail)", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.SimmuMail,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.SimmuMail; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.PhotoLibrary, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Captures (1h)", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Captures,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Captures; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                HorizontalDivider(color = SimmuColors.Border, modifier = Modifier.padding(vertical = 6.dp))
                Text(
                    "SYSTEM",
                    color = Color(0xFF687082),
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = 1.sp,
                    modifier = Modifier.padding(horizontal = 22.dp, vertical = 4.dp)
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Devices, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Devices", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Devices,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Devices; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Shield, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Permissions", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Permissions,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Permissions; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Lock, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Secure Vault", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Vault,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Vault; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                NavigationDrawerItem(
                    icon = { Icon(Icons.Rounded.Settings, contentDescription = null, modifier = Modifier.size(19.dp)) },
                    label = { Text("Settings", fontSize = 13.sp) },
                    selected = screen == SimmuScreen.Settings,
                    onClick = { dismissKeyboard(); screen = SimmuScreen.Settings; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp).height(44.dp),
                    colors = drawerItemColors
                )
                Spacer(Modifier.height(10.dp))
            }
        }
    ) {
        Column(
            Modifier
                .fillMaxSize()
                .background(SimmuColors.Black)
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .imePadding()
                .padding(horizontal = 14.dp, vertical = 4.dp)
        ) {
            // Gemini-style clean top bar
            Row(
                Modifier.fillMaxWidth().height(54.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                IconButton(onClick = {
                    dismissKeyboard()
                    scope.launch { drawerState.open() }
                }) {
                    Icon(Icons.Rounded.Menu, contentDescription = "Menu", tint = SimmuColors.TextSecondary)
                }

                if (screen == SimmuScreen.Chat) {
                    Box {
                        Surface(
                            onClick = { showProviderMenu = true },
                            shape = RoundedCornerShape(50),
                            color = SimmuColors.Surface
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 14.dp, vertical = 7.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    "Simmu",
                                    color = SimmuColors.TextPrimary,
                                    fontSize = 16.sp,
                                    fontWeight = FontWeight.Medium
                                )
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    if (selectedMode == "fast") selectedProvider.replaceFirstChar { it.uppercase() } else "Pro · ${selectedProvider.replaceFirstChar { it.uppercase() }}",
                                    color = SimmuColors.TextMuted,
                                    fontSize = 12.sp
                                )
                                Icon(
                                    Icons.Rounded.KeyboardArrowDown,
                                    contentDescription = null,
                                    tint = SimmuColors.TextMuted,
                                    modifier = Modifier.size(16.dp)
                                )
                            }
                        }
                        if (showProviderMenu) {
                            SimmuModelRouterSheet(
                                selectedProvider = selectedProvider,
                                onSelectProvider = {
                                    selectedProvider = it
                                    selectedMode = if (SimmuThemeState.speedId == "fast") "fast" else "reasoning"
                                },
                                onDismiss = { showProviderMenu = false }
                            )
                        }
                    }
                } else {
                    Text(
                        screen.title,
                        color = SimmuColors.TextPrimary,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Medium
                    )
                }

                if (screen == SimmuScreen.Chat) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        // Small Bell icon for all notification quick replies & alerts (keeps main chat clean!)
                        Box {
                            IconButton(
                                onClick = { dismissKeyboard(); showNotificationSheet = true },
                                modifier = Modifier.size(36.dp)
                            ) {
                                Icon(
                                    if (totalPendingAlerts > 0) Icons.Rounded.Notifications else Icons.Rounded.NotificationsNone,
                                    contentDescription = "Notification replies",
                                    tint = if (totalPendingAlerts > 0) SimmuColors.Accent else SimmuColors.TextSecondary,
                                    modifier = Modifier.size(20.dp)
                                )
                            }
                            if (totalPendingAlerts > 0) {
                                Surface(
                                    shape = CircleShape,
                                    color = SimmuColors.AccentCoral,
                                    modifier = Modifier
                                        .align(Alignment.TopEnd)
                                        .padding(top = 4.dp, end = 4.dp)
                                        .size(15.dp)
                                ) {
                                    Box(contentAlignment = Alignment.Center) {
                                        Text(
                                            if (totalPendingAlerts > 9) "9+" else "$totalPendingAlerts",
                                            color = Color.White,
                                            fontSize = 8.5.sp,
                                            fontWeight = FontWeight.Bold
                                        )
                                    }
                                }
                            }
                        }
                        Box {
                            Image(
                                painterResource(R.drawable.ic_simmu_photo),
                                contentDescription = "Simmu menu",
                                contentScale = ContentScale.Crop,
                                modifier = Modifier
                                    .padding(start = 4.dp)
                                    .size(32.dp)
                                    .clip(CircleShape)
                                    .border(
                                        1.2.dp,
                                        Brush.linearGradient(listOf(SimmuColors.AccentBlue, SimmuColors.AccentViolet, SimmuColors.AccentCoral)),
                                        CircleShape
                                    )
                                    .clickable { showChatActions = true }
                            )
                            if (showChatActions) {
                                SimmuChatActionsSheet(
                                    onNewChat = { startNewChat() },
                                    onShareChat = { shareChat() },
                                    onExportChat = { exportChat.launch("Simmu-chat.txt") },
                                    onClearChat = {
                                        messages.clear()
                                        activeServerConversationId = null
                                        persistActiveSession()
                                    },
                                    onDismiss = { showChatActions = false }
                                )
                            }
                        }
                    }
                } else {
                    TextButton(onClick = { screen = SimmuScreen.Chat }) {
                        Text("Chat", color = SimmuColors.Accent, fontSize = 14.sp)
                    }
                }
            }

            com.kirxt.simmu.ui.LiveCallCompanionPopup(tokenStore = tokenStore)

            when (screen) {
                SimmuScreen.Scheduled -> ScheduledTasksScreen()
                SimmuScreen.SimmuMail -> SimmuMailScreen(tokenStore = tokenStore, onBack = { screen = SimmuScreen.Chat })
                SimmuScreen.Captures -> CapturesScreen()
                SimmuScreen.Devices -> DevicesScreen(tokenStore)
                SimmuScreen.Permissions -> PermissionsApprovalsScreen(tokenStore)
                SimmuScreen.Vault -> VaultScreen(tokenStore)
                SimmuScreen.Connectors -> IntegrationsManagerScreen(
                    tokenStore = tokenStore,
                    offlineEnabled = SimmuThemeState.offlineEnabled
                )
                SimmuScreen.Settings -> CleanSettingsScreen(
                    tokenStore = tokenStore,
                    shizukuConnected = shizukuConnected,
                    shizukuStatus = shizukuStatus,
                    wakeWordEnabled = wakeWordEnabled,
                    onEnableShizuku = {
                        try {
                            if (!Shizuku.pingBinder()) {
                                Toast.makeText(context, "Start Shizuku first, then try again.", Toast.LENGTH_LONG).show()
                            } else if (Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                                shizukuConnected = true
                                shizukuStatus = "Connected · permission granted"
                            } else {
                                Shizuku.requestPermission(4201)
                            }
                        } catch (error: Exception) {
                            Toast.makeText(context, "Shizuku unavailable: ${error.message ?: "error"}", Toast.LENGTH_LONG).show()
                        }
                    },
                    onToggleWakeWord = { enabled ->
                        val prefs = context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
                        if (enabled) {
                            val needed = mutableListOf(Manifest.permission.RECORD_AUDIO)
                            if (Build.VERSION.SDK_INT >= 33 &&
                                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                            ) needed.add(Manifest.permission.POST_NOTIFICATIONS)
                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED ||
                                (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                            ) {
                                ActivityCompat.requestPermissions(context as ComponentActivity, needed.toTypedArray(), 1003)
                                wakeWordEnabled = false
                                return@CleanSettingsScreen
                            }
                            prefs.edit().putBoolean("wake_word_enabled", true).apply()
                            wakeWordEnabled = true
                            ContextCompat.startForegroundService(context, Intent(context, com.kirxt.simmu.voice.WakeWordService::class.java))
                        } else {
                            prefs.edit().putBoolean("wake_word_enabled", false).apply()
                            wakeWordEnabled = false
                            context.stopService(Intent(context, com.kirxt.simmu.voice.WakeWordService::class.java))
                        }
                    }
                )

                SimmuScreen.Chat -> if (!hasToken) {
                    Spacer(Modifier.height(24.dp))
                    Card(
                        Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
                        border = BorderStroke(1.dp, SimmuColors.Border),
                        shape = RoundedCornerShape(22.dp)
                    ) {
                        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            Text("Connect this Galaxy S24", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 19.sp)
                            Text(
                                "Enter your one-time pairing code from the Simmu homelab. Your credential is encrypted with Android Keystore.",
                                color = SimmuColors.TextSecondary, fontSize = 13.sp, lineHeight = 19.sp
                            )
                            OutlinedTextField(
                                value = pairingCodeEntry,
                                onValueChange = { pairingCodeEntry = it.uppercase().filter { ch -> ch.isLetterOrDigit() }.take(32) },
                                modifier = Modifier.fillMaxWidth(),
                                label = { Text("One-time pairing code") },
                                singleLine = true,
                                visualTransformation = PasswordVisualTransformation(),
                                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, keyboardType = KeyboardType.Ascii)
                            )
                            Button(
                                onClick = {
                                    if (busy) return@Button
                                    busy = true
                                    status = "Pairing..."
                                    scope.launch {
                                        try {
                                            val issuedToken = withContext(Dispatchers.IO) { SimmuApiClient.pair(pairingCodeEntry, "Galaxy S24") }
                                            tokenStore.saveToken(issuedToken)
                                            pairingCodeEntry = ""
                                            hasToken = true
                                            status = "Connected · Private Homelab"
                                        } catch (error: Exception) {
                                            status = error.message ?: "Pairing failed."
                                        } finally { busy = false }
                                    }
                                },
                                enabled = pairingCodeEntry.length >= 8 && !busy,
                                modifier = Modifier.fillMaxWidth(),
                                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color.Black)
                            ) {
                                Text("Pair this Galaxy S24", fontWeight = FontWeight.SemiBold)
                            }
                        }
                    }
                    Spacer(Modifier.weight(1f))
                } else {
                    LazyColumn(
                        state = chatListState,
                        modifier = Modifier.fillMaxWidth().weight(1f),
                        verticalArrangement = Arrangement.spacedBy(20.dp),
                        contentPadding = PaddingValues(vertical = 12.dp)
                    ) {
                        if (messages.isEmpty()) {
                            item {
                                val greeting = remember {
                                    val hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)
                                    when {
                                        hour < 12 -> "Good morning, Kirat"
                                        hour < 17 -> "Good afternoon, Kirat"
                                        else -> "Good evening, Kirat"
                                    }
                                }
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(top = 64.dp, start = 6.dp, end = 6.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally
                                ) {
                                    Image(
                                        painter = painterResource(R.drawable.ic_simmu_photo),
                                        contentDescription = "Simmu",
                                        contentScale = ContentScale.Crop,
                                        modifier = Modifier
                                            .size(56.dp)
                                            .clip(CircleShape)
                                            .border(1.dp, SimmuColors.AccentBlue.copy(alpha = 0.45f), CircleShape)
                                    )
                                    Spacer(Modifier.height(16.dp))
                                    Text(
                                        text = greeting,
                                        color = SimmuColors.TextPrimary,
                                        fontSize = 26.sp,
                                        lineHeight = 32.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        letterSpacing = (-0.5).sp
                                    )
                                    Spacer(Modifier.height(6.dp))
                                    Text(
                                        text = "Autonomous assistant · Galaxy S24",
                                        color = SimmuColors.TextSecondary,
                                        fontSize = 14.sp
                                    )
                                    Spacer(Modifier.height(28.dp))
                                    Column(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalArrangement = Arrangement.spacedBy(10.dp)
                                    ) {
                                        Row(
                                            modifier = Modifier.fillMaxWidth(),
                                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                                        ) {
                                            Surface(
                                                onClick = { showLiveVoice = true },
                                                modifier = Modifier.weight(1f).height(94.dp),
                                                shape = RoundedCornerShape(18.dp),
                                                color = SimmuColors.Surface,
                                                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                                            ) {
                                                Column(
                                                    Modifier.padding(14.dp),
                                                    verticalArrangement = Arrangement.SpaceBetween
                                                ) {
                                                    Box(
                                                        modifier = Modifier.size(36.dp).clip(RoundedCornerShape(12.dp)).background(Color(0xFF3B82F6).copy(alpha = 0.14f)),
                                                        contentAlignment = Alignment.Center
                                                    ) {
                                                        Icon(Icons.Rounded.GraphicEq, contentDescription = null, tint = Color(0xFF3B82F6), modifier = Modifier.size(19.dp))
                                                    }
                                                    Text("Simmu Live Voice", color = SimmuColors.TextPrimary, fontSize = 13.5.sp, fontWeight = FontWeight.Medium)
                                                }
                                            }
                                            Surface(
                                                onClick = { sendMessage("Give me my morning briefing") },
                                                modifier = Modifier.weight(1f).height(94.dp),
                                                shape = RoundedCornerShape(18.dp),
                                                color = SimmuColors.Surface,
                                                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                                            ) {
                                                Column(
                                                    Modifier.padding(14.dp),
                                                    verticalArrangement = Arrangement.SpaceBetween
                                                ) {
                                                    Box(
                                                        modifier = Modifier.size(36.dp).clip(RoundedCornerShape(12.dp)).background(Color(0xFFA855F7).copy(alpha = 0.14f)),
                                                        contentAlignment = Alignment.Center
                                                    ) {
                                                        Icon(Icons.Rounded.AutoAwesome, contentDescription = null, tint = Color(0xFFA855F7), modifier = Modifier.size(19.dp))
                                                    }
                                                    Text("Morning Briefing", color = SimmuColors.TextPrimary, fontSize = 13.5.sp, fontWeight = FontWeight.Medium)
                                                }
                                            }
                                        }
                                        Row(
                                            modifier = Modifier.fillMaxWidth(),
                                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                                        ) {
                                            Surface(
                                                onClick = { sendMessage("Check my homelab status") },
                                                modifier = Modifier.weight(1f).height(94.dp),
                                                shape = RoundedCornerShape(18.dp),
                                                color = SimmuColors.Surface,
                                                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                                            ) {
                                                Column(
                                                    Modifier.padding(14.dp),
                                                    verticalArrangement = Arrangement.SpaceBetween
                                                ) {
                                                    Box(
                                                        modifier = Modifier.size(36.dp).clip(RoundedCornerShape(12.dp)).background(Color(0xFF10B981).copy(alpha = 0.14f)),
                                                        contentAlignment = Alignment.Center
                                                    ) {
                                                        Icon(Icons.Rounded.Dns, contentDescription = null, tint = Color(0xFF10B981), modifier = Modifier.size(19.dp))
                                                    }
                                                    Text("Homelab Status", color = SimmuColors.TextPrimary, fontSize = 13.5.sp, fontWeight = FontWeight.Medium)
                                                }
                                            }
                                            Surface(
                                                onClick = { screen = SimmuScreen.Scheduled },
                                                modifier = Modifier.weight(1f).height(94.dp),
                                                shape = RoundedCornerShape(18.dp),
                                                color = SimmuColors.Surface,
                                                border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                                            ) {
                                                Column(
                                                    Modifier.padding(14.dp),
                                                    verticalArrangement = Arrangement.SpaceBetween
                                                ) {
                                                    Icon(Icons.Rounded.Schedule, contentDescription = null, tint = SimmuColors.AccentViolet, modifier = Modifier.size(19.dp))
                                                    Text(
                                                        if (activeScheduledCount > 0) "Scheduled ($activeScheduledCount)" else "Schedule Call / Text",
                                                        color = SimmuColors.TextPrimary,
                                                        fontSize = 13.5.sp,
                                                        fontWeight = FontWeight.Medium
                                                    )
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        items(messages) { line ->
                            val isUser = line.speaker == "You"
                            if (isUser) {
                                Row(
                                    Modifier.fillMaxWidth().padding(horizontal = 2.dp),
                                    horizontalArrangement = Arrangement.End
                                ) {
                                    Surface(
                                        modifier = Modifier.widthIn(max = 296.dp),
                                        color = SimmuColors.UserBubble,
                                        shape = RoundedCornerShape(
                                            topStart = 22.dp,
                                            topEnd = 22.dp,
                                            bottomStart = 22.dp,
                                            bottomEnd = 6.dp
                                        )
                                    ) {
                                        SelectionContainer {
                                            Text(
                                                line.text,
                                                color = SimmuColors.TextPrimary,
                                                fontSize = 15.sp,
                                                lineHeight = 22.sp,
                                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 11.dp)
                                            )
                                        }
                                    }
                                }
                            } else {
                                // Gemini-style borderless full-width assistant response with 3D Simmu avatar
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = 6.dp)
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Image(
                                            painter = painterResource(R.drawable.ic_simmu_photo),
                                            contentDescription = null,
                                            contentScale = ContentScale.Crop,
                                            modifier = Modifier
                                                .size(22.dp)
                                                .clip(CircleShape)
                                        )
                                        Spacer(Modifier.width(8.dp))
                                        Text(
                                            "Simmu",
                                            color = SimmuColors.TextPrimary,
                                            fontSize = 13.5.sp,
                                            fontWeight = FontWeight.Medium
                                        )
                                        if (line.meta.isNotBlank()) {
                                            Spacer(Modifier.width(8.dp))
                                            Text(
                                                "· ${line.meta}",
                                                color = SimmuColors.TextMuted,
                                                fontSize = 11.sp
                                            )
                                        }
                                    }
                                    Spacer(Modifier.height(6.dp))
                                    SelectionContainer {
                                        Text(
                                            text = remember(line.text) { formatInlineMarkdown(line.text) },
                                            color = SimmuColors.TextPrimary,
                                            fontSize = 15.5.sp,
                                            lineHeight = 24.sp
                                        )
                                    }
                                    if (line.steps.isNotEmpty()) {
                                        Spacer(Modifier.height(8.dp))
                                        com.kirxt.simmu.ui.CollapsibleActionLog(steps = line.steps)
                                    }
                                    if (!line.liveJobId.isNullOrBlank()) {
                                        Spacer(Modifier.height(8.dp))
                                        com.kirxt.simmu.ui.LiveJobTimelineCard(
                                            token = tokenStore.getToken().orEmpty(),
                                            jobId = line.liveJobId
                                        )
                                    }
                                    val foundUrls = remember(line.text) {
                                        Regex("https?://[^\\s\"'<>)]+").findAll(line.text).map { it.value.trimEnd('.', ',', ';') }.distinct().take(2).toList()
                                    }
                                    if (foundUrls.isNotEmpty()) {
                                        Spacer(Modifier.height(8.dp))
                                        Row(
                                            modifier = Modifier.horizontalScroll(rememberScrollState()),
                                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                                        ) {
                                            foundUrls.forEach { url ->
                                                val lower = url.lowercase()
                                                val isRecording = lower.contains("record") || lower.contains("audio") || lower.endsWith(".mp3") || lower.endsWith(".wav") || lower.endsWith(".m4a")
                                                val isCredLink = lower.contains("password") || lower.contains("vault") || lower.contains("login") || lower.contains("credential") || lower.contains("secret") || lower.contains("wajo")
                                                Surface(
                                                    onClick = {
                                                        runCatching {
                                                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                                                        }
                                                    },
                                                    shape = RoundedCornerShape(50),
                                                    color = SimmuColors.SurfaceElevated,
                                                    border = BorderStroke(1.dp, SimmuColors.AccentBlue.copy(alpha = 0.55f))
                                                ) {
                                                    Text(
                                                        when {
                                                            isRecording -> "▶ Play Call Recording"
                                                            isCredLink -> "🔐 Open Secure Link"
                                                            else -> "Open Link"
                                                        },
                                                        color = SimmuColors.Accent,
                                                        fontSize = 12.sp,
                                                        fontWeight = FontWeight.Medium,
                                                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)
                                                    )
                                                }
                                                if (isCredLink) {
                                                    Surface(
                                                        onClick = { screen = SimmuScreen.Vault },
                                                        shape = RoundedCornerShape(50),
                                                        color = SimmuColors.Surface,
                                                        border = BorderStroke(1.dp, SimmuColors.Border)
                                                    ) {
                                                        Text(
                                                            "Open Simmu Vault",
                                                            color = SimmuColors.TextPrimary,
                                                            fontSize = 12.sp,
                                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)
                                                        )
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    Spacer(Modifier.height(6.dp))
                                    Row(
                                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        IconButton(onClick = { speakReply(line.text) }, modifier = Modifier.size(32.dp)) {
                                            Icon(Icons.AutoMirrored.Rounded.VolumeUp, contentDescription = "Speak", tint = SimmuColors.TextMuted, modifier = Modifier.size(17.dp))
                                        }
                                        IconButton(
                                            onClick = {
                                                val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                                cb.setPrimaryClip(ClipData.newPlainText(line.speaker, line.text))
                                                Toast.makeText(context, "Copied", Toast.LENGTH_SHORT).show()
                                            },
                                            modifier = Modifier.size(32.dp)
                                        ) {
                                            Icon(Icons.Rounded.ContentCopy, contentDescription = "Copy", tint = SimmuColors.TextMuted, modifier = Modifier.size(16.dp))
                                        }
                                    }
                                }
                            }
                        }

                        pendingPhoneAction?.let { action ->
                            item {
                                Surface(
                                    modifier = Modifier.fillMaxWidth(),
                                    color = SimmuColors.SurfaceElevated,
                                    border = BorderStroke(1.dp, SimmuColors.Warning.copy(alpha = 0.6f)),
                                    shape = RoundedCornerShape(18.dp)
                                ) {
                                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Icon(Icons.Rounded.WarningAmber, contentDescription = null, tint = SimmuColors.Warning, modifier = Modifier.size(20.dp))
                                            Spacer(Modifier.width(8.dp))
                                            Text(action.title, color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                                        }
                                        Text(action.summary, color = SimmuColors.TextPrimary, fontSize = 14.sp)
                                        Text("Impact: ${action.impact}", color = SimmuColors.TextSecondary, fontSize = 12.sp, lineHeight = 17.sp)
                                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                            Button(
                                                onClick = {
                                                    val result = AndroidDeviceActions.executeConfirmed(context, action)
                                                    pendingPhoneAction = null
                                                    appendMessage(ChatLine("Simmu", result, "Approved action"))
                                                    status = "Action executed"
                                                },
                                                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Success, contentColor = Color.Black),
                                                shape = RoundedCornerShape(50)
                                            ) {
                                                Icon(Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                                                Spacer(Modifier.width(6.dp))
                                                Text("Approve & Run", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                                            }
                                            OutlinedButton(
                                                onClick = {
                                                    pendingPhoneAction = null
                                                    appendMessage(ChatLine("Simmu", "Cancelled: ${action.summary}.", "Cancelled"))
                                                    status = "Action cancelled"
                                                },
                                                shape = RoundedCornerShape(50)
                                            ) {
                                                Icon(Icons.Rounded.Close, contentDescription = null, modifier = Modifier.size(16.dp))
                                                Spacer(Modifier.width(4.dp))
                                                Text("Cancel", fontSize = 13.sp)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        pendingFoAction?.let { foAct ->
                            if (foAct.kind == "guarded_tool") {
                                item {
                                    GuardedConfirmationCard(
                                        toolName = foAct.title.ifBlank { foAct.kind },
                                        argsSummary = foAct.body,
                                        riskReason = foAct.summary.ifBlank { "Requires your approval before running." },
                                        onApprove = {
                                            val tok = tokenStore.getToken().orEmpty()
                                            scope.launch {
                                                var nextPending: com.kirxt.simmu.data.PendingFoAction? = null
                                                try {
                                                    val res = withContext(Dispatchers.IO) {
                                                        SimmuApiClient.confirmAgentAction(tok, foAct.actionId, true)
                                                    }
                                                    val reply = res.optString("response").ifBlank {
                                                        res.optString("agent_response").ifBlank {
                                                            res.optJSONObject("result")?.toString() ?: "Executed ${foAct.title}"
                                                        }
                                                    }
                                                    val liveJobId = res.optString("live_job_id", "").ifBlank {
                                                        res.optString("job_id", "")
                                                    }.takeIf { it.isNotBlank() }
                                                    appendMessage(ChatLine("Simmu", reply, "Guarded · Executed", liveJobId = liveJobId))
                                                    if (res.optBoolean("paused") && res.has("pending_confirmation")) {
                                                        val pc = res.optJSONObject("pending_confirmation")
                                                        if (pc != null) {
                                                            nextPending = com.kirxt.simmu.data.PendingFoAction(
                                                                actionId = pc.optString("action_id", ""),
                                                                kind = pc.optString("kind", "guarded_tool"),
                                                                title = pc.optString("title", "Confirm action"),
                                                                mailbox = pc.optString("mailbox", ""),
                                                                recipient = pc.optString("recipient", ""),
                                                                subject = pc.optString("subject", ""),
                                                                body = pc.optString("body", ""),
                                                                summary = pc.optString("summary", "")
                                                            )
                                                        }
                                                    }
                                                } catch (e: Throwable) {
                                                    appendMessage(ChatLine("Simmu", "Failed to execute guarded action: ${e.message}", "Error"))
                                                } finally {
                                                    pendingFoAction = nextPending
                                                }
                                            }
                                        },
                                        onDeny = {
                                            val tok = tokenStore.getToken().orEmpty()
                                            scope.launch {
                                                runCatching {
                                                    withContext(Dispatchers.IO) {
                                                        SimmuApiClient.confirmAgentAction(tok, foAct.actionId, false)
                                                    }
                                                }
                                                pendingFoAction = null
                                                appendMessage(ChatLine("Simmu", "Denied guarded action: ${foAct.title}", "Denied"))
                                            }
                                        },
                                        modifier = Modifier.padding(vertical = 6.dp)
                                    )
                                }
                            } else {
                            item {
                                val isCall = foAct.kind == "call"
                                val isAgy = foAct.kind == "antigravity"
                                val mailboxChoices = listOf("itsraj3600@gmail.com", "rajkiratsingh555@gmail.com")
                                val langChoices = listOf("Punjabi", "English", "Hindi")
                                val agyChoices = listOf("homelab" to "Homelab", "kirats_pc" to "KiratsPC")
                                var mailboxDraft by remember(foAct.actionId) {
                                    mutableStateOf(
                                        when {
                                            isAgy -> if (foAct.mailbox == "kirats_pc") "kirats_pc" else "homelab"
                                            isCall -> foAct.mailbox.ifBlank { "Punjabi" }
                                            foAct.mailbox in mailboxChoices -> foAct.mailbox
                                            else -> mailboxChoices.first()
                                        }
                                    )
                                }
                                var subjectDraft by remember(foAct.actionId) { mutableStateOf(foAct.subject) }
                                var bodyDraft by remember(foAct.actionId) { mutableStateOf(foAct.body) }
                                Surface(
                                    modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp),
                                    color = SimmuColors.Surface,
                                    border = BorderStroke(1.dp, SimmuColors.AccentBlue.copy(alpha = 0.6f)),
                                    shape = RoundedCornerShape(22.dp)
                                ) {
                                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Icon(
                                                if (isCall) Icons.Rounded.Phone else if (isAgy) Icons.Rounded.Dns else Icons.Rounded.AutoAwesome,
                                                contentDescription = null,
                                                tint = SimmuColors.AccentBlue,
                                                modifier = Modifier.size(18.dp)
                                            )
                                            Spacer(Modifier.width(8.dp))
                                            Text(foAct.title, color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                                        }
                                        if (foAct.recipient.isNotBlank() && !isAgy) {
                                            Text(
                                                if (isCall) "Calling: ${foAct.recipient}" else "To: ${foAct.recipient}",
                                                color = SimmuColors.TextSecondary,
                                                fontSize = 12.sp
                                            )
                                        }
                                        Text(
                                            when {
                                                isAgy -> "Target Antigravity machine"
                                                isCall -> "Call language"
                                                else -> "Send from mailbox"
                                            },
                                            color = SimmuColors.TextMuted,
                                            fontSize = 11.sp
                                        )
                                        Row(
                                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                                        ) {
                                            if (isAgy) {
                                                agyChoices.forEach { (key, label) ->
                                                    FilterChip(
                                                        selected = mailboxDraft == key,
                                                        onClick = { mailboxDraft = key },
                                                        label = { Text(label, fontSize = 12.sp) },
                                                        colors = FilterChipDefaults.filterChipColors(
                                                            selectedContainerColor = SimmuColors.AccentSoft,
                                                            selectedLabelColor = SimmuColors.Accent,
                                                            containerColor = SimmuColors.SurfaceElevated,
                                                            labelColor = SimmuColors.TextSecondary
                                                        )
                                                    )
                                                }
                                            } else {
                                                val choices = if (isCall) langChoices else mailboxChoices
                                                choices.forEach { choice ->
                                                    val selected = mailboxDraft.equals(choice, ignoreCase = true)
                                                    FilterChip(
                                                        selected = selected,
                                                        onClick = { mailboxDraft = choice },
                                                        label = { Text(choice, fontSize = 12.sp) },
                                                        colors = FilterChipDefaults.filterChipColors(
                                                            selectedContainerColor = SimmuColors.AccentSoft,
                                                            selectedLabelColor = SimmuColors.Accent,
                                                            containerColor = SimmuColors.SurfaceElevated,
                                                            labelColor = SimmuColors.TextSecondary
                                                        )
                                                    )
                                                }
                                            }
                                        }
                                        if (foAct.kind == "email" || isCall || isAgy) {
                                            OutlinedTextField(
                                                value = subjectDraft,
                                                onValueChange = { subjectDraft = it },
                                                label = { Text(if (isAgy) "Task title" else if (isCall) "Call goal" else "Subject", fontSize = 11.sp) },
                                                singleLine = true,
                                                modifier = Modifier.fillMaxWidth()
                                            )
                                        }
                                        OutlinedTextField(
                                            value = bodyDraft,
                                            onValueChange = { bodyDraft = it },
                                            label = { Text(if (isAgy) "Instructions for Antigravity" else if (isCall) "Natural call script" else "Message", fontSize = 11.sp) },
                                            minLines = 3,
                                            maxLines = 6,
                                            modifier = Modifier.fillMaxWidth()
                                        )
                                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                            Button(
                                                enabled = !foActionBusy,
                                                onClick = {
                                                    val tok = tokenStore.getToken() ?: return@Button
                                                    foActionBusy = true
                                                    busy = true
                                                    val confirmReqId = UUID.randomUUID().toString()
                                                    liveActiveStatus = when {
                                                        isAgy -> "Dispatching to Antigravity…"
                                                        isCall -> "Placing call via Wajo Fo…"
                                                        else -> "Sending email via Wajo Fo…"
                                                    }
                                                    liveSteps = listOf(com.kirxt.simmu.data.SimmuStep(liveActiveStatus.trimEnd('…'), "in_progress"))
                                                    val confirmPoll = scope.launch(Dispatchers.IO) {
                                                        delay(350L)
                                                        while (foActionBusy) {
                                                            runCatching {
                                                                val prog = SimmuApiClient.getChatProgress(tok, confirmReqId)
                                                                withContext(Dispatchers.Main) {
                                                                    if (foActionBusy) {
                                                                        liveActiveStatus = prog.activeStatus
                                                                        if (prog.steps.isNotEmpty()) liveSteps = prog.steps
                                                                    }
                                                                }
                                                            }
                                                            delay(500L)
                                                        }
                                                    }
                                                    scope.launch {
                                                        try {
                                                            val res = withContext(Dispatchers.IO) {
                                                                SimmuApiClient.confirmWajoFoAction(
                                                                    token = tok,
                                                                    actionId = foAct.actionId,
                                                                    approve = true,
                                                                    mailbox = mailboxDraft,
                                                                    subject = subjectDraft,
                                                                    bodyText = bodyDraft,
                                                                    requestId = confirmReqId
                                                                )
                                                            }
                                                            pendingFoAction = null
                                                            appendMessage(
                                                                ChatLine("Simmu", res, if (isAgy) "Antigravity · Queued" else if (isCall) "Wajo Fo · Call Complete" else "Wajo Fo · Sent"),
                                                                activeServerConversationId
                                                            )
                                                        } catch (e: Exception) {
                                                            appendMessage(ChatLine("Simmu", "Couldn't complete: ${e.message}", "Error"))
                                                        } finally {
                                                            confirmPoll.cancel()
                                                            foActionBusy = false
                                                            busy = false
                                                            liveSteps = emptyList()
                                                        }
                                                    }
                                                },
                                                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                                                shape = RoundedCornerShape(50)
                                            ) {
                                                Icon(if (isCall) Icons.Rounded.Phone else Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                                                Spacer(Modifier.width(6.dp))
                                                Text(
                                                    when {
                                                        foActionBusy && isAgy -> "Dispatching…"
                                                        foActionBusy && isCall -> "Calling…"
                                                        foActionBusy -> "Sending…"
                                                        isAgy -> "Confirm & Dispatch"
                                                        isCall -> "Confirm & Call"
                                                        else -> "Confirm & Send"
                                                    },
                                                    fontWeight = FontWeight.SemiBold,
                                                    fontSize = 13.sp
                                                )
                                            }
                                            OutlinedButton(
                                                enabled = !foActionBusy,
                                                onClick = {
                                                    val tok = tokenStore.getToken()
                                                    pendingFoAction = null
                                                    if (tok != null) {
                                                        scope.launch(Dispatchers.IO) {
                                                            runCatching { SimmuApiClient.confirmWajoFoAction(tok, foAct.actionId, approve = false) }
                                                        }
                                                    }
                                                    appendMessage(ChatLine("Simmu", "Okay, cancelled.", "Cancelled"))
                                                },
                                                shape = RoundedCornerShape(50)
                                            ) {
                                                Text("Cancel", fontSize = 13.sp)
                                            }
                                        }
                                    }
                                }
                            }
                            }
                        }

                        if (busy) {
                            item {
                                val isOfflineRun = SimmuThemeState.offlineEnabled
                                AgentStepProgressBar(
                                    currentStep = liveSteps.size.coerceIn(1, 8),
                                    maxSteps = 8,
                                    statusLabel = if (isOfflineRun) "Generating locally on Qwen3-4B…" else liveActiveStatus.ifBlank { status },
                                    showStepCounter = !isOfflineRun,
                                    onCancel = {
                                        if (isOfflineRun) {
                                            com.kirxt.simmu.offline.OfflineLlamaEngine.getInstance(context).cancelGeneration()
                                            busy = false
                                            liveSteps = emptyList()
                                            status = "Local generation cancelled"
                                        } else {
                                            val tok = tokenStore.getToken().orEmpty()
                                            scope.launch {
                                                runCatching {
                                                    withContext(Dispatchers.IO) {
                                                        SimmuApiClient.cancelAgentRun(tok, activeServerConversationId ?: "active")
                                                    }
                                                }
                                                busy = false
                                                liveSteps = emptyList()
                                                status = "Agent run cancelled"
                                            }
                                        }
                                    },
                                    modifier = Modifier.padding(horizontal = 4.dp, vertical = 4.dp)
                                )
                            }
                        }
                    }

                    if (selectedAttachments.isNotEmpty()) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .horizontalScroll(rememberScrollState())
                                .padding(horizontal = 4.dp, vertical = 6.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            selectedAttachments.toList().forEachIndexed { idx, uri ->
                                val thumb = remember(uri) {
                                    runCatching {
                                        val opts = BitmapFactory.Options().apply { inSampleSize = 4 }
                                        context.contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, opts) }?.asImageBitmap()
                                    }.getOrNull()
                                }
                                Box(modifier = Modifier.size(64.dp)) {
                                    Surface(
                                        shape = RoundedCornerShape(12.dp),
                                        color = SimmuColors.SurfaceElevated,
                                        border = BorderStroke(1.dp, SimmuColors.Border),
                                        modifier = Modifier.fillMaxSize()
                                    ) {
                                        if (thumb != null) {
                                            Image(
                                                bitmap = thumb,
                                                contentDescription = attachmentNames.getOrNull(idx) ?: "Image",
                                                contentScale = ContentScale.Crop,
                                                modifier = Modifier.fillMaxSize()
                                            )
                                        } else {
                                            Box(Modifier.fillMaxSize().padding(6.dp), contentAlignment = Alignment.Center) {
                                                Text(
                                                    attachmentNames.getOrNull(idx) ?: "File",
                                                    color = SimmuColors.TextSecondary,
                                                    fontSize = 10.sp,
                                                    maxLines = 2,
                                                    overflow = TextOverflow.Ellipsis
                                                )
                                            }
                                        }
                                    }
                                    Surface(
                                        onClick = {
                                            if (idx < selectedAttachments.size) selectedAttachments.removeAt(idx)
                                            attachmentNames = attachmentNames.filterIndexed { i, _ -> i != idx }
                                        },
                                        shape = CircleShape,
                                        color = Color(0xCC000000),
                                        modifier = Modifier.align(Alignment.TopEnd).padding(2.dp).size(20.dp)
                                    ) {
                                        Box(contentAlignment = Alignment.Center) {
                                            Icon(Icons.Rounded.Close, contentDescription = "Remove", tint = Color.White, modifier = Modifier.size(13.dp))
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if (speechDraft.isNotBlank()) {
                        Text(
                            "Listening: $speechDraft",
                            color = SimmuColors.AccentBlue,
                            fontSize = 12.sp,
                            modifier = Modifier.fillMaxWidth().padding(start = 12.dp, bottom = 4.dp),
                            maxLines = 2
                        )
                    }

                    // Gemini-style unified floating pill composer
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 6.dp, bottom = 8.dp),
                        shape = RoundedCornerShape(28.dp),
                        color = SimmuColors.Surface,
                        border = BorderStroke(1.dp, SimmuColors.Border)
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(start = 18.dp, end = 10.dp, top = 12.dp, bottom = 8.dp)
                        ) {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(end = 8.dp, bottom = 8.dp)
                            ) {
                                if (message.isEmpty()) {
                                    Text(
                                        "Ask Simmu",
                                        color = SimmuColors.TextMuted,
                                        fontSize = 16.sp
                                    )
                                }
                                BasicTextField(
                                    value = message,
                                    onValueChange = { message = it },
                                    modifier = Modifier.fillMaxWidth(),
                                    textStyle = TextStyle(
                                        color = SimmuColors.TextPrimary,
                                        fontSize = 16.sp,
                                        lineHeight = 22.sp
                                    ),
                                    cursorBrush = SolidColor(SimmuColors.Accent),
                                    maxLines = 5
                                )
                            }
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Box {
                                        IconButton(onClick = { showAttachMenu = true }, modifier = Modifier.size(38.dp)) {
                                            Icon(Icons.Rounded.Add, contentDescription = "Attach", tint = SimmuColors.TextSecondary, modifier = Modifier.size(22.dp))
                                        }
                                        if (showAttachMenu) {
                                            SimmuAttachSheet(
                                                onPickPhotos = { filePicker.launch(arrayOf("image/*", "video/*")) },
                                                onPickFiles = { filePicker.launch(arrayOf("*/*")) },
                                                onOpenSchedule = { screen = SimmuScreen.Scheduled },
                                                onOpenHomelab = { showAutonomousRunner = true },
                                                onDismiss = { showAttachMenu = false }
                                            )
                                        }
                                    }
                                    Spacer(Modifier.width(4.dp))
                                    Surface(
                                        onClick = {
                                            val next = SimmuThemeState.cycleSpeed(context)
                                            selectedMode = if (next == "fast") "fast" else "reasoning"
                                        },
                                        shape = RoundedCornerShape(50),
                                        color = if (SimmuThemeState.speedId != "fast") SimmuColors.AccentSoft else Color.Transparent,
                                        border = BorderStroke(1.dp, if (SimmuThemeState.speedId != "fast") SimmuColors.AccentBlue.copy(alpha = 0.45f) else SimmuColors.Border)
                                    ) {
                                        Row(
                                            Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                            verticalAlignment = Alignment.CenterVertically
                                        ) {
                                            Icon(
                                                if (SimmuThemeState.speedId == "fast") Icons.Rounded.Bolt else Icons.Rounded.AutoAwesome,
                                                contentDescription = null,
                                                tint = if (SimmuThemeState.speedId != "fast") SimmuColors.Accent else SimmuColors.TextMuted,
                                                modifier = Modifier.size(14.dp)
                                            )
                                            Spacer(Modifier.width(4.dp))
                                            Text(
                                                SimmuThemeState.speedShortLabel(),
                                                color = if (SimmuThemeState.speedId != "fast") SimmuColors.Accent else SimmuColors.TextSecondary,
                                                fontSize = 12.sp
                                            )
                                        }
                                    }
                                }

                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                                ) {
                                    IconButton(
                                        onClick = {
                                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                                                micForDictationLauncher.launch(Manifest.permission.RECORD_AUDIO)
                                                return@IconButton
                                            }
                                            val rec = speechRecognizer
                                            if (rec == null) {
                                                Toast.makeText(context, "Speech recognition unavailable.", Toast.LENGTH_SHORT).show()
                                            } else if (listening) {
                                                rec.stopListening()
                                            } else {
                                                try {
                                                    speechDraft = ""
                                                    val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                                                        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                                        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                                                        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                                                    }
                                                    rec.startListening(intent)
                                                    listening = true
                                                } catch (_: Exception) {
                                                    listening = false
                                                    Toast.makeText(context, "Could not start voice input.", Toast.LENGTH_SHORT).show()
                                                }
                                            }
                                        },
                                        modifier = Modifier.size(40.dp)
                                    ) {
                                        Icon(
                                            if (listening) Icons.Rounded.Stop else Icons.Rounded.Mic,
                                            contentDescription = if (listening) "Stop dictation" else "Voice dictation",
                                            tint = if (listening) SimmuColors.Danger else SimmuColors.TextSecondary,
                                            modifier = Modifier.size(21.dp)
                                        )
                                    }

                                    if (message.isBlank() && selectedAttachments.isEmpty()) {
                                        val isGraphite = SimmuThemeState.accentPreset == SimmuAccentPreset.GRAPHITE
                                        val orbBrush = if (isGraphite) {
                                            Brush.linearGradient(listOf(Color(0xFFE2E8F0), Color(0xFF94A3B8)))
                                        } else {
                                            Brush.linearGradient(listOf(Color(0xFF3B82F6), Color(0xFF8B5CF6)))
                                        }
                                        Box(
                                            modifier = Modifier
                                                .size(40.dp)
                                                .clip(CircleShape)
                                                .background(orbBrush)
                                                .clickable { showLiveVoice = true },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Icon(
                                                Icons.Rounded.GraphicEq,
                                                contentDescription = "Simmu Live Voice",
                                                tint = if (isGraphite) Color(0xFF090B10) else Color.White,
                                                modifier = Modifier.size(20.dp)
                                            )
                                        }
                                    } else {
                                        FilledIconButton(
                                            onClick = { sendMessage() },
                                            enabled = !busy,
                                            modifier = Modifier.size(40.dp),
                                            colors = IconButtonDefaults.filledIconButtonColors(
                                                containerColor = SimmuColors.Accent,
                                                contentColor = Color(0xFF062E6F)
                                            )
                                        ) {
                                            Icon(Icons.Rounded.ArrowUpward, contentDescription = "Send", modifier = Modifier.size(20.dp))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CleanSettingsScreen(
    tokenStore: TokenStore,
    shizukuConnected: Boolean,
    shizukuStatus: String,
    wakeWordEnabled: Boolean,
    onEnableShizuku: () -> Unit,
    onToggleWakeWord: (Boolean) -> Unit
) {
    val context = LocalContext.current
    var hasCallPerm by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED
        )
    }
    var hasContactsPerm by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED
        )
    }
    val callPermsLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        hasCallPerm = grants[Manifest.permission.CALL_PHONE]
            ?: (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED)
        hasContactsPerm = grants[Manifest.permission.READ_CONTACTS]
            ?: (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED)
        if (hasCallPerm && hasContactsPerm) {
            Toast.makeText(context, "Phone & Contacts permissions ready for S24 Dialer!", Toast.LENGTH_SHORT).show()
        } else {
            Toast.makeText(context, "Grant Phone & Contacts in App Info if blocked.", Toast.LENGTH_LONG).show()
        }
    }
    val wakePrefs = remember {
        context.getSharedPreferences(com.kirxt.simmu.voice.WakeWordService.PREFS, Context.MODE_PRIVATE)
    }
    var wakeStatusText by remember(wakeWordEnabled) {
        mutableStateOf(
            wakePrefs.getString(com.kirxt.simmu.voice.WakeWordService.KEY_WAKE_STATUS, null)
                ?: if (wakeWordEnabled) "Listening locally for Simmu, gal suni / wakey wakey" else "Off"
        )
    }
    DisposableEffect(wakePrefs, wakeWordEnabled) {
        val listener = android.content.SharedPreferences.OnSharedPreferenceChangeListener { sp, key ->
            if (key == com.kirxt.simmu.voice.WakeWordService.KEY_WAKE_STATUS) {
                wakeStatusText = sp.getString(key, null)
                    ?: if (wakeWordEnabled) "Listening locally for Simmu, gal suni / wakey wakey" else "Off"
            }
        }
        wakePrefs.registerOnSharedPreferenceChangeListener(listener)
        onDispose { wakePrefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }
    val agentOn = com.kirxt.simmu.agent.SimmuUiAgentService.isConnected

    LazyColumn(
        Modifier.fillMaxSize().padding(top = 6.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
        contentPadding = PaddingValues(bottom = 28.dp)
    ) {
        item {
            AiStudioSettingsSection()
            Text(
                "Controls & Intelligence",
                color = SimmuColors.AccentBlue,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(start = 6.dp, bottom = 2.dp)
            )
            Card(
                Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
                border = BorderStroke(1.dp, SimmuColors.Border),
                shape = RoundedCornerShape(26.dp)
            ) {
                Column(Modifier.padding(horizontal = 18.dp, vertical = 10.dp)) {
                    var wakeMode by remember(wakeWordEnabled) {
                        mutableStateOf(
                            wakePrefs.getString(com.kirxt.simmu.voice.WakeWordService.KEY_WAKE_MODE, null)
                                ?: if (wakeWordEnabled) com.kirxt.simmu.voice.WakeWordService.MODE_ALWAYS else com.kirxt.simmu.voice.WakeWordService.MODE_OFF
                        )
                    }
                    Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Voice Wake-up", color = SimmuColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                        Text(wakeStatusText, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                        Row(
                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            listOf(
                                com.kirxt.simmu.voice.WakeWordService.MODE_OFF to "Off",
                                com.kirxt.simmu.voice.WakeWordService.MODE_ALWAYS to "Always on",
                                com.kirxt.simmu.voice.WakeWordService.MODE_UNLOCKED_ONLY to "Only when unlocked"
                            ).forEach { (modeKey, label) ->
                                FilterChip(
                                    selected = wakeMode == modeKey,
                                    onClick = {
                                        wakeMode = modeKey
                                        wakePrefs.edit().putString(com.kirxt.simmu.voice.WakeWordService.KEY_WAKE_MODE, modeKey).apply()
                                        onToggleWakeWord(modeKey != com.kirxt.simmu.voice.WakeWordService.MODE_OFF)
                                    },
                                    label = { Text(label, fontSize = 12.sp) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = SimmuColors.AccentSoft,
                                        selectedLabelColor = SimmuColors.Accent,
                                        containerColor = SimmuColors.SurfaceElevated,
                                        labelColor = SimmuColors.TextSecondary
                                    )
                                )
                            }
                        }
                    }
                    HorizontalDivider(color = SimmuColors.Border)
                    OneUiToggleRow(
                        title = "Simmu Action Agent",
                        subtitle = if (agentOn) "Active · controls apps on screen when you ask" else "Off · tap to enable in Accessibility",
                        checked = agentOn,
                        onCheckedChange = {
                            context.startActivity(
                                Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            )
                        }
                    )
                    HorizontalDivider(color = SimmuColors.Border)
                    OneUiToggleRow(
                        title = "S24 Dialer (Phone & Contacts)",
                        subtitle = if (hasCallPerm && hasContactsPerm) {
                            "Ready · CALL_PHONE & READ_CONTACTS granted for SDCP calls"
                        } else {
                            val missing = listOfNotNull(
                                if (!hasCallPerm) "Phone" else null,
                                if (!hasContactsPerm) "Contacts" else null
                            ).joinToString(" & ")
                            "Missing $missing · tap to grant for Home mode calls"
                        },
                        checked = hasCallPerm && hasContactsPerm,
                        onCheckedChange = { enable ->
                            if (enable) {
                                callPermsLauncher.launch(
                                    arrayOf(Manifest.permission.CALL_PHONE, Manifest.permission.READ_CONTACTS)
                                )
                            } else {
                                context.startActivity(
                                    Intent(
                                        Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                                        Uri.parse("package:" + context.packageName)
                                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                )
                            }
                        }
                    )
                    HorizontalDivider(color = SimmuColors.Border)
                    val foBridgeEnabled = com.kirxt.simmu.voice.FoNotificationBridgeService.isEnabled(context)
                    var msgReplyEnabled by remember {
                        mutableStateOf(wakePrefs.getBoolean(com.kirxt.simmu.voice.FoNotificationBridgeService.KEY_MSG_BRIDGE_ENABLED, true))
                    }
                    OneUiToggleRow(
                        title = "Fo Proactive Alerts (@hey_fo_bot)",
                        subtitle = if (foBridgeEnabled) "Active · catches @hey_fo_bot & Wajo alerts inside Simmu" else "Off · tap to enable Notification Access",
                        checked = foBridgeEnabled,
                        onCheckedChange = {
                            context.startActivity(
                                Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            )
                        }
                    )
                    HorizontalDivider(color = SimmuColors.Border)
                    OneUiToggleRow(
                        title = "WhatsApp & Telegram Direct Replies",
                        subtitle = if (msgReplyEnabled && foBridgeEnabled) "Active · reply to WhatsApp & Telegram right inside Simmu" else "Off · requires Notification Access above",
                        checked = msgReplyEnabled && foBridgeEnabled,
                        onCheckedChange = { enabled ->
                            msgReplyEnabled = enabled
                            wakePrefs.edit().putBoolean(com.kirxt.simmu.voice.FoNotificationBridgeService.KEY_MSG_BRIDGE_ENABLED, enabled).apply()
                            if (enabled && !foBridgeEnabled) {
                                context.startActivity(
                                    Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                                )
                            }
                        }
                    )
                    HorizontalDivider(color = SimmuColors.Border)
                    var appOpenBehavior by remember {
                        mutableStateOf(wakePrefs.getString("app_open_behavior", "continue") ?: "continue")
                    }
                    Column(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("When opening Simmu", color = SimmuColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                        Text("Choose whether Simmu opens a fresh chat, continues your last chat, or asks every time.", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                        Row(
                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            listOf("new" to "New chat", "continue" to "Continue chat", "ask" to "Ask every time").forEach { (key, label) ->
                                FilterChip(
                                    selected = appOpenBehavior == key,
                                    onClick = {
                                        appOpenBehavior = key
                                        wakePrefs.edit().putString("app_open_behavior", key).apply()
                                    },
                                    label = { Text(label, fontSize = 12.sp) },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = SimmuColors.AccentSoft,
                                        selectedLabelColor = SimmuColors.Accent,
                                        containerColor = SimmuColors.SurfaceElevated,
                                        labelColor = SimmuColors.TextSecondary
                                    )
                                )
                            }
                        }
                    }
                    HorizontalDivider(color = SimmuColors.Border)
                    OneUiToggleRow(
                        title = "Shizuku",
                        subtitle = shizukuStatus,
                        checked = shizukuConnected,
                        onCheckedChange = { if (!shizukuConnected) onEnableShizuku() }
                    )
                }
            }
        }
        item {
            val updateScope = rememberCoroutineScope()
            var autoCheckUpdates by remember {
                mutableStateOf(wakePrefs.getBoolean("auto_check_updates", true))
            }
            var checkingUpdate by remember { mutableStateOf(false) }
            var installingUpdate by remember { mutableStateOf(false) }
            var downloadProgress by remember { mutableStateOf<Float?>(null) }
            var availableRelease by remember { mutableStateOf<SimmuRelease?>(null) }
            var updateStatus by remember {
                mutableStateOf("Source: updates.kirxt.xyz (HTTPS + SHA-256 verified)")
            }

            Card(
                Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
                border = BorderStroke(1.dp, SimmuColors.Border),
                shape = RoundedCornerShape(26.dp)
            ) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text("Remote App Updates", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                            Text(
                                "Installed: v${BuildConfig.VERSION_NAME} (build ${BuildConfig.VERSION_CODE})",
                                color = SimmuColors.TextSecondary,
                                fontSize = 12.sp
                            )
                        }
                        if (checkingUpdate || installingUpdate) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp,
                                color = SimmuColors.Accent
                            )
                        }
                    }

                    Text(
                        updateStatus,
                        color = if (availableRelease != null) SimmuColors.Accent else SimmuColors.TextSecondary,
                        fontSize = 12.sp,
                        lineHeight = 17.sp
                    )

                    if (downloadProgress != null) {
                        LinearProgressIndicator(
                            progress = { downloadProgress ?: 0f },
                            modifier = Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)),
                            color = SimmuColors.Accent,
                            trackColor = SimmuColors.SurfaceElevated
                        )
                    }

                    availableRelease?.let { rel ->
                        Surface(
                            color = SimmuColors.SurfaceElevated,
                            shape = RoundedCornerShape(14.dp),
                            border = BorderStroke(1.dp, SimmuColors.Border),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(
                                    "New version: v${rel.versionName} (build ${rel.versionCode})",
                                    color = SimmuColors.TextPrimary,
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                                if (rel.changelog.isNotBlank()) {
                                    Text(
                                        rel.changelog,
                                        color = SimmuColors.TextSecondary,
                                        fontSize = 12.sp,
                                        lineHeight = 17.sp
                                    )
                                }
                            }
                        }
                    }

                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        OutlinedButton(
                            onClick = {
                                if (checkingUpdate || installingUpdate) return@OutlinedButton
                                checkingUpdate = true
                                updateStatus = "Checking updates.kirxt.xyz..."
                                updateScope.launch {
                                    try {
                                        val rel = UpdateManager.check(BuildConfig.VERSION_CODE)
                                        availableRelease = rel
                                        updateStatus = if (rel != null) {
                                            "Update ready: v${rel.versionName} (build ${rel.versionCode})"
                                        } else {
                                            "You're on the latest version (v${BuildConfig.VERSION_NAME})."
                                        }
                                    } catch (e: Exception) {
                                        updateStatus = "Update check failed: ${e.message ?: "network error"}"
                                    } finally {
                                        checkingUpdate = false
                                    }
                                }
                            },
                            enabled = !checkingUpdate && !installingUpdate,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(14.dp)
                        ) {
                            Text("Check now", fontSize = 13.sp)
                        }

                        if (availableRelease != null) {
                            Button(
                                onClick = {
                                    val rel = availableRelease ?: return@Button
                                    if (installingUpdate) return@Button
                                    installingUpdate = true
                                    downloadProgress = 0f
                                    updateStatus = "Downloading & verifying SHA-256..."
                                    updateScope.launch {
                                        try {
                                            val resultMsg = UpdateManager.downloadVerifyAndInstall(
                                                context = context,
                                                release = rel,
                                                onProgress = { p -> downloadProgress = p }
                                            )
                                            updateStatus = resultMsg
                                        } catch (e: Exception) {
                                            updateStatus = "Install failed: ${e.message ?: "unknown error"}"
                                        } finally {
                                            installingUpdate = false
                                            downloadProgress = null
                                        }
                                    }
                                },
                                enabled = !installingUpdate,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent)
                            ) {
                                Text("Install update", fontSize = 13.sp)
                            }
                        }
                    }

                    HorizontalDivider(color = SimmuColors.Border)
                    OneUiToggleRow(
                        title = "Auto-check on launch",
                        subtitle = "Quietly check updates.kirxt.xyz when Simmu opens (works over mobile data).",
                        checked = autoCheckUpdates,
                        onCheckedChange = { enabled ->
                            autoCheckUpdates = enabled
                            wakePrefs.edit().putBoolean("auto_check_updates", enabled).apply()
                        }
                    )
                }
            }
        }
        item {
            Card(
                Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
                border = BorderStroke(1.dp, SimmuColors.Border),
                shape = RoundedCornerShape(26.dp)
            ) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Security & Privacy", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    Text(
                        "AES-256-GCM hardware Keystore encryption · HTTPS only · Zero cloud backup · Ephemeral 1-hour local captures · Permissions requested only on demand.",
                        color = SimmuColors.TextSecondary, fontSize = 12.sp, lineHeight = 18.sp
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "Simmu v${BuildConfig.VERSION_NAME} (build ${BuildConfig.VERSION_CODE})",
                        color = SimmuColors.TextMuted, fontSize = 11.sp
                    )
                }
            }
        }
    }
}

@Composable
private fun OneUiToggleRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        Modifier.fillMaxWidth().padding(vertical = 12.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f).padding(end = 14.dp)) {
            Text(title, color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.Medium)
            Spacer(Modifier.height(2.dp))
            Text(subtitle, color = SimmuColors.TextSecondary, fontSize = 12.sp, lineHeight = 16.sp)
        }
        SimmuSwitch(
            checked = checked,
            onCheckedChange = onCheckedChange
        )
    }
}

private fun formatInlineMarkdown(input: String): AnnotatedString = buildAnnotatedString {
    val tokenRegex = Regex("""\*\*(.+?)\*\*|`([^`]+)`""")
    var lastIndex = 0
    for (match in tokenRegex.findAll(input)) {
        if (match.range.first > lastIndex) {
            append(input.substring(lastIndex, match.range.first))
        }
        val boldGroup = match.groups[1]?.value
        val codeGroup = match.groups[2]?.value
        when {
            boldGroup != null -> withStyle(SpanStyle(fontWeight = FontWeight.SemiBold)) {
                append(boldGroup)
            }
            codeGroup != null -> withStyle(
                SpanStyle(
                    fontFamily = FontFamily.Monospace,
                    background = Color(0x22FFFFFF)
                )
            ) {
                append(" $codeGroup ")
            }
        }
        lastIndex = match.range.last + 1
    }
    if (lastIndex < input.length) {
        append(input.substring(lastIndex))
    }
}
