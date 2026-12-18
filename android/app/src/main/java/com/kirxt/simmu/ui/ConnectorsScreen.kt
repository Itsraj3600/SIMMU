package com.kirxt.simmu.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Cloud
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material.icons.rounded.ImageSearch
import androidx.compose.material.icons.rounded.Key
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.CloudConnectorInfo
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.data.SimmuOsintStatus
import com.kirxt.simmu.data.WajoFoStatus
import com.kirxt.simmu.security.TokenStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private const val MAX_EXIF_BYTES = 12 * 1024 * 1024

@Composable
fun ConnectorsScreen(tokenStore: TokenStore) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    var foStatus by remember { mutableStateOf<WajoFoStatus?>(null) }
    var tavilyConfigured by remember { mutableStateOf<Boolean?>(null) }
    var osintStatus by remember { mutableStateOf<SimmuOsintStatus?>(null) }
    var cloudConnectors by remember { mutableStateOf<List<CloudConnectorInfo>>(emptyList()) }

    // Guided API key setup dialogs (no hardwired key fields in settings; disappear after save)
    var activeCloudConnector by remember { mutableStateOf<CloudConnectorInfo?>(null) }
    var cloudKeyInput by remember { mutableStateOf("") }
    var cloudKeyBusy by remember { mutableStateOf(false) }
    var cloudKeyError by remember { mutableStateOf<String?>(null) }

    var showNumverifyDialog by remember { mutableStateOf(false) }
    var numverifyKeyInput by remember { mutableStateOf("") }
    var numverifyBusy by remember { mutableStateOf(false) }
    var numverifyError by remember { mutableStateOf<String?>(null) }

    var showTavilyDialog by remember { mutableStateOf(false) }
    var tavilyKeyInput by remember { mutableStateOf("") }
    var tavilyBusy by remember { mutableStateOf(false) }
    var tavilyError by remember { mutableStateOf<String?>(null) }

    // EXIF Inspector state
    var exifBusy by remember { mutableStateOf(false) }
    var exifResultTitle by remember { mutableStateOf<String?>(null) }
    var exifResultText by remember { mutableStateOf<String?>(null) }

    fun refresh() {
        val token = tokenStore.getToken() ?: run {
            error = "Connect this phone to Simmu first."
            return
        }
        loading = true
        error = null
        scope.launch {
            try {
                val fo = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getWajoFoStatus(token) }.getOrNull() }
                val tavily = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getTavilyStatus(token) }.getOrNull() }
                val osint = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getOsintStatus(token) }.getOrNull() }
                val cloud = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getCloudConnectorsStatus(token) }.getOrNull() }
                foStatus = fo
                tavilyConfigured = tavily
                osintStatus = osint
                if (cloud != null) cloudConnectors = cloud
                if (fo == null && tavily == null && osint == null && cloud == null) {
                    error = "Could not reach Homelab connectors."
                }
            } catch (e: Exception) {
                error = e.message ?: "Failed to load connectors."
            } finally {
                loading = false
            }
        }
    }

    val exifPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val token = tokenStore.getToken() ?: run {
            Toast.makeText(context, "Connect Simmu server first.", Toast.LENGTH_SHORT).show()
            return@rememberLauncherForActivityResult
        }
        exifBusy = true
        scope.launch {
            try {
                val filename = withContext(Dispatchers.IO) {
                    context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                        if (c.moveToFirst()) c.getString(0) else null
                    } ?: uri.lastPathSegment ?: "image.jpg"
                }
                val bytes = withContext(Dispatchers.IO) {
                    context.contentResolver.openInputStream(uri)?.use { input ->
                        val data = input.readBytes()
                        if (data.size > MAX_EXIF_BYTES) throw IllegalArgumentException("File exceeds 12 MB limit for EXIF inspection.")
                        data
                    } ?: throw IllegalStateException("Could not read selected file.")
                }
                val b64 = withContext(Dispatchers.Default) { Base64.encodeToString(bytes, Base64.NO_WRAP) }
                val report = withContext(Dispatchers.IO) { SimmuApiClient.runOsintExifLookup(token, filename, b64) }
                exifResultTitle = "EXIF · $filename"
                exifResultText = report.ifBlank { "No EXIF metadata returned." }
            } catch (e: Exception) {
                Toast.makeText(context, "EXIF lookup failed: ${e.message ?: "error"}", Toast.LENGTH_LONG).show()
            } finally {
                exifBusy = false
            }
        }
    }

    LaunchedEffect(Unit) { refresh() }

    // Cloud Connector guided API key dialog (live test & verify before saving)
    activeCloudConnector?.let { conn ->
        AlertDialog(
            onDismissRequest = { if (!cloudKeyBusy) activeCloudConnector = null },
            containerColor = SimmuColors.SurfaceElevated,
            title = {
                Text(
                    if (conn.configured) "Update ${conn.name}" else "Connect ${conn.name}",
                    color = SimmuColors.TextPrimary,
                    fontWeight = FontWeight.SemiBold
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (conn.setupSteps.isNotBlank()) {
                        Text(
                            conn.setupSteps,
                            color = SimmuColors.TextSecondary,
                            fontSize = 12.5.sp,
                            lineHeight = 18.sp
                        )
                    }
                    if (conn.models.isNotEmpty()) {
                        Text(
                            "Unlocks: ${conn.models.joinToString(", ")}",
                            color = SimmuColors.TextMuted,
                            fontSize = 11.sp,
                            lineHeight = 15.sp
                        )
                    }
                    OutlinedTextField(
                        value = cloudKeyInput,
                        onValueChange = { cloudKeyInput = it; cloudKeyError = null },
                        label = { Text(conn.keyHint.ifBlank { "Paste API key" }) },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    cloudKeyError?.let { err ->
                        Text(err, color = SimmuColors.Danger, fontSize = 12.sp)
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = !cloudKeyBusy && cloudKeyInput.trim().length >= 8,
                    onClick = {
                        val tok = tokenStore.getToken() ?: return@Button
                        cloudKeyBusy = true
                        cloudKeyError = null
                        scope.launch {
                            try {
                                val detail = withContext(Dispatchers.IO) {
                                    SimmuApiClient.saveCloudConnectorKey(tok, conn.id, cloudKeyInput.trim())
                                }
                                cloudKeyInput = ""
                                activeCloudConnector = null
                                Toast.makeText(context, detail, Toast.LENGTH_LONG).show()
                                refresh()
                            } catch (e: Exception) {
                                cloudKeyError = e.message ?: "Could not verify ${conn.name} API key."
                            } finally {
                                cloudKeyBusy = false
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text(if (cloudKeyBusy) "Verifying…" else "Test & Save", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(enabled = !cloudKeyBusy, onClick = { activeCloudConnector = null }) {
                    Text("Cancel", color = SimmuColors.TextSecondary)
                }
            }
        )
    }

    // NumVerify guided API key dialog
    if (showNumverifyDialog) {
        AlertDialog(
            onDismissRequest = { if (!numverifyBusy) showNumverifyDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Connect NumVerify", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "How to get a free API key:\n1. Sign up at numverify.com (free plan)\n2. Copy your API Access Key from the dashboard\n3. Paste it below — Simmu will test it before saving.",
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.5.sp,
                        lineHeight = 18.sp
                    )
                    OutlinedTextField(
                        value = numverifyKeyInput,
                        onValueChange = { numverifyKeyInput = it; numverifyError = null },
                        label = { Text("Paste NumVerify API key") },
                        singleLine = true,
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth()
                    )
                    numverifyError?.let { err ->
                        Text(err, color = SimmuColors.Danger, fontSize = 12.sp)
                    }
                }
            },
            confirmButton = {
                Button(
                    enabled = !numverifyBusy && numverifyKeyInput.trim().length >= 8,
                    onClick = {
                        val tok = tokenStore.getToken() ?: return@Button
                        numverifyBusy = true
                        numverifyError = null
                        scope.launch {
                            try {
                                val verified = withContext(Dispatchers.IO) {
                                    SimmuApiClient.saveNumverifyKey(tok, numverifyKeyInput.trim())
                                }
                                if (!verified) {
                                    numverifyError = "Key could not be verified. Please double-check and try again."
                                } else {
                                    numverifyKeyInput = ""
                                    showNumverifyDialog = false
                                    Toast.makeText(context, "NumVerify verified & connected!", Toast.LENGTH_LONG).show()
                                    refresh()
                                }
                            } catch (e: Exception) {
                                numverifyError = e.message ?: "Could not verify NumVerify key."
                            } finally {
                                numverifyBusy = false
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text(if (numverifyBusy) "Testing…" else "Test & Save", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(enabled = !numverifyBusy, onClick = { showNumverifyDialog = false }) {
                    Text("Cancel", color = SimmuColors.TextSecondary)
                }
            }
        )
    }

    // Tavily guided API key dialog
    if (showTavilyDialog) {
        AlertDialog(
            onDismissRequest = { if (!tavilyBusy) showTavilyDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Connect Tavily Search", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "How to get an API key:\n1. Sign in at app.tavily.com\n2. Copy your API key (starts with tvly-)\n3. Paste it below — Simmu will test it before saving.",
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.5.sp,
                        lineHeight = 18.sp
                    )
                    OutlinedTextField(
                        value = tavilyKeyInput,
                        onValueChange = { tavilyKeyInput = it; tavilyError = null },
                        label = { Text("Paste Tavily API key (tvly-...)") },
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
                                refresh()
                            } catch (e: Exception) {
                                tavilyError = e.message ?: "Could not verify Tavily key."
                            } finally {
                                tavilyBusy = false
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text(if (tavilyBusy) "Testing…" else "Test & Save", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(enabled = !tavilyBusy, onClick = { showTavilyDialog = false }) {
                    Text("Cancel", color = SimmuColors.TextSecondary)
                }
            }
        )
    }

    // EXIF Result Dialog
    if (exifResultText != null) {
        AlertDialog(
            onDismissRequest = { exifResultText = null; exifResultTitle = null },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text(exifResultTitle ?: "EXIF Metadata", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 16.sp) },
            text = {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 360.dp)
                        .verticalScroll(rememberScrollState())
                ) {
                    Text(
                        exifResultText.orEmpty(),
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace,
                        lineHeight = 17.sp
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = { exifResultText = null; exifResultTitle = null },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) { Text("Done", fontWeight = FontWeight.SemiBold) }
            },
            dismissButton = {
                TextButton(onClick = {
                    val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                    cb.setPrimaryClip(ClipData.newPlainText(exifResultTitle ?: "EXIF", exifResultText.orEmpty()))
                    Toast.makeText(context, "EXIF report copied", Toast.LENGTH_SHORT).show()
                }) {
                    Icon(Icons.Rounded.ContentCopy, contentDescription = null, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("Copy")
                }
            }
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        contentPadding = PaddingValues(vertical = 8.dp)
    ) {
        item {
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Extension, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(22.dp))
                    Spacer(Modifier.width(8.dp))
                    Column {
                        Text("Connectors & Plugins", color = SimmuColors.TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                        Text("Manage Homelab integrations & OSINT tools", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                    }
                }
                IconButton(onClick = { refresh() }, enabled = !loading) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "Refresh", tint = SimmuColors.TextPrimary)
                }
            }
        }

        if (loading) {
            item { CircularProgressIndicator(color = SimmuColors.Accent, modifier = Modifier.size(24.dp), strokeWidth = 2.dp) }
        }
        error?.let { msg ->
            item { StatusBanner(msg, SimmuColors.Danger) }
        }

        // 1. Wajo Fo (MCP) — protected status card (no accidental disable toggle)
        item {
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Rounded.AutoAwesome, contentDescription = null, tint = SimmuColors.AccentViolet, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Column {
                            Text("Wajo Fo (MCP)", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                            Text(
                                when {
                                    foStatus?.connected == true -> "${foStatus?.toolCount ?: 0} tools active · Away call routing & inbox"
                                    foStatus != null -> "Not connected"
                                    else -> "Checking status…"
                                },
                                color = SimmuColors.TextSecondary,
                                fontSize = 12.sp
                            )
                        }
                    }
                    StatusPill(
                        text = if (foStatus?.connected == true) "Connected" else "Offline",
                        color = if (foStatus?.connected == true) SimmuColors.Success else SimmuColors.TextMuted
                    )
                }
                if (foStatus?.connected == false) {
                    OutlinedButton(
                        onClick = {
                            val tok = tokenStore.getToken() ?: return@OutlinedButton
                            scope.launch {
                                runCatching {
                                    val url = withContext(Dispatchers.IO) { SimmuApiClient.getWajoFoAuthUrl(tok) }
                                    if (url.isNotBlank()) {
                                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                                    }
                                }.onFailure {
                                    Toast.makeText(context, "Could not open Wajo sign-in: ${it.message}", Toast.LENGTH_LONG).show()
                                }
                            }
                        },
                        shape = RoundedCornerShape(50)
                    ) {
                        Text("Reconnect Wajo Fo", fontSize = 12.sp)
                    }
                }
            }
        }

        // 2. Web Search (Tavily)
        item {
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Rounded.Search, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Column {
                            Text("Tavily Web Search", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                            Text(
                                if (tavilyConfigured == true) "Active · live web search enabled" else "Not configured yet",
                                color = SimmuColors.TextSecondary,
                                fontSize = 12.sp
                            )
                        }
                    }
                    if (tavilyConfigured == true) {
                        StatusPill("Connected", SimmuColors.Success)
                    } else if (tavilyConfigured == false) {
                        Button(
                            onClick = { tavilyError = null; showTavilyDialog = true },
                            colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                            shape = RoundedCornerShape(50),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                        ) {
                            Text("Connect", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
        }

        // 2b. Cloud AI, Voice, Search & Geocoding Connectors (Zero Local Downloads)
        if (cloudConnectors.isNotEmpty()) {
            item {
                SimmuCard {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                            Icon(Icons.Rounded.Cloud, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(20.dp))
                            Spacer(Modifier.width(10.dp))
                            Column {
                                Text("Cloud AI & API Connectors", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                                Text("Cloud-only models & APIs · live key verification", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                            }
                        }
                        val activeCloudCount = cloudConnectors.count { it.configured }
                        StatusPill("$activeCloudCount/${cloudConnectors.size} active", if (activeCloudCount > 0) SimmuColors.Success else SimmuColors.TextMuted)
                    }

                    cloudConnectors.forEach { conn ->
                        HorizontalDivider(color = SimmuColors.Border)
                        Row(
                            Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(Modifier.weight(1f)) {
                                Text(conn.name, color = SimmuColors.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                                if (conn.description.isNotBlank()) {
                                    Text(conn.description, color = SimmuColors.TextSecondary, fontSize = 11.5.sp, lineHeight = 16.sp)
                                }
                                if (conn.models.isNotEmpty()) {
                                    Text(
                                        conn.models.take(4).joinToString(" · ") + if (conn.models.size > 4) " +${conn.models.size - 4} more" else "",
                                        color = SimmuColors.TextMuted,
                                        fontSize = 10.5.sp,
                                        lineHeight = 14.sp
                                    )
                                }
                            }
                            Spacer(Modifier.width(8.dp))
                            when {
                                !conn.needsKey -> {
                                    StatusPill("Built-in", SimmuColors.Success)
                                }
                                conn.configured -> {
                                    Column(horizontalAlignment = Alignment.End) {
                                        StatusPill("Connected", SimmuColors.Success)
                                        TextButton(
                                            onClick = {
                                                cloudKeyInput = ""
                                                cloudKeyError = null
                                                activeCloudConnector = conn
                                            },
                                            contentPadding = PaddingValues(horizontal = 6.dp, vertical = 0.dp)
                                        ) {
                                            Text("Update Key", color = SimmuColors.TextSecondary, fontSize = 11.sp)
                                        }
                                    }
                                }
                                else -> {
                                    Button(
                                        onClick = {
                                            cloudKeyInput = ""
                                            cloudKeyError = null
                                            activeCloudConnector = conn
                                        },
                                        colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                                        shape = RoundedCornerShape(50),
                                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                                    ) {
                                        Text("Add Key", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        // 3. OSINT Tools & NumVerify + EXIF Inspector
        item {
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.ImageSearch, contentDescription = null, tint = SimmuColors.AccentCoral, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Column {
                            Text("OSINT Tools", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                            Text("Homelab lookup & metadata analysis", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                        }
                    }
                    val activeCount = osintStatus?.tools?.count { it.available } ?: 0
                    if (osintStatus != null) {
                        StatusPill("$activeCount ready", if (activeCount > 0) SimmuColors.Success else SimmuColors.TextMuted)
                    }
                }

                val tools = osintStatus?.tools.orEmpty()
                if (tools.isNotEmpty()) {
                    HorizontalDivider(color = SimmuColors.Border)
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        tools.forEach { tool ->
                            Row(
                                Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(tool.name, color = SimmuColors.TextPrimary, fontSize = 13.5.sp, fontWeight = FontWeight.Medium)
                                    if (tool.detail.isNotBlank()) {
                                        Text(tool.detail, color = SimmuColors.TextMuted, fontSize = 11.sp)
                                    }
                                }
                                StatusPill(
                                    text = if (tool.available) "Ready" else "Optional",
                                    color = if (tool.available) SimmuColors.Success else SimmuColors.TextMuted
                                )
                            }
                        }
                    }
                }

                HorizontalDivider(color = SimmuColors.Border)

                // NumVerify API key setup (dialog only; once configured, shows only Connected pill)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Rounded.Key, contentDescription = null, tint = SimmuColors.TextSecondary, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text("NumVerify (Phone OSINT)", color = SimmuColors.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                            Text(
                                if (osintStatus?.numverifyConfigured == true) "API key verified on Homelab"
                                else "Optional carrier & line-type lookup",
                                color = SimmuColors.TextSecondary,
                                fontSize = 11.5.sp
                            )
                        }
                    }
                    if (osintStatus?.numverifyConfigured == true) {
                        StatusPill("Connected", SimmuColors.Success)
                    } else {
                        Button(
                            onClick = { numverifyError = null; showNumverifyDialog = true },
                            colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                            shape = RoundedCornerShape(50),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                        ) {
                            Text("Add Key", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }

                HorizontalDivider(color = SimmuColors.Border)

                // EXIF Inspector action
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("EXIF Metadata Inspector", color = SimmuColors.TextPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                        Text("Pick an image or file to inspect EXIF via Homelab", color = SimmuColors.TextSecondary, fontSize = 11.5.sp)
                    }
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(
                        enabled = !exifBusy,
                        onClick = { exifPicker.launch(arrayOf("image/*", "*/*")) },
                        shape = RoundedCornerShape(50),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        if (exifBusy) {
                            CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = SimmuColors.Accent)
                            Spacer(Modifier.width(6.dp))
                            Text("Scanning…", fontSize = 12.sp)
                        } else {
                            Text("Pick File", fontSize = 12.sp)
                        }
                    }
                }
            }
        }
    }
}
