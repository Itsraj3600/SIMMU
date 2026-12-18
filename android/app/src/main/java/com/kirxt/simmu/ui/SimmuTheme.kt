package com.kirxt.simmu.ui

import android.content.Context
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color

enum class SimmuAccentPreset(
    val id: String,
    val label: String,
    val subtitle: String,
    val accent: Color,
    val accentSecondary: Color,
    val accentTertiary: Color,
    val accentSoft: Color,
    val accentBorder: Color,
    val onAccent: Color
) {
    COBALT(
        id = "cobalt",
        label = "Cobalt Blue",
        subtitle = "True AMOLED black with crisp Cobalt Blue accent",
        accent = Color(0xFF3B82F6),
        accentSecondary = Color(0xFF93C5FD),
        accentTertiary = Color(0xFF34D399),
        accentSoft = Color(0x243B82F6),
        accentBorder = Color(0x573B82F6),
        onAccent = Color(0xFFFFFFFF)
    ),
    VIOLET(
        id = "violet",
        label = "Electric Violet",
        subtitle = "Deep AMOLED black with vivid Electric Violet glow",
        accent = Color(0xFF8B5CF6),
        accentSecondary = Color(0xFFC4B5FD),
        accentTertiary = Color(0xFF38BDF8),
        accentSoft = Color(0x268B5CF6),
        accentBorder = Color(0x578B5CF6),
        onAccent = Color(0xFFFFFFFF)
    ),
    MINT(
        id = "mint",
        label = "Mint",
        subtitle = "Crisp emerald-mint accent on pure AMOLED black",
        accent = Color(0xFF10B981),
        accentSecondary = Color(0xFF6EE7B7),
        accentTertiary = Color(0xFF38BDF8),
        accentSoft = Color(0x2410B981),
        accentBorder = Color(0x5210B981),
        onAccent = Color(0xFF04140D)
    ),
    GRAPHITE(
        id = "graphite",
        label = "Graphite",
        subtitle = "Surgical monochrome white-on-black restraint",
        accent = Color(0xFFE5E7EB),
        accentSecondary = Color(0xFFD1D5DB),
        accentTertiary = Color(0xFF9CA3AF),
        accentSoft = Color(0x1FE5E7EB),
        accentBorder = Color(0x47E5E7EB),
        onAccent = Color(0xFF050608)
    );

    companion object {
        fun fromId(id: String?): SimmuAccentPreset =
            entries.firstOrNull { it.id == id } ?: COBALT
    }
}

object SimmuThemeState {
    private const val PREFS_NAME = "simmu_redesign_prefs_v4"
    private const val KEY_ACCENT = "accent_preset"
    private const val KEY_PURE_OLED = "pure_oled"
    private const val KEY_MODEL_ID = "model_id"
    private const val KEY_SPEED_ID = "speed_id"
    private const val KEY_OFFLINE_ENABLED = "offline_enabled"
    private const val KEY_OFFLINE_QUANT = "offline_quant"
    private const val KEY_OFFLINE_WIFI_ONLY = "offline_wifi_only"
    private const val KEY_MEMORY_SYNC = "memory_sync"

    var accentPreset by mutableStateOf(SimmuAccentPreset.COBALT)
        private set
    var pureOled by mutableStateOf(true)
        private set
    var modelId by mutableStateOf("auto")
        private set
    var speedId by mutableStateOf("fast")
        private set
    var offlineEnabled by mutableStateOf(false)
        private set
    var offlineQuant by mutableStateOf("q6_k")
        private set
    var offlineWifiOnly by mutableStateOf(true)
        private set
    var memorySync by mutableStateOf("local_only")
        private set

    fun load(context: Context) {
        val sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        accentPreset = SimmuAccentPreset.fromId(sp.getString(KEY_ACCENT, "cobalt"))
        pureOled = sp.getBoolean(KEY_PURE_OLED, true)
        modelId = sp.getString(KEY_MODEL_ID, "auto") ?: "auto"
        speedId = sp.getString(KEY_SPEED_ID, "fast") ?: "fast"
        offlineEnabled = sp.getBoolean(KEY_OFFLINE_ENABLED, false)
        offlineQuant = sp.getString(KEY_OFFLINE_QUANT, "q6_k") ?: "q6_k"
        offlineWifiOnly = sp.getBoolean(KEY_OFFLINE_WIFI_ONLY, true)
        memorySync = sp.getString(KEY_MEMORY_SYNC, "local_only") ?: "local_only"
    }

    fun updateAccent(context: Context, preset: SimmuAccentPreset) {
        accentPreset = preset
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_ACCENT, preset.id).apply()
    }

    fun updatePureOled(context: Context, enabled: Boolean) {
        pureOled = enabled
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putBoolean(KEY_PURE_OLED, enabled).apply()
    }

    fun updateModelId(context: Context, id: String) {
        modelId = id
        if (id == "offline-qwen") offlineEnabled = true
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_MODEL_ID, id).putBoolean(KEY_OFFLINE_ENABLED, offlineEnabled).apply()
    }

    fun updateSpeedId(context: Context, id: String) {
        speedId = id
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_SPEED_ID, id).apply()
    }

    fun cycleSpeed(context: Context): String {
        val next = when (speedId) {
            "fast" -> "balanced"
            "balanced" -> "think"
            else -> "fast"
        }
        updateSpeedId(context, next)
        return next
    }

    fun updateOfflineEnabled(context: Context, enabled: Boolean) {
        offlineEnabled = enabled
        if (enabled) modelId = "offline-qwen" else if (modelId == "offline-qwen") modelId = "auto"
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putBoolean(KEY_OFFLINE_ENABLED, enabled).putString(KEY_MODEL_ID, modelId).apply()
    }

    fun updateOfflineQuant(context: Context, quant: String) {
        offlineQuant = quant
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_OFFLINE_QUANT, quant).apply()
    }

    fun updateOfflineWifiOnly(context: Context, wifiOnly: Boolean) {
        offlineWifiOnly = wifiOnly
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putBoolean(KEY_OFFLINE_WIFI_ONLY, wifiOnly).apply()
    }

    fun updateMemorySync(context: Context, provider: String) {
        memorySync = provider
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_MEMORY_SYNC, provider).apply()
    }

    fun modelShortLabel(): String = when {
        offlineEnabled || modelId == "offline-qwen" -> "Offline"
        modelId == "gemini-2.5" -> "Gemini"
        modelId == "groq" -> "Groq"
        modelId == "openrouter" -> "OpenRouter"
        else -> "Auto"
    }

    fun speedShortLabel(): String = when (speedId) {
        "balanced" -> "Balanced"
        "think" -> "Think"
        else -> "Fast"
    }

    fun colorScheme(): ColorScheme = darkColorScheme(
        background = SimmuColors.Black,
        surface = SimmuColors.Surface,
        surfaceVariant = SimmuColors.SurfaceElevated,
        primary = SimmuColors.Accent,
        onPrimary = accentPreset.onAccent,
        secondary = SimmuColors.AccentBlue,
        onSecondary = Color.Black,
        onBackground = SimmuColors.TextPrimary,
        onSurface = SimmuColors.TextPrimary,
        onSurfaceVariant = SimmuColors.TextSecondary,
        outline = SimmuColors.Border,
        error = SimmuColors.Danger
    )
}

/**
 * Simmu 2.0 True AMOLED palette (native Jetpack Compose).
 */
object SimmuColors {
    val Black: Color
        get() = if (SimmuThemeState.pureOled) Color(0xFF000000) else Color(0xFF07080B)
    val SheetBg: Color = Color(0xFF0A0B0F)
    val DrawerBg: Color = Color(0xFF08090C)
    val Surface: Color
        get() = Color(0xFF111318)
    val SurfaceElevated: Color
        get() = Color(0xFF181C24)
    val SurfaceInput: Color
        get() = Color(0xFF12151C)
    val UserBubble: Color
        get() = Color(0xFF161A23)
    val Border: Color
        get() = Color.White.copy(alpha = 0.075f)
    val BorderSubtle: Color
        get() = Color.White.copy(alpha = 0.08f)
    val TextPrimary: Color = Color(0xFFF4F6FA)
    val TextSecondary: Color = Color(0xFF8E97A8)
    val TextMuted: Color = Color(0xFF5C6474)
    val Accent: Color
        get() = SimmuThemeState.accentPreset.accentSecondary
    val AccentBlue: Color
        get() = SimmuThemeState.accentPreset.accent
    val AccentViolet: Color = Color(0xFF8B5CF6)
    val AccentCoral: Color = Color(0xFFD96570)
    val AccentSoft: Color
        get() = SimmuThemeState.accentPreset.accentSoft
    val Success: Color = Color(0xFF10B981)
    val Warning: Color = Color(0xFFFBBF24)
    val Danger: Color = Color(0xFFF87171)
}

val SimmuColorScheme: ColorScheme
    get() = SimmuThemeState.colorScheme()
