package com.kirxt.simmu.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Description
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.Hub
import androidx.compose.material.icons.rounded.Notifications
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.SmartToy
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.LocalMemoryStore
import com.kirxt.simmu.offline.EngineLifecycleState
import com.kirxt.simmu.offline.ModelDownloadStatus
import com.kirxt.simmu.offline.OfflineLlamaEngine
import com.kirxt.simmu.offline.OfflineModelManager
import kotlinx.coroutines.launch

@Composable
fun AiStudioSettingsSection() {
    val context = LocalContext.current

    Text(
        "Appearance & Pure OLED",
        color = SimmuColors.AccentBlue,
        fontSize = 12.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(start = 6.dp, bottom = 2.dp)
    )
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
        border = BorderStroke(1.dp, SimmuColors.Border),
        shape = RoundedCornerShape(22.dp)
    ) {
        Column(
            Modifier.padding(horizontal = 18.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "Accent Theme",
                color = SimmuColors.TextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.Medium
            )
            Text(
                SimmuThemeState.accentPreset.subtitle,
                color = SimmuColors.TextSecondary,
                fontSize = 12.sp
            )
            // Equal-width 2x2 Accent Theme swatch grid (zero horizontal clipping)
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                SimmuAccentPreset.entries.chunked(2).forEach { rowItems ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        rowItems.forEach { preset ->
                            val selected = SimmuThemeState.accentPreset == preset
                            Surface(
                                onClick = { SimmuThemeState.updateAccent(context, preset) },
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(14.dp),
                                color = if (selected) preset.accent.copy(alpha = 0.14f) else SimmuColors.SurfaceElevated,
                                border = BorderStroke(
                                    if (selected) 1.dp else SimmuColors.HairlineWidth,
                                    if (selected) preset.accent.copy(alpha = 0.5f) else SimmuColors.Border
                                )
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Box(
                                        Modifier
                                            .size(10.dp)
                                            .clip(CircleShape)
                                            .background(preset.accent)
                                    )
                                    Text(
                                        preset.label,
                                        color = if (selected) SimmuColors.TextPrimary else SimmuColors.TextSecondary,
                                        fontFamily = PlusJakartaSans,
                                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
                                        fontSize = 12.5.sp,
                                        maxLines = 1
                                    )
                                }
                            }
                        }
                    }
                }
            }
            HorizontalDivider(thickness = SimmuColors.DividerWidth, color = SimmuColors.BorderSubtle)
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "Pure OLED Black",
                        color = SimmuColors.TextPrimary,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Medium
                    )
                    Text(
                        if (SimmuThemeState.pureOled) "True #000000 AMOLED background" else "Midnight #07080B background",
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.sp
                    )
                }
                SimmuSwitch(
                    checked = SimmuThemeState.pureOled,
                    onCheckedChange = { SimmuThemeState.updatePureOled(context, it) }
                )
            }
        }
    }

    Text(
        "Offline Model & Memory",
        color = SimmuColors.AccentBlue,
        fontSize = 12.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(start = 6.dp, top = 8.dp, bottom = 2.dp)
    )
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
        border = BorderStroke(1.dp, SimmuColors.Border),
        shape = RoundedCornerShape(22.dp)
    ) {
        Column(
            Modifier.padding(horizontal = 18.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "Galaxy S24 Offline Profile (Qwen3-4B)",
                color = SimmuColors.TextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.Medium
            )
            Text(
                "Lazy-loaded (0 MB RAM when idle) · temp=0.2 · nCtx=4096",
                color = SimmuColors.TextSecondary,
                fontSize = 12.sp
            )
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf(
                    "q6_k" to "Q6_K · 3.28 GB",
                    "q4_k_m" to "Q4_K_M · 2.49 GB"
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = SimmuThemeState.offlineQuant == id,
                        onClick = { SimmuThemeState.updateOfflineQuant(context, id) },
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
            HorizontalDivider(color = SimmuColors.Border)
            Text(
                "Persistent Memory (SQLite FTS5)",
                color = SimmuColors.TextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.Medium
            )
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf(
                    "local_only" to "Local Only",
                    "cloudflare_d1" to "Cloudflare D1",
                    "supabase_free" to "Supabase Free"
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = SimmuThemeState.memorySync == id,
                        onClick = { SimmuThemeState.updateMemorySync(context, id) },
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

            Spacer(Modifier.height(14.dp))

            // Real On-Device Qwen3-4B Model Downloader
            val modelScope = rememberCoroutineScope()
            val modelManager = remember(context) { OfflineModelManager.getInstance(context) }
            val dlState by modelManager.state.collectAsState()
            LaunchedEffect(Unit) { modelManager.refreshState() }
            Surface(
                color = SimmuColors.SurfaceElevated,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Offline Qwen3-4B Model (llama.cpp)", color = SimmuColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    Text(dlState.message, color = SimmuColors.TextSecondary, fontSize = 12.sp)
                    if (dlState.status == ModelDownloadStatus.DOWNLOADING) {
                        LinearProgressIndicator(
                            progress = { (dlState.progressPercent / 100f).coerceIn(0f, 1f) },
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            enabled = dlState.status != ModelDownloadStatus.DOWNLOADING,
                            onClick = {
                                modelScope.launch {
                                    modelManager.downloadModel(useQ4Fallback = SimmuThemeState.offlineQuant == "q4_k_m", requireWifi = true)
                                }
                            }
                        ) {
                            Text(
                                if (dlState.status == ModelDownloadStatus.DOWNLOADED) "Re-verify / Download" else "Download Offline Model",
                                fontSize = 12.sp
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(14.dp))

            // Real On-Device SQLite FTS5 Memory Facts Manager
            val memoryStore = remember(context) { LocalMemoryStore(context) }
            var memoryQuery by remember { mutableStateOf("") }
            var newFactText by remember { mutableStateOf("") }
            var memoryFacts by remember { mutableStateOf(memoryStore.listFacts(25)) }
            Surface(
                color = SimmuColors.SurfaceElevated,
                shape = RoundedCornerShape(14.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Local SQLite FTS5 Memory (${memoryFacts.size})", color = SimmuColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                    OutlinedTextField(
                        value = memoryQuery,
                        onValueChange = {
                            memoryQuery = it
                            memoryFacts = memoryStore.searchFacts(it, 25)
                        },
                        placeholder = { Text("Search FTS5 memory...", fontSize = 12.sp) },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedTextField(
                            value = newFactText,
                            onValueChange = { newFactText = it },
                            placeholder = { Text("Add a fact to remember...", fontSize = 12.sp) },
                            singleLine = true,
                            modifier = Modifier.weight(1f)
                        )
                        Button(
                            onClick = {
                                if (newFactText.trim().length >= 3) {
                                    memoryStore.addFact(newFactText.trim())
                                    newFactText = ""
                                    memoryFacts = memoryStore.searchFacts(memoryQuery, 25)
                                }
                            }
                        ) {
                            Text("Add", fontSize = 12.sp)
                        }
                    }
                    memoryFacts.take(8).forEach { fact ->
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Text("• ${fact.content}", color = SimmuColors.TextSecondary, fontSize = 12.sp, modifier = Modifier.weight(1f))
                            TextButton(
                                onClick = {
                                    memoryStore.deleteFact(fact.id)
                                    memoryFacts = memoryStore.searchFacts(memoryQuery, 25)
                                }
                            ) {
                                Text("Delete", color = Color(0xFFF87171), fontSize = 11.sp)
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SimmuModelRouterSheet(
    selectedProvider: String,
    onSelectProvider: (String) -> Unit,
    onDismiss: () -> Unit
) {
    val context = LocalContext.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = SimmuColors.SheetBg,
        contentColor = SimmuColors.TextPrimary,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 6.dp)
                .padding(bottom = 26.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "Model Router",
                color = SimmuColors.TextPrimary,
                fontSize = 18.sp,
                fontWeight = FontWeight.SemiBold
            )

            data class ProviderRowItem(
                val id: String,
                val title: String,
                val subtitle: String,
                val icon: ImageVector
            )

            val providers = listOf(
                ProviderRowItem("auto", "Auto Router", "Smart routing across Gemini, Groq & homelab", Icons.Rounded.AutoAwesome),
                ProviderRowItem("gemini", "Gemini", "Gemini 2.5 Flash · fast multimodal & tools", Icons.Rounded.SmartToy),
                ProviderRowItem("groq", "Groq", "Ultra-low latency LPU inference", Icons.Rounded.Bolt),
                ProviderRowItem("openrouter", "OpenRouter", "Multi-model fallback & reasoning", Icons.Rounded.Hub)
            )

            providers.forEach { item ->
                val isSelected = selectedProvider == item.id && !SimmuThemeState.offlineEnabled
                Surface(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(16.dp))
                        .clickable {
                            SimmuThemeState.updateOfflineEnabled(context, false)
                            OfflineLlamaEngine.getInstance(context).unload()
                            SimmuThemeState.updateModelId(context, item.id)
                            onSelectProvider(item.id)
                            onDismiss()
                        },
                    shape = RoundedCornerShape(16.dp),
                    color = if (isSelected) SimmuColors.AccentBlue.copy(alpha = 0.11f) else SimmuColors.Surface,
                    border = BorderStroke(
                        if (isSelected) 1.dp else SimmuColors.HairlineWidth,
                        if (isSelected) SimmuColors.AccentBlue.copy(alpha = 0.45f) else SimmuColors.Border
                    )
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Box(
                            modifier = Modifier
                                .size(36.dp)
                                .clip(RoundedCornerShape(11.dp))
                                .background(if (isSelected) SimmuColors.AccentSoft else SimmuColors.SurfaceElevated),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(
                                item.icon,
                                contentDescription = null,
                                tint = if (isSelected) SimmuColors.AccentBlue else SimmuColors.TextSecondary,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(
                                item.title,
                                color = SimmuColors.TextPrimary,
                                fontSize = 14.5.sp,
                                fontWeight = FontWeight.Medium
                            )
                            Text(
                                item.subtitle,
                                color = SimmuColors.TextSecondary,
                                fontSize = 12.sp
                            )
                        }
                        if (isSelected) {
                            Icon(
                                Icons.Rounded.Check,
                                contentDescription = "Selected",
                                tint = SimmuColors.AccentBlue,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                    }
                }
            }

            // 3-column equal-width segmented control for Fast / Balanced / Think
            Text(
                "Response Speed",
                color = SimmuColors.TextMuted,
                fontSize = 11.5.sp,
                fontWeight = FontWeight.SemiBold,
                modifier = Modifier.padding(top = 4.dp)
            )
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(14.dp),
                color = SimmuColors.Surface,
                border = BorderStroke(1.dp, SimmuColors.Border)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(4.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    listOf("fast" to "Fast", "balanced" to "Balanced", "think" to "Think").forEach { (id, label) ->
                        val active = SimmuThemeState.speedId == id
                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .height(36.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(if (active) SimmuColors.SurfaceElevated else Color.Transparent)
                                .clickable { SimmuThemeState.updateSpeedId(context, id) },
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                label,
                                color = if (active) SimmuColors.TextPrimary else SimmuColors.TextSecondary,
                                fontSize = 13.sp,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal
                            )
                        }
                    }
                }
            }

            // Offline Mode (Qwen3-4B) card
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                color = SimmuColors.Surface,
                border = BorderStroke(1.dp, SimmuColors.Border)
            ) {
                val routerScope = rememberCoroutineScope()
                val routerModelMgr = remember(context) { OfflineModelManager.getInstance(context) }
                val routerEngine = remember(context) { OfflineLlamaEngine.getInstance(context) }
                val routerDlState by routerModelMgr.state.collectAsState()
                val routerEngineState by routerEngine.status.collectAsState()
                LaunchedEffect(Unit) { routerModelMgr.refreshState() }
                Column(Modifier.fillMaxWidth()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                "Offline Mode (Qwen3-4B)",
                                color = SimmuColors.TextPrimary,
                                fontSize = 14.5.sp,
                                fontWeight = FontWeight.Medium
                            )
                            val engineSubtitle = when {
                                !SimmuThemeState.offlineEnabled -> "Unloaded · 0 MB RAM · Galaxy S24"
                                routerEngineState.state == EngineLifecycleState.LOADING -> "Loading model…"
                                routerEngineState.state == EngineLifecycleState.READY -> {
                                    val gb = String.format("%.1f", routerEngineState.estimatedRamMb / 1024f)
                                    "Ready · $gb GB RAM · ${routerEngineState.activeModelFile ?: "Qwen3-4B"}"
                                }
                                routerEngineState.state == EngineLifecycleState.ERROR ->
                                    routerEngineState.lastError ?: "Failed to load offline model"
                                else -> "Active · ${SimmuThemeState.offlineQuant.uppercase()} · local inference"
                            }
                            Text(
                                engineSubtitle,
                                color = if (routerEngineState.state == EngineLifecycleState.ERROR && SimmuThemeState.offlineEnabled) SimmuColors.AccentCoral else SimmuColors.TextSecondary,
                                fontSize = 12.sp
                            )
                        }
                        Switch(
                            checked = SimmuThemeState.offlineEnabled,
                            onCheckedChange = { enabled ->
                                SimmuThemeState.updateOfflineEnabled(context, enabled)
                                if (enabled) {
                                    routerScope.launch {
                                        routerModelMgr.refreshState()
                                        routerEngine.loadIfNeeded()
                                    }
                                } else {
                                    routerEngine.unload()
                                }
                            },
                            colors = SwitchDefaults.colors(
                                checkedThumbColor = SimmuThemeState.accentPreset.onAccent,
                                checkedTrackColor = SimmuColors.AccentBlue
                            )
                        )
                    }
                    HorizontalDivider(color = SimmuColors.Border, modifier = Modifier.padding(horizontal = 14.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(routerDlState.message, color = SimmuColors.TextSecondary, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
                        if (routerDlState.status == ModelDownloadStatus.DOWNLOADED) {
                            Text(
                                "Downloaded",
                                color = Color(0xFF4ADE80),
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Medium,
                                modifier = Modifier.padding(start = 8.dp)
                            )
                        } else {
                            TextButton(
                                enabled = routerDlState.status != ModelDownloadStatus.DOWNLOADING,
                                onClick = {
                                    routerScope.launch {
                                        routerModelMgr.downloadModel(useQ4Fallback = SimmuThemeState.offlineQuant == "q4_k_m", requireWifi = true)
                                    }
                                }
                            ) {
                                Text("Download Offline Model", fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SimmuAttachSheet(
    onPickPhotos: () -> Unit,
    onPickFiles: () -> Unit,
    onOpenSchedule: () -> Unit,
    onOpenHomelab: () -> Unit,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = SimmuColors.SheetBg,
        contentColor = SimmuColors.TextPrimary,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 6.dp)
                .padding(bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "Attach or Run",
                color = SimmuColors.TextPrimary,
                fontSize = 17.sp,
                fontWeight = FontWeight.SemiBold
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                AttachGridTile(
                    modifier = Modifier.weight(1f),
                    icon = Icons.Rounded.PhotoLibrary,
                    label = "Photos & videos",
                    onClick = { onDismiss(); onPickPhotos() }
                )
                AttachGridTile(
                    modifier = Modifier.weight(1f),
                    icon = Icons.Rounded.Description,
                    label = "Files",
                    onClick = { onDismiss(); onPickFiles() }
                )
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                AttachGridTile(
                    modifier = Modifier.weight(1f),
                    icon = Icons.Rounded.Schedule,
                    label = "Schedule task",
                    onClick = { onDismiss(); onOpenSchedule() }
                )
                AttachGridTile(
                    modifier = Modifier.weight(1f),
                    icon = Icons.Rounded.Dns,
                    label = "Homelab / PC",
                    onClick = { onDismiss(); onOpenHomelab() }
                )
            }
        }
    }
}

@Composable
private fun AttachGridTile(
    modifier: Modifier = Modifier,
    icon: ImageVector,
    label: String,
    onClick: () -> Unit
) {
    Surface(
        modifier = modifier
            .height(92.dp)
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFF12151C),
        border = BorderStroke(1.dp, SimmuColors.Border)
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Box(
                modifier = Modifier
                    .size(38.dp)
                    .clip(CircleShape)
                    .background(SimmuColors.AccentSoft),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    icon,
                    contentDescription = label,
                    tint = SimmuColors.AccentBlue,
                    modifier = Modifier.size(19.dp)
                )
            }
            Spacer(Modifier.height(8.dp))
            Text(
                label,
                color = SimmuColors.TextPrimary,
                fontSize = 13.sp,
                fontWeight = FontWeight.Medium
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SimmuChatActionsSheet(
    onNewChat: () -> Unit,
    onShareChat: () -> Unit,
    onExportChat: () -> Unit,
    onClearChat: () -> Unit,
    onDismiss: () -> Unit
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = SimmuColors.SheetBg,
        contentColor = SimmuColors.TextPrimary,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 6.dp)
                .padding(bottom = 26.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            ChatActionSheetRow(
                icon = Icons.Rounded.Edit,
                title = "New chat",
                subtitle = "Start a fresh conversation",
                onClick = { onDismiss(); onNewChat() }
            )
            ChatActionSheetRow(
                icon = Icons.Rounded.Share,
                title = "Share chat",
                subtitle = "Copy or share current thread",
                onClick = { onDismiss(); onShareChat() }
            )
            ChatActionSheetRow(
                icon = Icons.Rounded.Download,
                title = "Export chat",
                subtitle = "Save transcript to file",
                onClick = { onDismiss(); onExportChat() }
            )
            ChatActionSheetRow(
                icon = Icons.Rounded.DeleteOutline,
                title = "Clear chat",
                subtitle = "Remove messages from this thread",
                onClick = { onDismiss(); onClearChat() }
            )
        }
    }
}

@Composable
private fun ChatActionSheetRow(
    icon: ImageVector,
    title: String,
    subtitle: String,
    onClick: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(56.dp)
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(36.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(SimmuColors.SurfaceElevated),
            contentAlignment = Alignment.Center
        ) {
            Icon(
                icon,
                contentDescription = title,
                tint = SimmuColors.TextPrimary,
                modifier = Modifier.size(18.dp)
            )
        }
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(
                title,
                color = SimmuColors.TextPrimary,
                fontSize = 14.5.sp,
                fontWeight = FontWeight.Medium
            )
            Text(
                subtitle,
                color = SimmuColors.TextSecondary,
                fontSize = 12.sp
            )
        }
    }
}
