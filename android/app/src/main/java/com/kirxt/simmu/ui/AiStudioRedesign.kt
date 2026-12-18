package com.kirxt.simmu.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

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
        shape = RoundedCornerShape(26.dp)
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
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                SimmuAccentPreset.entries.forEach { preset ->
                    FilterChip(
                        selected = SimmuThemeState.accentPreset == preset,
                        onClick = { SimmuThemeState.updateAccent(context, preset) },
                        leadingIcon = {
                            Box(
                                Modifier
                                    .size(10.dp)
                                    .clip(CircleShape)
                                    .background(preset.accent)
                            )
                        },
                        label = { Text(preset.label, fontSize = 12.sp) },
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
                Switch(
                    checked = SimmuThemeState.pureOled,
                    onCheckedChange = { SimmuThemeState.updatePureOled(context, it) },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = SimmuThemeState.accentPreset.onAccent,
                        checkedTrackColor = SimmuColors.AccentBlue
                    )
                )
            }
        }
    }

    Text(
        "AI Model Router & Offline Engine",
        color = SimmuColors.AccentBlue,
        fontSize = 12.sp,
        fontWeight = FontWeight.SemiBold,
        modifier = Modifier.padding(start = 6.dp, top = 8.dp, bottom = 2.dp)
    )
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = SimmuColors.Surface),
        border = BorderStroke(1.dp, SimmuColors.Border),
        shape = RoundedCornerShape(26.dp)
    ) {
        Column(
            Modifier.padding(horizontal = 18.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Text(
                "Primary Model Route",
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
                    "auto" to "Auto",
                    "gemini-2.5" to "Gemini 2.5",
                    "groq" to "Groq",
                    "openrouter" to "OpenRouter",
                    "offline-qwen" to "Offline Qwen3-4B"
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = SimmuThemeState.modelId == id,
                        onClick = { SimmuThemeState.updateModelId(context, id) },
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
                "Response Speed",
                color = SimmuColors.TextPrimary,
                fontSize = 15.sp,
                fontWeight = FontWeight.Medium
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf(
                    "fast" to "Fast",
                    "balanced" to "Balanced",
                    "think" to "Think"
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = SimmuThemeState.speedId == id,
                        onClick = { SimmuThemeState.updateSpeedId(context, id) },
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
                    "q6_k" to "Q6_K · 3.28 GB (Primary)",
                    "q4_k_m" to "Q4_K_M · 2.49 GB (Fallback)"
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
                "Persistent Memory Sync",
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
        containerColor = SimmuColors.Surface,
        contentColor = SimmuColors.TextPrimary,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 8.dp)
                .padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "Model Router",
                color = SimmuColors.TextPrimary,
                fontSize = 18.sp,
                fontWeight = FontWeight.SemiBold
            )
            Text(
                "Choose your primary AI provider or switch to local Offline Mode.",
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
                    "auto" to "Auto",
                    "gemini" to "Gemini",
                    "groq" to "Groq",
                    "nvidia" to "NVIDIA NIM",
                    "openrouter" to "OpenRouter",
                    "cloudflare" to "Cloudflare"
                ).forEach { (id, label) ->
                    FilterChip(
                        selected = selectedProvider == id && !SimmuThemeState.offlineEnabled,
                        onClick = {
                            SimmuThemeState.updateOfflineEnabled(context, false)
                            SimmuThemeState.updateModelId(context, id)
                            onSelectProvider(id)
                            onDismiss()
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
            HorizontalDivider(color = SimmuColors.Border)
            Text(
                "Response Speed",
                color = SimmuColors.TextPrimary,
                fontSize = 14.sp,
                fontWeight = FontWeight.Medium
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf("fast" to "Fast", "balanced" to "Balanced", "think" to "Think").forEach { (id, label) ->
                    FilterChip(
                        selected = SimmuThemeState.speedId == id,
                        onClick = { SimmuThemeState.updateSpeedId(context, id) },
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
            Row(
                Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "Offline Mode (Qwen3-4B)",
                        color = SimmuColors.TextPrimary,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Medium
                    )
                    Text(
                        if (SimmuThemeState.offlineEnabled) "Active · ${SimmuThemeState.offlineQuant.uppercase()} local profile" else "Unloaded · 0 MB RAM",
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.sp
                    )
                }
                Switch(
                    checked = SimmuThemeState.offlineEnabled,
                    onCheckedChange = { SimmuThemeState.updateOfflineEnabled(context, it) },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = SimmuThemeState.accentPreset.onAccent,
                        checkedTrackColor = SimmuColors.AccentBlue
                    )
                )
            }
        }
    }
}
