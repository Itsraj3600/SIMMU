package com.kirxt.simmu.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.IntegrationModule
import com.kirxt.simmu.data.IntegrationTestResult
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val INTEGRATION_CATEGORIES = listOf(
    "All",
    "Productivity",
    "Storage & Docs",
    "Web & Code",
    "Utilities",
    "AI & Memory",
    "Device & Infra"
)

@Composable
fun IntegrationsManagerScreen(
    tokenStore: TokenStore,
    offlineEnabled: Boolean,
    modifier: Modifier = Modifier
) {
    val apiClient = remember { SimmuApiClient() }
    val token = remember { tokenStore.getToken().orEmpty() }
    Surface(
        color = Color(0xFF0A0B0E),
        modifier = modifier.fillMaxSize()
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(horizontal = 16.dp, vertical = 12.dp)
        ) {
            IntegrationsManagerSection(
                apiClient = apiClient,
                token = token,
                offlineEnabled = offlineEnabled,
                modifier = Modifier.fillMaxSize()
            )
        }
    }
}

@Composable
fun IntegrationsManagerSection(
    apiClient: SimmuApiClient,
    token: String,
    offlineEnabled: Boolean,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
    var modules by remember { mutableStateOf<List<IntegrationModule>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var selectedCategory by remember { mutableStateOf("All") }
    var searchQuery by remember { mutableStateOf("") }
    var testResults by remember { mutableStateOf<Map<String, IntegrationTestResult>>(emptyMap()) }
    var configDialogModule by remember { mutableStateOf<IntegrationModule?>(null) }

    fun refresh() {
        if (offlineEnabled || token.isBlank()) return
        scope.launch {
            loading = true
            errorMsg = null
            try {
                modules = withContext(Dispatchers.IO) { apiClient.getIntegrations(token) }
            } catch (t: Throwable) {
                errorMsg = t.message ?: "Failed to load integrations"
            } finally {
                loading = false
            }
        }
    }

    LaunchedEffect(token, offlineEnabled) {
        refresh()
    }

    val filtered = remember(modules, selectedCategory, searchQuery) {
        modules.filter { mod ->
            (selectedCategory == "All" || mod.category.equals(selectedCategory, ignoreCase = true)) &&
                (searchQuery.isBlank() ||
                    mod.name.contains(searchQuery, ignoreCase = true) ||
                    mod.description.contains(searchQuery, ignoreCase = true) ||
                    mod.id.contains(searchQuery, ignoreCase = true))
        }
    }

    Column(modifier = modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(
                text = "MCP Integrations (${modules.size}/26)",
                color = Color.White,
                fontSize = 18.sp,
                fontWeight = FontWeight.SemiBold
            )
            IconButton(onClick = { refresh() }, enabled = !loading && !offlineEnabled) {
                Icon(Icons.Rounded.Refresh, contentDescription = "Refresh", tint = Color(0xFF93C5FD))
            }
        }

        if (offlineEnabled) {
            Surface(
                color = Color(0xFF1F1616),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp)
            ) {
                Row(
                    modifier = Modifier.padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Rounded.Lock, contentDescription = null, tint = Color(0xFFFCA5A5), modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        "Isolated in Offline Mode — all network MCP modules are locked until Offline Mode is turned OFF.",
                        color = Color(0xFFFECACA),
                        fontSize = 12.sp
                    )
                }
            }
        }

        OutlinedTextField(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = { Text("Search 26 zero-cost integrations...", fontSize = 13.sp) },
            leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp)
        )

        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)
        ) {
            items(INTEGRATION_CATEGORIES) { cat ->
                FilterChip(
                    selected = selectedCategory == cat,
                    onClick = { selectedCategory = cat },
                    label = { Text(cat, fontSize = 12.sp) }
                )
            }
        }

        if (errorMsg != null) {
            Text(errorMsg!!, color = Color(0xFFF87171), fontSize = 12.sp, modifier = Modifier.padding(vertical = 4.dp))
        }

        if (loading && modules.isEmpty()) {
            Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(strokeWidth = 2.dp)
            }
        } else {
            LazyColumn(
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.fillMaxWidth().heightIn(max = 520.dp)
            ) {
                items(filtered, key = { it.id }) { mod ->
                    val lockedOffline = offlineEnabled && mod.requiresNetwork
                    val testRes = testResults[mod.id]
                    Surface(
                        color = Color(0xFF141519),
                        shape = RoundedCornerShape(14.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(Modifier.padding(14.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text(mod.name, color = Color.White, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                                    Text(
                                        "${mod.category} • ${mod.tier.uppercase()} • ${mod.status}",
                                        color = Color(0xFF9CA3AF),
                                        fontSize = 11.sp
                                    )
                                }
                                Switch(
                                    checked = mod.enabled && !lockedOffline,
                                    enabled = !lockedOffline,
                                    onCheckedChange = { newVal ->
                                        scope.launch {
                                            try {
                                                withContext(Dispatchers.IO) {
                                                    apiClient.toggleIntegration(token, mod.id, newVal)
                                                }
                                                modules = modules.map { if (it.id == mod.id) it.copy(enabled = newVal) else it }
                                            } catch (_: Throwable) {
                                            }
                                        }
                                    }
                                )
                            }
                            Spacer(Modifier.height(4.dp))
                            Text(mod.description, color = Color(0xFFD1D5DB), fontSize = 12.sp)
                            if (lockedOffline) {
                                Text(
                                    "Isolated in Offline Mode",
                                    color = Color(0xFFFCA5A5),
                                    fontSize = 11.sp,
                                    modifier = Modifier.padding(top = 4.dp)
                                )
                            }
                            Spacer(Modifier.height(8.dp))
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                OutlinedButton(
                                    enabled = !lockedOffline,
                                    onClick = {
                                        scope.launch {
                                            try {
                                                val res = withContext(Dispatchers.IO) {
                                                    apiClient.testIntegration(token, mod.id)
                                                }
                                                testResults = testResults + (mod.id to res)
                                            } catch (t: Throwable) {
                                                testResults = testResults + (
                                                    mod.id to IntegrationTestResult(false, mod.id, 0, t.message ?: "Error")
                                                    )
                                            }
                                        }
                                    },
                                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
                                ) {
                                    Text("Test Connection", fontSize = 12.sp)
                                }
                                if (mod.configKeys.isNotEmpty()) {
                                    OutlinedButton(
                                        enabled = !lockedOffline,
                                        onClick = { configDialogModule = mod },
                                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
                                    ) {
                                        Icon(Icons.Rounded.Settings, contentDescription = null, modifier = Modifier.size(14.dp))
                                        Spacer(Modifier.width(4.dp))
                                        Text("Configure", fontSize = 12.sp)
                                    }
                                }
                                if (testRes != null) {
                                    val badgeColor = if (testRes.ok) Color(0xFF34D399) else Color(0xFFF87171)
                                    Text(
                                        text = if (testRes.ok) "OK (${testRes.latencyMs}ms)" else "ERR: ${testRes.detail.take(32)}",
                                        color = badgeColor,
                                        fontSize = 11.sp
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    val activeMod = configDialogModule
    if (activeMod != null) {
        val values = remember(activeMod.id) { mutableStateMapOf<String, String>() }
        AlertDialog(
            onDismissRequest = { configDialogModule = null },
            title = { Text("Configure ${activeMod.name}") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Credentials are stored securely via SIMMU Vault / Keystore.", fontSize = 12.sp, color = Color.Gray)
                    activeMod.configKeys.forEach { key ->
                        OutlinedTextField(
                            value = values[key] ?: "",
                            onValueChange = { values[key] = it },
                            label = { Text(key, fontSize = 12.sp) },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                }
            },
            confirmButton = {
                Button(onClick = {
                    val payload = values.toMap()
                    scope.launch {
                        try {
                            withContext(Dispatchers.IO) {
                                apiClient.saveIntegrationConfig(token, activeMod.id, payload)
                            }
                            refresh()
                        } catch (_: Throwable) {
                        } finally {
                            configDialogModule = null
                        }
                    }
                }) {
                    Text("Save")
                }
            },
            dismissButton = {
                TextButton(onClick = { configDialogModule = null }) { Text("Cancel") }
            }
        )
    }
}
