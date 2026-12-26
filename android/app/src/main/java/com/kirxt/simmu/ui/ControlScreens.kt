package com.kirxt.simmu.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Devices
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.UploadFile
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.data.SimmuApproval
import com.kirxt.simmu.data.SimmuDevice
import com.kirxt.simmu.data.SimmuPermissionsResult
import com.kirxt.simmu.security.RiskPolicyStore
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.security.VaultCryptoStore
import com.kirxt.simmu.security.VaultEntry
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun DevicesScreen(tokenStore: TokenStore) {
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var executionMode by remember { mutableStateOf("") }
    val devices = remember { mutableStateListOf<SimmuDevice>() }

    fun refresh() {
        val token = tokenStore.getToken() ?: run {
            error = "Connect this phone to Simmu first."
            return
        }
        loading = true
        error = null
        scope.launch {
            try {
                val res = withContext(Dispatchers.IO) { SimmuApiClient.getDevices(token) }
                devices.clear()
                devices.addAll(res.devices)
                executionMode = res.executionMode
            } catch (e: Exception) {
                error = e.message ?: "Could not load enrolled devices."
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(Unit) { refresh() }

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
                Column {
                    Text("Connected Devices", color = SimmuColors.TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                    if (executionMode.isNotBlank()) {
                        Text("Backend mode: $executionMode", color = SimmuColors.TextSecondary, fontSize = 12.sp)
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
        if (!loading && devices.isEmpty() && error == null) {
            item { StatusBanner("No enrolled SDCP devices returned yet.", SimmuColors.TextSecondary) }
        }
        items(devices) { d ->
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Devices, contentDescription = null, tint = SimmuColors.TextSecondary, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(10.dp))
                        Column {
                            Text(d.name, color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                            Text("${d.platform} · ${d.agentVersion}", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                        }
                    }
                    StatusPill(
                        text = d.status,
                        color = if (d.status.equals("online", true)) SimmuColors.Success else SimmuColors.TextMuted
                    )
                }
                Text("Trust: ${d.trustMode} · ID: ${d.deviceId.take(12)}…", color = SimmuColors.TextMuted, fontSize = 11.sp)
            }
        }
    }
}

@Composable
fun PermissionsApprovalsScreen(tokenStore: TokenStore) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var perms by remember { mutableStateOf<SimmuPermissionsResult?>(null) }
    var activeLevel by remember { mutableStateOf(2) }
    var savingLevel by remember { mutableStateOf(false) }
    val approvals = remember { mutableStateListOf<SimmuApproval>() }
    var riskPolicy by remember { mutableStateOf(RiskPolicyStore.load(context)) }

    fun updateRisk(newPolicy: com.kirxt.simmu.security.SmartRiskPolicy) {
        riskPolicy = newPolicy
        RiskPolicyStore.save(context, newPolicy)
    }

    fun selectPermissionLevel(level: Int) {
        val token = tokenStore.getToken() ?: return
        savingLevel = true
        scope.launch {
            val ok = withContext(Dispatchers.IO) {
                runCatching { SimmuApiClient.setPermissionLevel(token, level) }.getOrDefault(false)
            }
            if (ok) {
                activeLevel = level
                Toast.makeText(context, "Permission mode set to Level $level", Toast.LENGTH_SHORT).show()
            } else {
                Toast.makeText(context, "Could not update permission level", Toast.LENGTH_SHORT).show()
            }
            savingLevel = false
        }
    }

    fun refresh() {
        val token = tokenStore.getToken() ?: run {
            error = "Connect this phone to Simmu first."
            return
        }
        loading = true
        error = null
        scope.launch {
            try {
                val p = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getPermissions(token) }.getOrNull() }
                val lvl = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getPermissionLevel(token) }.getOrDefault(activeLevel) }
                val a = withContext(Dispatchers.IO) { SimmuApiClient.getApprovals(token) }
                perms = p
                activeLevel = lvl
                approvals.clear()
                approvals.addAll(a)
            } catch (e: Exception) {
                error = e.message ?: "Could not fetch permissions or approvals."
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(Unit) { refresh() }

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
                Text("Permissions & Approvals", color = SimmuColors.TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                IconButton(onClick = { refresh() }, enabled = !loading) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "Refresh", tint = SimmuColors.TextPrimary)
                }
            }
        }
        item {
            SimmuCard {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("4-Level Permission Mode", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                        Surface(
                            color = if (activeLevel == 4) Color(0xFF7F1D1D) else Color(0xFF1E3A5F),
                            shape = RoundedCornerShape(50)
                        ) {
                            Text(
                                text = "Level $activeLevel Active",
                                color = Color.White,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                            )
                        }
                    }
                    val modes = listOf(
                        Triple(1, "1 · Restricted", "No automation; every tool call requires approval."),
                        Triple(2, "2 · Normal (1-Tap Process)", "1-Tap Approve authorizes the entire multi-step process."),
                        Triple(3, "3 · Free (No Shell/Admin)", "Auto-runs everything except shell, sudo, PowerShell & restarts."),
                        Triple(4, "4 · God Mode (Full Control)", "Full autonomy across Kirat's devices without confirmation.")
                    )
                    modes.forEach { (lvl, label, desc) ->
                        val selected = activeLevel == lvl
                        Surface(
                            color = if (selected) Color(0xFF131C2B) else Color(0xFF0A0C10),
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(
                                1.dp,
                                if (selected) (if (lvl == 4) Color(0xFFEF4444) else Color(0xFF60A5FA)) else Color(0xFF1F2937)
                            ),
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable(enabled = !savingLevel) { selectPermissionLevel(lvl) }
                        ) {
                            Column(Modifier.padding(12.dp)) {
                                Text(
                                    label,
                                    color = if (selected) Color.White else SimmuColors.TextPrimary,
                                    fontSize = 14.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(desc, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }
        item {
            SimmuCard {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Tier 1 · Auto-Execute (Safe & Routine)", color = SimmuColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "Open apps, volume, flashlight, status checks, Docker/PC reads, and safe temp/cache cleanup without nagging.",
                                color = SimmuColors.TextSecondary, fontSize = 12.sp, modifier = Modifier.weight(1f).padding(end = 12.dp)
                            )
                            SimmuSwitch(
                                checked = riskPolicy.tier1AutoExecute,
                                onCheckedChange = { updateRisk(riskPolicy.copy(tier1AutoExecute = it)) }
                            )
                        }
                    }
                    HorizontalDivider(thickness = SimmuColors.DividerWidth, color = SimmuColors.BorderSubtle)
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Tier 2 · Impact Preview & 1-Tap Approval", color = SimmuColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "Admin/sudo tasks, deleting Windows.old or old drivers, direct calls & SMS. Simmu explains the impact first — approve right in-app.",
                                color = SimmuColors.TextSecondary, fontSize = 12.sp, modifier = Modifier.weight(1f).padding(end = 12.dp)
                            )
                            SimmuSwitch(
                                checked = riskPolicy.tier2ImpactApproval,
                                onCheckedChange = { updateRisk(riskPolicy.copy(tier2ImpactApproval = it)) }
                            )
                        }
                    }
                    HorizontalDivider(thickness = SimmuColors.DividerWidth, color = SimmuColors.BorderSubtle)
                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text("Tier 3 · Hard Guard (Destructive / Irreversible)", color = SimmuColors.TextPrimary, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "Blocks wiping C:\\, deleting active OS/system folders, rm -rf /, or exposing Vault passwords.",
                                color = SimmuColors.TextSecondary, fontSize = 12.sp, modifier = Modifier.weight(1f).padding(end = 12.dp)
                            )
                            SimmuSwitch(
                                checked = riskPolicy.tier3HardGuard,
                                onCheckedChange = { updateRisk(riskPolicy.copy(tier3HardGuard = it)) }
                            )
                        }
                    }
                }
            }
        }
        if (loading) {
            item { CircularProgressIndicator(color = SimmuColors.Accent, modifier = Modifier.size(24.dp), strokeWidth = 2.dp) }
        }
        error?.let { item { StatusBanner(it, SimmuColors.Danger) } }

        perms?.let { state ->
            item {
                SimmuCard {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Rounded.Shield, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(20.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("Live Homelab Policy", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        StatusPill(
                            text = if (state.safeMode) "Safe Mode ON" else "Safe Mode OFF",
                            color = if (state.safeMode) SimmuColors.Warning else SimmuColors.Success
                        )
                        StatusPill(
                            text = if (state.lockdown) "LOCKDOWN" else "Normal",
                            color = if (state.lockdown) SimmuColors.Danger else SimmuColors.Success
                        )
                    }
                    Text("Enforcement: ${state.rawSummary}", color = SimmuColors.TextSecondary, fontSize = 12.sp)
                    if (state.capabilities.isNotEmpty()) {
                        Spacer(Modifier.height(4.dp))
                        state.capabilities.take(10).forEach { (id, enabled) ->
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                Text(id, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                                Text(if (enabled) "Enabled" else "Off", color = if (enabled) SimmuColors.Success else SimmuColors.TextMuted, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }

        item {
            Text("Pending & Recent Approvals", color = SimmuColors.TextPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
        }
        if (!loading && approvals.isEmpty()) {
            item { StatusBanner("No pending approvals in queue.", SimmuColors.TextSecondary) }
        }
        items(approvals) { item ->
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(item.actionType, color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
                    StatusPill(item.status, if (item.status == "pending") SimmuColors.Warning else SimmuColors.TextMuted)
                }
                Text(item.summary, color = SimmuColors.TextSecondary, fontSize = 13.sp)
                Text("Source: ${item.source} · Requester: ${item.requester}", color = SimmuColors.TextMuted, fontSize = 11.sp)
                if (item.status.equals("pending", true) && item.source == "simmu") {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = {
                                val token = tokenStore.getToken() ?: return@Button
                                scope.launch {
                                    val msg = withContext(Dispatchers.IO) {
                                        runCatching { SimmuApiClient.decideApproval(token, item.id, "approved") }
                                            .getOrElse { it.message ?: "Approval failed" }
                                    }
                                    Toast.makeText(context, msg, Toast.LENGTH_LONG).show()
                                    refresh()
                                }
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Success, contentColor = Color.Black),
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                        ) {
                            Icon(Icons.Rounded.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("Approve", fontSize = 12.sp)
                        }
                        OutlinedButton(
                            onClick = {
                                val token = tokenStore.getToken() ?: return@OutlinedButton
                                scope.launch {
                                    val msg = withContext(Dispatchers.IO) {
                                        runCatching { SimmuApiClient.decideApproval(token, item.id, "rejected") }
                                            .getOrElse { it.message ?: "Rejection failed" }
                                    }
                                    Toast.makeText(context, msg, Toast.LENGTH_LONG).show()
                                    refresh()
                                }
                            },
                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                        ) {
                            Icon(Icons.Rounded.Close, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(Modifier.width(4.dp))
                            Text("Deny", fontSize = 12.sp)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun VaultScreen(tokenStore: TokenStore) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val km = remember(context) { context.getSystemService(android.app.KeyguardManager::class.java) }
    val deviceSecure = km?.isDeviceSecure == true
    var vaultUnlocked by remember { mutableStateOf(!deviceSecure) }
    var authPromptedOnce by remember { mutableStateOf(false) }
    val unlockLauncher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        if (res.resultCode == android.app.Activity.RESULT_OK) {
            vaultUnlocked = true
        }
    }
    fun promptDeviceUnlock() {
        @Suppress("DEPRECATION")
        val intent = km?.createConfirmDeviceCredentialIntent(
            "Unlock Simmu Vault",
            "Use your fingerprint, face, or Galaxy S24 screen lock to access saved passwords."
        )
        if (intent != null) {
            unlockLauncher.launch(intent)
        } else {
            vaultUnlocked = true
        }
    }
    LaunchedEffect(deviceSecure) {
        if (deviceSecure && !vaultUnlocked && !authPromptedOnce) {
            authPromptedOnce = true
            promptDeviceUnlock()
        }
    }
    if (!vaultUnlocked) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Icon(Icons.Rounded.Lock, contentDescription = null, tint = SimmuColors.Accent, modifier = Modifier.size(52.dp))
            Spacer(Modifier.height(14.dp))
            Text("Simmu Vault is Locked", color = SimmuColors.TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Text(
                "Verify with your Galaxy S24 fingerprint or screen lock to view, copy, or import passwords.",
                color = SimmuColors.TextSecondary,
                fontSize = 13.sp,
                lineHeight = 19.sp
            )
            Spacer(Modifier.height(20.dp))
            Button(
                onClick = { promptDeviceUnlock() },
                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                shape = RoundedCornerShape(50)
            ) {
                Icon(Icons.Rounded.Lock, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(8.dp))
                Text("Unlock with Fingerprint / PIN", fontWeight = FontWeight.SemiBold)
            }
        }
        return
    }

    val entries = remember { mutableStateListOf<VaultEntry>() }
    var statusMsg by remember { mutableStateOf("AES-256-GCM encrypted on this Galaxy S24") }
    var showAddDialog by remember { mutableStateOf(false) }
    var revealedId by remember { mutableStateOf<String?>(null) }

    fun loadVault() {
        scope.launch {
            val local = withContext(Dispatchers.IO) {
                VaultCryptoStore.loadEncryptedCache(context).mapNotNull { VaultCryptoStore.decrypt(it) }
            }
            entries.clear()
            entries.addAll(local)
            val token = tokenStore.getToken()
            if (!token.isNullOrBlank()) {
                val remote = withContext(Dispatchers.IO) { runCatching { SimmuApiClient.getVaultRecords(token) }.getOrNull() }
                if (remote != null && remote.isNotEmpty()) {
                    val merged = (VaultCryptoStore.loadEncryptedCache(context) + remote).associateBy { it.recordId }.values.toList()
                    withContext(Dispatchers.IO) { VaultCryptoStore.saveEncryptedCache(context, merged) }
                    val decrypted = withContext(Dispatchers.IO) { merged.mapNotNull { VaultCryptoStore.decrypt(it) } }
                    entries.clear()
                    entries.addAll(decrypted)
                    statusMsg = "Synced ${decrypted.size} encrypted records (ciphertext-only on homelab)"
                }
            }
        }
    }

    fun persistEntries(newItems: List<VaultEntry>) {
        scope.launch {
            val encryptedList = withContext(Dispatchers.IO) {
                val existing = VaultCryptoStore.loadEncryptedCache(context).associateBy { it.recordId }.toMutableMap()
                val added = newItems.map { VaultCryptoStore.encrypt(it) }
                added.forEach { existing[it.recordId] = it }
                VaultCryptoStore.saveEncryptedCache(context, existing.values.toList())
                added
            }
            val token = tokenStore.getToken()
            var synced = 0
            if (!token.isNullOrBlank()) {
                withContext(Dispatchers.IO) {
                    encryptedList.forEach { rec ->
                        if (runCatching { SimmuApiClient.saveVaultRecord(token, rec) }.isSuccess) synced++
                    }
                }
            }
            loadVault()
            statusMsg = "Saved ${newItems.size} encrypted item(s) locally" + if (synced > 0) " & synced $synced to homelab" else ""
        }
    }

    val csvPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            scope.launch {
                val imported = withContext(Dispatchers.IO) {
                    runCatching {
                        context.contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }
                            ?.let { VaultCryptoStore.parsePasswordCsv(it) } ?: emptyList()
                    }.getOrDefault(emptyList())
                }
                if (imported.isEmpty()) {
                    Toast.makeText(context, "No valid password rows found in CSV.", Toast.LENGTH_LONG).show()
                } else {
                    persistEntries(imported)
                    Toast.makeText(context, "Imported ${imported.size} credentials securely.", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    LaunchedEffect(Unit) { loadVault() }

    if (showAddDialog) {
        var title by remember { mutableStateOf("") }
        var username by remember { mutableStateOf("") }
        var password by remember { mutableStateOf("") }
        var url by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showAddDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = { Text("Add Vault Credential", color = SimmuColors.TextPrimary) },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Site / Label") }, singleLine = true)
                    OutlinedTextField(value = username, onValueChange = { username = it }, label = { Text("Username / Email") }, singleLine = true)
                    OutlinedTextField(
                        value = password, onValueChange = { password = it }, label = { Text("Password") },
                        singleLine = true, visualTransformation = PasswordVisualTransformation()
                    )
                    OutlinedTextField(value = url, onValueChange = { url = it }, label = { Text("URL (optional)") }, singleLine = true)
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (title.isNotBlank() && password.isNotBlank()) {
                            persistEntries(listOf(VaultEntry(title = title.trim(), url = url.trim(), username = username.trim(), password = password)))
                            showAddDialog = false
                        }
                    },
                    enabled = title.isNotBlank() && password.isNotBlank()
                ) { Text("Encrypt & Save") }
            },
            dismissButton = { TextButton(onClick = { showAddDialog = false }) { Text("Cancel") } }
        )
    }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        contentPadding = PaddingValues(vertical = 8.dp)
    ) {
        item {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Rounded.Lock, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("Secure Vault", color = SimmuColors.TextPrimary, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                }
                Text(statusMsg, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = { showAddDialog = true }, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        Text("Add")
                    }
                    OutlinedButton(onClick = { csvPicker.launch(arrayOf("text/csv", "text/comma-separated-values", "text/plain", "*/*")) }, modifier = Modifier.weight(1f)) {
                        Icon(Icons.Rounded.UploadFile, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        Text("Import CSV")
                    }
                }
            }
        }
        if (entries.isEmpty()) {
            item { StatusBanner("Vault is empty. Add a credential or import a Chrome/Bitwarden CSV.", SimmuColors.TextSecondary) }
        }
        items(entries) { entry ->
            val isRevealed = revealedId == entry.id
            SimmuCard {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(entry.title, color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)
                        if (entry.username.isNotBlank()) {
                            Text(entry.username, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                        }
                        Text(
                            if (isRevealed) entry.password else "••••••••••••",
                            color = if (isRevealed) SimmuColors.Accent else SimmuColors.TextMuted,
                            fontSize = 13.sp
                        )
                    }
                    Row {
                        IconButton(onClick = { revealedId = if (isRevealed) null else entry.id }) {
                            Icon(
                                if (isRevealed) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility,
                                contentDescription = "Toggle password",
                                tint = SimmuColors.TextSecondary
                            )
                        }
                        IconButton(onClick = {
                            val cb = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                            cb.setPrimaryClip(ClipData.newPlainText(entry.title, entry.password))
                            Toast.makeText(context, "Password copied", Toast.LENGTH_SHORT).show()
                        }) {
                            Icon(Icons.Rounded.ContentCopy, contentDescription = "Copy password", tint = SimmuColors.TextPrimary)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun SimmuCard(content: @Composable () -> Unit) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
        border = BorderStroke(1.dp, SimmuColors.Border),
        shape = RoundedCornerShape(18.dp)
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            content()
        }
    }
}

@Composable
fun StatusPill(text: String, color: Color) {
    Surface(
        shape = RoundedCornerShape(50),
        color = color.copy(alpha = 0.16f),
        border = BorderStroke(1.dp, color.copy(alpha = 0.45f))
    ) {
        Text(
            text = text,
            color = color,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
        )
    }
}

@Composable
fun StatusBanner(message: String, color: Color) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        color = SimmuColors.SurfaceElevated,
        border = BorderStroke(1.dp, color.copy(alpha = 0.35f))
    ) {
        Text(message, color = color, fontSize = 13.sp, modifier = Modifier.padding(14.dp))
    }
}
