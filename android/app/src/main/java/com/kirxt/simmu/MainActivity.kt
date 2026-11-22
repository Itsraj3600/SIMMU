package com.kirxt.simmu

import android.Manifest
import android.app.Activity
import android.content.Context
import android.app.role.RoleManager
import android.os.Build
import android.content.Intent
import android.net.Uri
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.RecognitionListener
import android.speech.tts.TextToSpeech
import java.util.Locale
import android.content.ClipData
import android.content.ClipboardManager
import android.widget.Toast
import android.provider.OpenableColumns
import android.content.pm.PackageManager
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.enableEdgeToEdge
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.update.SimmuRelease
import com.kirxt.simmu.update.UpdateManager
import rikka.shizuku.Shizuku
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), 1001)
        }
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(
                background = Color(0xFF000000), surface = Color(0xFF101010),
                surfaceVariant = Color(0xFF1B1B1B), primary = Color(0xFFE5E5E5),
                onPrimary = Color.Black, onBackground = Color(0xFFF5F5F5),
                onSurface = Color(0xFFF5F5F5)
            )) { SimmuHome(TokenStore(applicationContext)) }
        }
    }
}

private data class ChatLine(val speaker: String, val text: String)

@Composable
private fun SimmuHome(tokenStore: TokenStore) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var speechReady by remember { mutableStateOf(false) }
    val speechEngine = remember(context) {
        TextToSpeech(context) { result -> speechReady = result == TextToSpeech.SUCCESS }
    }
    DisposableEffect(speechEngine) {
        onDispose {
            speechEngine.stop()
            speechEngine.shutdown()
        }
    }
    fun speakReply(text: String) {
        if (!speechReady) {
            Toast.makeText(context, "Android speech voice is still loading.", Toast.LENGTH_SHORT).show()
            return
        }
        val locale = when {
            text.any { it in '\u0A00'..'\u0A7F' } -> Locale("pa", "IN")
            text.any { it in '\u0900'..'\u097F' } -> Locale("hi", "IN")
            else -> Locale.getDefault()
        }
        speechEngine.language = locale
        val voice = speechEngine.voices?.firstOrNull {
            it.locale.language == locale.language &&
                (it.name.contains("female", true) || it.name.contains("woman", true))
        }
        if (voice != null) speechEngine.voice = voice
        speechEngine.setSpeechRate(0.96f)
        speechEngine.setPitch(1.04f)
        speechEngine.speak(text, TextToSpeech.QUEUE_FLUSH, null, "simmu-chat-" + System.currentTimeMillis())
    }
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val messages = remember { mutableStateListOf<ChatLine>() }
    fun shareChat() {
        val transcript = messages.joinToString("\n\n") { it.speaker + ": " + it.text }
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
    var status by remember { mutableStateOf(if (hasToken) "Connected to your private assistant" else "Connect your phone to Simmu") }
    var shizukuStatus by remember { mutableStateOf("Checking Shizuku service…") }
    var message by remember { mutableStateOf("") }
    var speakNextReply by remember { mutableStateOf(false) }
    var listening by remember { mutableStateOf(false) }
    var speechDraft by remember { mutableStateOf("") }
    var showAttachMenu by remember { mutableStateOf(false) }
    var showChatActions by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var screen by remember { mutableStateOf("Chat") }
    var voiceMode by remember { mutableStateOf("Voice") }
    var wakeWordEnabled by remember {
        mutableStateOf(context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
            .getBoolean("wake_word_enabled", false))
    }
    var updateStatus by remember { mutableStateOf("Checking for updatesâ€¦") }
    var availableRelease by remember { mutableStateOf<SimmuRelease?>(null) }
    var checkingUpdate by remember { mutableStateOf(false) }
    val chatListState = rememberLazyListState()
    DisposableEffect(Unit) {
        fun refreshShizukuStatus() {
            shizukuStatus = when {
                !Shizuku.pingBinder() -> "Shizuku service not running · start Shizuku and return here"
                Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED -> "Shizuku connected · permission granted"
                else -> "Shizuku connected · permission not granted"
            }
        }
        val binderReceived = Shizuku.OnBinderReceivedListener {
            refreshShizukuStatus()
        }
        val binderDead = Shizuku.OnBinderDeadListener {
            shizukuStatus = "Shizuku service disconnected"
        }
        val permissionResult = Shizuku.OnRequestPermissionResultListener { requestCode, grantResult ->
            if (requestCode == 4201) {
                shizukuStatus = if (grantResult == PackageManager.PERMISSION_GRANTED) {
                    "Shizuku connected · permission granted"
                } else {
                    "Shizuku permission denied · no privileged operations enabled"
                }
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
                    messages.forEach { line ->
                        writer.write(line.speaker + ": " + line.text + "\n\n")
                    }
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
            override fun onRmsChanged(rmsdB: Float) {}
            override fun onBufferReceived(buffer: ByteArray?) {}
            override fun onEndOfSpeech() { listening = false }
            override fun onError(error: Int) {
                listening = false
                speechDraft = ""
                if (error != android.speech.SpeechRecognizer.ERROR_NO_MATCH &&
                    error != android.speech.SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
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
            override fun onEvent(eventType: Int, params: Bundle?) {}
        })
        onDispose {
            speechRecognizer?.cancel()
            speechRecognizer?.destroy()
        }
    }

    fun checkConnection() {
        val token = tokenStore.getToken() ?: return
        busy = true
        status = "Checking secure connectionâ€¦"
        scope.launch {
            try {
                status = withContext(Dispatchers.IO) { SimmuApiClient.verifyToken(token) }
            } catch (error: Exception) {
                status = error.message ?: "Could not connect to Simmu"
            } finally { busy = false }
        }
    }

    fun checkForUpdates(silent: Boolean) {
        if (checkingUpdate) return
        checkingUpdate = true
        if (!silent) updateStatus = "Checking your private release serverâ€¦"
        scope.launch {
            try {
                val release = UpdateManager.check(BuildConfig.VERSION_CODE)
                availableRelease = release
                updateStatus = if (release == null) "You're up to date Â· v" + BuildConfig.VERSION_NAME
                    else "Version " + release.versionName + " is available"
                if (release != null) status = "Update available Â· open Settings"
            } catch (error: Exception) {
                updateStatus = error.message ?: "Update check unavailable. Make sure Tailscale is connected."
            } finally { checkingUpdate = false }
        }
    }

    LaunchedEffect(hasToken) {
        val serviceIntent = Intent(context, com.kirxt.simmu.sdcp.SdcpHeartbeatService::class.java)
        if (hasToken && !tokenStore.getToken().isNullOrBlank()) {
            androidx.core.content.ContextCompat.startForegroundService(context, serviceIntent)
        } else {
            context.stopService(serviceIntent)
        }
    }
    LaunchedEffect(Unit) { checkForUpdates(silent = true) }
    LaunchedEffect(messages.size, busy) {
        if (messages.isNotEmpty()) chatListState.animateScrollToItem(messages.lastIndex)
    }

    fun sendMessage() {
        val text = message.trim()
        val token = tokenStore.getToken()
        if (text.isEmpty() || busy) return
        message = ""
        messages.add(ChatLine("You", text))
        // Execute only the deterministic, allow-listed Android actions locally.
        // Natural-language questions continue to the private Simmu API.
        val localAction = try { AndroidDeviceActions.execute(context, text) } catch (error: Exception) {
            "I couldn't complete that phone action: " + (error.message ?: "Android returned an error.")
        }
        if (localAction != null) {
            messages.add(ChatLine("Simmu", localAction))
            if (speakNextReply) speakReply(localAction)
            speakNextReply = false
            status = "Completed on this phone"
            return
        }
        if (token.isNullOrBlank()) {
            messages.add(ChatLine("Simmu", "Connect this phone to your private Simmu server to chat with me. Basic phone controls that do not need the server are still available."))
            status = "Phone controls available Â· server not connected"
            return
        }
        busy = true
        status = "Simmu is thinkingâ€¦"
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    SimmuApiClient.chat(token, text, tokenStore.getConversationId(), true)
                }
                tokenStore.saveConversationId(result.conversationId)
                messages.add(ChatLine("Simmu", result.text))
                if (speakNextReply) speakReply(result.text)
                speakNextReply = false
                status = "Connected Â· " + result.provider
            } catch (error: Exception) {
                messages.add(ChatLine("Connection", error.message ?: "The request failed."))
                status = "Connection problem"
            } finally { busy = false }
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(drawerContainerColor = Color(0xFF101010), drawerContentColor = Color.White) {
                Spacer(Modifier.height(18.dp))
                Text("SIMMU", modifier = Modifier.padding(horizontal = 22.dp), fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text("Your private assistant", modifier = Modifier.padding(horizontal = 22.dp, vertical = 4.dp), color = Color.Gray, fontSize = 12.sp)
                Spacer(Modifier.height(20.dp))
                NavigationDrawerItem(
                    label = { Text("+   New chat") }, selected = screen == "Chat",
                    onClick = { messages.clear(); screen = "Chat"; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp),
                    colors = NavigationDrawerItemDefaults.colors(selectedContainerColor = Color(0xFF292929), unselectedTextColor = Color.White, selectedTextColor = Color.White)
                )
                NavigationDrawerItem(
                    label = { Text("âš™   Settings") }, selected = screen == "Settings",
                    onClick = { screen = "Settings"; scope.launch { drawerState.close() } },
                    modifier = Modifier.padding(horizontal = 12.dp),
                    colors = NavigationDrawerItemDefaults.colors(selectedContainerColor = Color(0xFF292929), unselectedTextColor = Color.White, selectedTextColor = Color.White)
                )
                Spacer(Modifier.weight(1f))
                Text("Private Â· Tailscale protected", modifier = Modifier.padding(20.dp), color = Color.Gray, fontSize = 11.sp)
            }
        }
    ) {
        Column(Modifier.fillMaxSize().background(Color.Black).windowInsetsPadding(WindowInsets.safeDrawing).imePadding().padding(horizontal = 16.dp, vertical = 10.dp)) {
            Row(Modifier.fillMaxWidth().height(54.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = { scope.launch { drawerState.open() } }) { Text("â˜°", color = Color.White, fontSize = 25.sp) }
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(if (screen == "Chat") "Simmu" else "Settings", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold)
                    if (screen == "Chat") Text(status, color = Color(0xFF999999), fontSize = 10.sp, maxLines = 1)
                }
                if (screen == "Chat") {
                    Box {
                        TextButton(onClick = { showChatActions = true }) {
                            Text("⋮", color = Color.White, fontSize = 25.sp)
                        }
                        DropdownMenu(expanded = showChatActions, onDismissRequest = { showChatActions = false }) {
                            DropdownMenuItem(text = { Text("Share chat") }, onClick = {
                                showChatActions = false
                                shareChat()
                            })
                            DropdownMenuItem(text = { Text("Export chat") }, onClick = {
                                showChatActions = false
                                exportChat.launch("Simmu-chat.txt")
                            })
                        }
                    }
                } else {
                    TextButton(onClick = { screen = "Chat" }) { Text("Chat", color = Color.White, fontSize = 14.sp) }
                }
            }

            if (screen == "Settings") {
                SettingsScreen(
                    hasToken, shizukuStatus, status, updateStatus, availableRelease, checkingUpdate,
                    { checkForUpdates(false) },
                    { release ->
                        scope.launch {
                            try { updateStatus = UpdateManager.downloadVerifyAndInstall(context, release) }
                            catch (error: Exception) { updateStatus = error.message ?: "Could not download or verify the update." }
                        }
                    },
                    {
                        ActivityCompat.requestPermissions(context as ComponentActivity,
                            arrayOf(Manifest.permission.RECORD_AUDIO, Manifest.permission.CAMERA, Manifest.permission.CALL_PHONE, Manifest.permission.READ_CONTACTS), 1002)
                    },
                    {
                        try {
                            if (!Shizuku.pingBinder()) {
                                Toast.makeText(context, "Start Shizuku first, then try again.", Toast.LENGTH_LONG).show()
                            } else if (Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED) {
                                scope.launch {
                                    val connectionInfo = withContext(Dispatchers.IO) {
                                        runCatching {
                                            val uid = Shizuku.getUid()
                                            val selinux = Shizuku.getSELinuxContext() ?: "unknown"
                                            val api = Shizuku.getVersion()
                                            "uid=$uid; selinux=$selinux; api=$api"
                                        }.getOrElse { "ERROR: " + it.javaClass.simpleName + ": " + (it.message ?: "unknown error") }
                                    }
                                    shizukuStatus = if (connectionInfo.contains("uid=2000") && connectionInfo.contains("u:r:shell:s0")) {
                                        "Shizuku connected | shell identity verified | API " + Shizuku.getVersion()
                                    } else {
                                        "Permission granted, binder check: " + connectionInfo
                                    }
                                    Toast.makeText(context, shizukuStatus, Toast.LENGTH_LONG).show()
                                }
                            } else if (Shizuku.isPreV11()) {
                                Toast.makeText(context, "This Shizuku version is too old. Update Shizuku first.", Toast.LENGTH_LONG).show()
                            } else {
                                Shizuku.requestPermission(4201)
                            }
                        } catch (error: Exception) {
                            Toast.makeText(context, "Shizuku unavailable: " + (error.message ?: "unknown error"), Toast.LENGTH_LONG).show()
                        }
                    },
                    {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                            val roleManager = context.getSystemService(RoleManager::class.java)
                            if (roleManager != null && roleManager.isRoleAvailable(RoleManager.ROLE_ASSISTANT)) {
                                context.startActivity(roleManager.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT))
                            } else {
                                context.startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
                            }
                        } else {
                            context.startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
                        }
                    },
                    { enabled ->
                        val prefs = context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
                        if (enabled) {
                            val needed = mutableListOf(Manifest.permission.RECORD_AUDIO)
                            if (Build.VERSION.SDK_INT >= 33 &&
                                ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                                needed.add(Manifest.permission.POST_NOTIFICATIONS)
                            }
                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED ||
                                (Build.VERSION.SDK_INT >= 33 && ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)) {
                                ActivityCompat.requestPermissions(context as ComponentActivity, needed.toTypedArray(), 1003)
                                wakeWordEnabled = false
                                return@SettingsScreen
                            }
                            prefs.edit().putBoolean("wake_word_enabled", true).apply()
                            wakeWordEnabled = true
                            ContextCompat.startForegroundService(context, Intent(context, com.kirxt.simmu.voice.WakeWordService::class.java))
                        } else {
                            prefs.edit().putBoolean("wake_word_enabled", false).apply()
                            wakeWordEnabled = false
                            context.stopService(Intent(context, com.kirxt.simmu.voice.WakeWordService::class.java))
                        }
                    },
                    wakeWordEnabled,
                    { tokenStore.clearToken(); hasToken = false; messages.clear(); status = "Disconnected" },
                    { checkConnection() }
                )
            } else if (!hasToken) {
                Spacer(Modifier.height(26.dp))
                Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color(0xFF111111)), shape = RoundedCornerShape(22.dp)) {
                    Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("Connect this Galaxy S24", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 19.sp)
                        Text("Generate a one-time pairing code on your Simmu homelab. It expires after five minutes and can only connect one device. Your permanent device credential is stored securely with Android Keystore.", color = Color(0xFFB8B8B8), fontSize = 13.sp, lineHeight = 19.sp)
                        OutlinedTextField(
                            value = pairingCodeEntry, onValueChange = { pairingCodeEntry = it.uppercase().filter { ch -> ch.isLetterOrDigit() }.take(32) },
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("One-time pairing code") }, singleLine = true,
                            visualTransformation = PasswordVisualTransformation(),
                            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, keyboardType = KeyboardType.Ascii)
                        )
                        Button(onClick = {
                            if (busy) return@Button
                            busy = true
                            status = "Pairing securely with your homelabâ€¦"
                            scope.launch {
                                try {
                                    val issuedToken = withContext(Dispatchers.IO) {
                                        SimmuApiClient.pair(pairingCodeEntry, "Galaxy S24")
                                    }
                                    tokenStore.saveToken(issuedToken)
                                    pairingCodeEntry = ""
                                    hasToken = true
                                    status = "Paired Â· verifying secure connectionâ€¦"
                                    checkConnection()
                                } catch (error: Exception) {
                                    status = error.message ?: "Pairing failed. Request a fresh code."
                                    busy = false
                                }
                            }
                        }, enabled = pairingCodeEntry.length >= 8 && !busy, modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE5E5E5))) {
                            Text("Pair this Galaxy S24", color = Color.Black)
                        }
                    }
                }
                Spacer(Modifier.weight(1f))
            } else {
                LazyColumn(state = chatListState, modifier = Modifier.fillMaxWidth().weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(vertical = 12.dp)) {
                    if (messages.isEmpty()) {
                        item {
                            Spacer(Modifier.height(70.dp))
                            Text("What can I help with?", color = Color.White, fontSize = 27.sp, fontWeight = FontWeight.Medium)
                            Text("Talk to me, ask a question, or control your phone.", color = Color(0xFF999999), fontSize = 14.sp)
                            Spacer(Modifier.height(12.dp))
                            SuggestionChip(onClick = { message = "What can you do on my phone?" }, label = { Text("Explore phone controls") })
                        }
                    }
                    items(messages) { line ->
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = if (line.speaker == "You") Arrangement.End else Arrangement.Start) {
                            Column(
                                Modifier.fillMaxWidth(0.88f).background(
                                    if (line.speaker == "You") Color(0xFF252525) else Color(0xFF111111),
                                    RoundedCornerShape(topStart = 19.dp, topEnd = 19.dp,
                                        bottomStart = if (line.speaker == "You") 19.dp else 5.dp,
                                        bottomEnd = if (line.speaker == "You") 5.dp else 19.dp)
                                ).padding(horizontal = 15.dp, vertical = 12.dp)
                            ) {
                                SelectionContainer {
                                    Text(line.text, color = Color(0xFFF5F5F5), fontSize = 15.sp, lineHeight = 22.sp)
                                }
                                TextButton(onClick = {
                                    val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                    clipboard.setPrimaryClip(ClipData.newPlainText(line.speaker, line.text))
                                    Toast.makeText(context, "Message copied", Toast.LENGTH_SHORT).show()
                                }, contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)) {
                                    Text("Copy", color = Color(0xFFAAAAAA), fontSize = 11.sp)
                                }
                                if (line.speaker == "Simmu") {
                                    TextButton(onClick = { speakReply(line.text) },
                                        contentPadding = PaddingValues(horizontal = 4.dp, vertical = 0.dp)) {
                                        Text("â–¶  Speak", color = Color(0xFFAAAAAA), fontSize = 11.sp)
                                    }
                                }
                            }
                        }
                    }
                }
                if (busy) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                    CircularProgressIndicator(color = Color.White, modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
                }

                if (attachmentNames.isNotEmpty()) {
                    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
                        Text(attachmentNames.joinToString("  Â·  "), color = Color(0xFFBBBBBB), fontSize = 11.sp, maxLines = 2)
                        Text("Attachments are selected on this device. Secure file upload is not yet supported by the current SIMMU chat API.", color = Color(0xFF888888), fontSize = 10.sp)
                        TextButton(onClick = { selectedAttachments.clear(); attachmentNames = emptyList() }) {
                            Text("Remove attachments", color = Color(0xFFAAAAAA), fontSize = 11.sp)
                        }
                    }
                }
                if (speechDraft.isNotBlank()) {
                    Text("Listening · " + speechDraft, color = Color(0xFFAAAAAA), fontSize = 12.sp,
                        modifier = Modifier.fillMaxWidth().padding(start = 12.dp, bottom = 4.dp), maxLines = 2)
                }
                Row(Modifier.fillMaxWidth().padding(bottom = 8.dp, top = 2.dp), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    Box {
                        IconButton(onClick = { showAttachMenu = true }, modifier = Modifier.size(44.dp)) {
                            Text("+", color = Color.White, fontSize = 29.sp)
                        }
                        DropdownMenu(expanded = showAttachMenu, onDismissRequest = { showAttachMenu = false }) {
                            DropdownMenuItem(text = { Text("Photos & videos") }, onClick = {
                                showAttachMenu = false
                                filePicker.launch(arrayOf("image/*", "video/*"))
                            })
                            DropdownMenuItem(text = { Text("Files") }, onClick = {
                                showAttachMenu = false
                                filePicker.launch(arrayOf("*/*"))
                            })
                        }
                    }
                    IconButton(onClick = {
                        val recognizer = speechRecognizer
                        if (recognizer == null) {
                            Toast.makeText(context, "Speech recognition is unavailable on this device.", Toast.LENGTH_SHORT).show()
                        } else if (listening) {
                            recognizer.stopListening()
                        } else {
                            try {
                                speechDraft = ""
                                val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                    putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                                    putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                                }
                                recognizer.startListening(intent)
                                listening = true
                            } catch (_: Exception) {
                                listening = false
                                Toast.makeText(context, "Could not start voice input.", Toast.LENGTH_SHORT).show()
                            }
                        }
                    }, modifier = Modifier.size(44.dp)) {
                        Text(if (listening) "Stop" else "Mic", color = if (listening) Color(0xFFE5A08B) else Color.White, fontSize = 12.sp)
                    }
                    OutlinedTextField(value = message, onValueChange = { message = it }, modifier = Modifier.weight(1f),
                        placeholder = { Text("Message Simmu") }, maxLines = 5, shape = RoundedCornerShape(26.dp))
                    FilledIconButton(onClick = { sendMessage() }, enabled = message.isNotBlank() && !busy,
                        modifier = Modifier.size(48.dp), colors = IconButtonDefaults.filledIconButtonColors(containerColor = Color(0xFFE5E5E5))) {
                        Text("â†‘", color = Color.Black, fontSize = 22.sp)
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingsScreen(
    hasToken: Boolean, shizukuStatus: String, status: String, updateStatus: String, release: SimmuRelease?, checkingUpdate: Boolean,
    onCheckUpdates: () -> Unit, onInstallUpdate: (SimmuRelease) -> Unit,
    onEnablePhoneControls: () -> Unit, onEnableShizuku: () -> Unit, onDefaultAssistant: () -> Unit,
    onToggleWakeWord: (Boolean) -> Unit, wakeWordEnabled: Boolean,
    onForgetDevice: () -> Unit, onTestConnection: () -> Unit
) {
    LazyColumn(Modifier.fillMaxSize().padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(12.dp), contentPadding = PaddingValues(bottom = 24.dp)) {
        item {
            SettingsCard("Phone controls", "Calls, contacts, flashlight, volume, media and app launching") {
                Button(onClick = onEnablePhoneControls, modifier = Modifier.fillMaxWidth()) { Text("Grant phone permissions") }
            }
        }
        item {
            SettingsCard("SDCP & Shizuku", "Connect Simmu to Shizuku for approved advanced device operations") {
                Text(shizukuStatus, color = Color(0xFFCCCCCC), fontSize = 12.sp)
                Button(onClick = onEnableShizuku, modifier = Modifier.fillMaxWidth()) { Text("Connect Shizuku") }
            }
        }
        item {
            SettingsCard("Assistant & voice", "Use Simmu from your Galaxy assistant gesture") {
                Button(onClick = onDefaultAssistant, modifier = Modifier.fillMaxWidth()) { Text("Choose Simmu as default assistant") }
                Text("Voice input uses on-device recognition where available. Use Speak under any reply for spoken output. Wake listening runs locally through Android's on-device speech recognizer and requires a persistent microphone notification.", color = Color.Gray, fontSize = 12.sp)
                Button(onClick = { onToggleWakeWord(!wakeWordEnabled) }, modifier = Modifier.fillMaxWidth()) {
                    Text(if (wakeWordEnabled) "Turn off Hey Simmu wake word" else "Enable Hey Simmu wake word")
                }
                Text(if (wakeWordEnabled) "Wake listener enabled Â· say â€œHey Simmuâ€ or â€œHi Simmuâ€" else "Wake listener is off", color = Color.Gray, fontSize = 11.sp)
            }
        }
        item {
            SettingsCard("Connection & privacy", status) {
                if (hasToken) {
                    TextButton(onClick = onTestConnection) { Text("Test homelab connection") }
                    TextButton(onClick = onForgetDevice) { Text("Forget this device", color = Color(0xFFE5A08B)) }
                } else Text("This phone is not connected yet.", color = Color.Gray, fontSize = 12.sp)
                Text("Your device token is encrypted on this phone. SIMMU will use an authenticated HTTPS connection to your private homelab.", color = Color.Gray, fontSize = 12.sp)
            }
        }
        item {
            SettingsCard("Updates", "Automatic update check runs when Simmu opens") {
                Text(updateStatus, color = Color(0xFFCCCCCC), fontSize = 13.sp)
                release?.let { available ->
                    Text("Version " + available.versionName, color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(available.changelog, color = Color.Gray, fontSize = 12.sp)
                    Text("SHA-256: " + available.sha256, color = Color.Gray, fontSize = 10.sp)
                    Button(onClick = { onInstallUpdate(available) }, enabled = !checkingUpdate, modifier = Modifier.fillMaxWidth()) { Text("Download, verify & install") }
                }
                OutlinedButton(onClick = onCheckUpdates, enabled = !checkingUpdate, modifier = Modifier.fillMaxWidth()) {
                    Text(if (checkingUpdate) "Checkingâ€¦" else "Check for updates")
                }
                Text("SIMMU downloads the APK over HTTPS, verifies its SHA-256 checksum, then asks Android to install it. Your approval is always required.", color = Color.Gray, fontSize = 11.sp)
            }
        }
        item {
            SettingsCard("About SIMMU", "Version " + BuildConfig.VERSION_NAME) {
                Text("A private, single-user assistant connected to your KIRXT homelab.", color = Color.Gray, fontSize = 12.sp)
            }
        }
    }
}

@Composable
private fun SettingsCard(title: String, subtitle: String, content: @Composable ColumnScope.() -> Unit) {
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color(0xFF111111)), shape = RoundedCornerShape(20.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, color = Color.White, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
            Text(subtitle, color = Color(0xFF999999), fontSize = 12.sp)
            content()
        }
    }
}



