package com.kirxt.simmu.voice

import android.content.Context
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import java.util.Locale

/**
 * Selects the highest-quality neural female voice available on Android (preferring
 * Google's neural TTS engine) and cleans markdown before speaking.
 */
object NaturalVoiceHelper {
    private val PREFERRED_GOOGLE_VOICES = listOf(
        "en-us-x-tpf-local", "en-us-x-tpf-network",
        "en-us-x-sfg-local", "en-us-x-sfg-network",
        "en-us-x-iob-local", "en-us-x-iob-network",
        "en-in-x-ena-local", "en-in-x-ena-network",
        "en-gb-x-gba-local", "en-gb-x-gba-network",
        "pa-in-x-pag-local", "pa-in-x-pag-network",
        "hi-in-x-hia-local", "hi-in-x-hia-network"
    )

    fun createEngine(context: Context, onReady: (Boolean) -> Unit): TextToSpeech {
        return try {
            TextToSpeech(context, { status -> onReady(status == TextToSpeech.SUCCESS) }, "com.google.android.tts")
        } catch (_: Exception) {
            TextToSpeech(context) { status -> onReady(status == TextToSpeech.SUCCESS) }
        }
    }

    fun cleanForSpeech(raw: String): String {
        return raw
            .replace(Regex("```[\\s\\S]*?```"), " code block omitted. ")
            .replace(Regex("`([^`]+)`"), "$1")
            .replace(Regex("\\*\\*([^*]+)\\*\\*"), "$1")
            .replace(Regex("\\*([^*]+)\\*"), "$1")
            .replace(Regex("(?m)^#{1,6}\\s*"), "")
            .replace(Regex("(?m)^[-•*]\\s+"), "")
            .replace(Regex("https?://\\S+"), "a link")
            .replace(Regex("\\s+"), " ")
            .trim()
    }

    fun speak(engine: TextToSpeech, text: String, utteranceId: String) {
        val clean = cleanForSpeech(text)
        if (clean.isBlank()) return

        val locale = when {
            clean.any { it in '\u0A00'..'\u0A7F' } -> Locale("pa", "IN")
            clean.any { it in '\u0900'..'\u097F' } -> Locale("hi", "IN")
            else -> Locale.US
        }

        val voices = runCatching { engine.voices?.toList().orEmpty() }.getOrDefault(emptyList())
        val bestVoice = pickBestVoice(voices, locale)
        if (bestVoice != null) {
            engine.voice = bestVoice
        } else if (engine.isLanguageAvailable(locale) >= TextToSpeech.LANG_AVAILABLE) {
            engine.language = locale
        } else {
            engine.language = Locale.getDefault()
        }

        engine.setSpeechRate(1.02f)
        engine.setPitch(1.02f)
        engine.speak(clean, TextToSpeech.QUEUE_FLUSH, Bundle(), utteranceId)
    }

    private fun pickBestVoice(voices: List<Voice>, locale: Locale): Voice? {
        if (voices.isEmpty()) return null
        val sameLang = voices.filter {
            it.locale.language.equals(locale.language, ignoreCase = true) && !it.features.contains("notInstalled")
        }
        if (sameLang.isEmpty()) return null

        // 1. Exact preferred natural neural female voice
        for (preferred in PREFERRED_GOOGLE_VOICES) {
            sameLang.firstOrNull { it.name.equals(preferred, ignoreCase = true) }?.let { return it }
        }
        // 2. Highest quality female/neural voice in the language
        return sameLang.sortedWith(
            compareByDescending<Voice> { it.name.contains("female", true) || it.name.contains("woman", true) || it.name.contains("-f-", true) }
                .thenByDescending { it.quality }
                .thenBy { it.latency }
        ).firstOrNull()
    }
}
