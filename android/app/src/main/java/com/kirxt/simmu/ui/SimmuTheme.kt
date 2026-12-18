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
    SAPPHIRE(
        id = "sapphire",
        label = "One UI Ice Sapphire",
        subtitle = "Pure AMOLED black with crisp cool blue accent",
        accent = Color(0xFF5B95FF),
        accentSecondary = Color(0xFFA8C7FA),
        accentTertiary = Color(0xFF7FD1AE),
        accentSoft = Color(0x245B95FF),
        accentBorder = Color(0x575B95FF),
        onAccent = Color(0xFF060A14)
    ),
    OBSIDIAN(
        id = "obsidian",
        label = "Obsidian Monochrome",
        subtitle = "Surgical white-on-black restraint",
        accent = Color(0xFFF4F6FA),
        accentSecondary = Color(0xFFB8C0CC),
        accentTertiary = Color(0xFF8B95A5),
        accentSoft = Color(0x1FF4F6FA),
        accentBorder = Color(0x47F4F6FA),
        onAccent = Color(0xFF050608)
    ),
    AMBER(
        id = "amber",
        label = "Warm Amber",
        subtitle = "Tonal gold-sand warmth for evening AMOLED comfort",
        accent = Color(0xFFE8B874),
        accentSecondary = Color(0xFFD7C2A4),
        accentTertiary = Color(0xFF9AC5A4),
        accentSoft = Color(0x24E8B874),
        accentBorder = Color(0x52E8B874),
        onAccent = Color(0xFF140E05)
    ),
    COBALT(
        id = "cobalt",
        label = "Periwinkle Mist",
        subtitle = "Soft cool periwinkle with calm midnight depth",
        accent = Color(0xFF8FA4FF),
        accentSecondary = Color(0xFFC1CBFF),
        accentTertiary = Color(0xFF8CD3E5),
        accentSoft = Color(0x268FA4FF),
        accentBorder = Color(0x578FA4FF),
        onAccent = Color(0xFF080B1A)
    );

    companion object {
        fun fromId(id: String?): SimmuAccentPreset =
            entries.firstOrNull { it.id == id } ?: SAPPHIRE
    }
}

object SimmuThemeState {
    private const val PREFS_NAME = "simmu_redesign_prefs_v3"
    private const val KEY_ACCENT = "accent_preset"
    private const val KEY_PURE_OLED = "pure_oled"
    private const val KEY_MODEL_ID = "model_id"
    private const val KEY_SPEED_ID = "speed_id"
    private const val KEY_OFFLINE_QUANT = "offline_quant"
    private const val KEY_OFFLINE_WIFI_ONLY = "offline_wifi_only"
    private const val KEY_MEMORY_SYNC = "memory_sync"

    var accentPreset by mutableStateOf(SimmuAccentPreset.SAPPHIRE)
        private set
    var pureOled by mutableStateOf(true)
        private set
    var modelId by mutableStateOf("auto")
        private set
    var speedId by mutableStateOf("fast")
        private set
    var offlineQuant by mutableStateOf("q6_k")
        private set
    var offlineWifiOnly by mutableStateOf(true)
        private set
    var memorySync by mutableStateOf("local_only")
        private set

    fun load(context: Context) {
        val sp = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        accentPreset = SimmuAccentPreset.fromId(sp.getString(KEY_ACCENT, "sapphire"))
        pureOled = sp.getBoolean(KEY_PURE_OLED, true)
        modelId = sp.getString(KEY_MODEL_ID, "auto") ?: "auto"
        speedId = sp.getString(KEY_SPEED_ID, "fast") ?: "fast"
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
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_MODEL_ID, id).apply()
    }

    fun updateSpeedId(context: Context, id: String) {
        speedId = id
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit().putString(KEY_SPEED_ID, id).apply()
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
 * Dynamic AMOLED / Pure OLED palette for Simmu (ported from Google AI Studio redesign).
 */
object SimmuColors {
    val Black: Color
        get() = if (SimmuThemeState.pureOled) Color(0xFF000000) else Color(0xFF07080B)
    val Surface: Color
        get() = if (SimmuThemeState.pureOled) Color(0xFF0F1115) else Color(0xFF12151B)
    val SurfaceElevated: Color
        get() = if (SimmuThemeState.pureOled) Color(0xFF171A21) else Color(0xFF1B1F28)
    val SurfaceInput: Color
        get() = if (SimmuThemeState.pureOled) Color(0xFF0F1115) else Color(0xFF12151B)
    val UserBubble: Color
        get() = Color(0xFF20242E)
    val Border: Color
        get() = Color(0xFF232834)
    val TextPrimary: Color = Color(0xFFF2F5FA)
    val TextSecondary: Color = Color(0xFFB4BCC9)
    val TextMuted: Color = Color(0xFF7B8494)
    val Accent: Color
        get() = SimmuThemeState.accentPreset.accentSecondary
    val AccentBlue: Color
        get() = SimmuThemeState.accentPreset.accent
    val AccentViolet: Color = Color(0xFF9B72CB)
    val AccentCoral: Color = Color(0xFFD96570)
    val AccentSoft: Color
        get() = SimmuThemeState.accentPreset.accentSoft
    val Success: Color = Color(0xFF34D399)
    val Warning: Color = Color(0xFFFBBF24)
    val Danger: Color = Color(0xFFF87171)
}

val SimmuColorScheme: ColorScheme
    get() = SimmuThemeState.colorScheme()
