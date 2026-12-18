package com.kirxt.simmu.voice

import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.service.voice.VoiceInteractionSession
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import com.kirxt.simmu.MainActivity
import com.kirxt.simmu.AndroidDeviceActions
import com.kirxt.simmu.R
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import java.util.Locale

class SimmuVoiceInteractionSession(context: Context) : VoiceInteractionSession(context) {
    private val mainHandler = Handler(Looper.getMainLooper())
    private val tokenStore = TokenStore(context.applicationContext)
    private var recognizer: SpeechRecognizer? = null
    private var textToSpeech: TextToSpeech? = null
    private var ttsReady = false
    private var sessionVisible = false
    private var resumeAfterSpeech = false

    private var statusView: TextView? = null
    private var heardView: TextView? = null
    private var replyView: TextView? = null

    override fun onCreateContentView(): View {
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(22), dp(24), dp(22))
            background = GradientDrawable().apply {
                setColor(Color.rgb(10, 18, 26))
                cornerRadius = dp(24).toFloat()
                setStroke(dp(1), Color.rgb(61, 93, 112))
            }
        }

        val title = TextView(context).apply {
            text = context.getString(R.string.voice_title)
            textSize = 25f
            setTextColor(Color.WHITE)
            typeface = android.graphics.Typeface.DEFAULT_BOLD
        }
        statusView = TextView(context).apply {
            text = context.getString(R.string.voice_ready)
            textSize = 14f
            setTextColor(Color.rgb(242, 138, 58))
            setPadding(0, dp(10), 0, dp(14))
        }
        heardView = TextView(context).apply {
            text = context.getString(R.string.voice_listening)
            textSize = 17f
            setTextColor(Color.rgb(215, 226, 235))
            setPadding(0, 0, 0, dp(12))
        }
        replyView = TextView(context).apply {
            text = context.getString(R.string.voice_prompt)
            textSize = 16f
            setTextColor(Color.WHITE)
        }

        root.addView(title, LinearLayout.LayoutParams(-1, -2))
        root.addView(statusView, LinearLayout.LayoutParams(-1, -2))
        root.addView(heardView, LinearLayout.LayoutParams(-1, -2))
        root.addView(replyView, LinearLayout.LayoutParams(-1, -2))
        return root
    }

    override fun onShow(args: Bundle?, showFlags: Int) {
        super.onShow(args, showFlags)
        sessionVisible = true
        context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
            .edit().putBoolean("assistant_session_visible", true).apply()
        initializeTextToSpeech()

        if (tokenStore.getToken().isNullOrBlank()) {
            updateStatus("Connect this phone first")
            updateReply("Open Simmu and complete one-time pairing for this phone.")
            speak("Please open Simmu and connect this phone first.", resume = false)
            mainHandler.postDelayed({
                try {
                    context.startActivity(
                        Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                } catch (_: Exception) {
                    // The assistant overlay remains usable even if the app cannot be opened.
                }
            }, 900)
            return
        }
        startListening()
    }

    override fun onHide() {
        sessionVisible = false
        stopListening()
        textToSpeech?.stop()
        context.getSharedPreferences("simmu_voice", Context.MODE_PRIVATE)
            .edit().putBoolean("assistant_session_visible", false).apply()
        super.onHide()
    }

    private fun initializeTextToSpeech() {
        if (textToSpeech != null) return
        textToSpeech = TextToSpeech(context) { result ->
            if (result == TextToSpeech.SUCCESS) {
                ttsReady = true
                val engine = textToSpeech ?: return@TextToSpeech
                val locale = Locale.getDefault()
                engine.language = locale
                val preferredVoice = engine.voices?.firstOrNull {
                    it.locale.language == locale.language &&
                        (it.name.contains("female", true) || it.name.contains("woman", true))
                }
                if (preferredVoice != null) engine.voice = preferredVoice
                engine.setSpeechRate(0.96f)
                engine.setPitch(1.04f)
            }
        }
        textToSpeech?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) = Unit

            override fun onDone(utteranceId: String?) {
                if (resumeAfterSpeech) {
                    mainHandler.postDelayed({
                        if (sessionVisible) startListening()
                    }, 250)
                }
            }

            override fun onError(utteranceId: String?) {
                if (resumeAfterSpeech) {
                    mainHandler.postDelayed({
                        if (sessionVisible) startListening()
                    }, 500)
                }
            }
        })
    }

    private fun startListening() {
        if (!sessionVisible) return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            !SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
        ) {
            updateStatus("Offline speech model unavailable")
            updateReply("Install an on-device speech recognition language pack, then try again.")
            speak("Offline speech recognition is not available on this phone yet.", resume = false)
            return
        }

        try {
            if (recognizer == null) {
                recognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(context)
                recognizer?.setRecognitionListener(object : RecognitionListener {
                    override fun onReadyForSpeech(params: Bundle?) {
                        updateStatus("Listening · on-device")
                    }

                    override fun onBeginningOfSpeech() {
                        updateStatus("Hearing you…")
                    }

                    override fun onRmsChanged(rmsdB: Float) = Unit
                    override fun onBufferReceived(buffer: ByteArray?) = Unit

                    override fun onEndOfSpeech() {
                        updateStatus("Thinking…")
                    }

                    override fun onError(error: Int) {
                        if (!sessionVisible) return
                        if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                            updateStatus("Microphone permission required")
                            updateReply("Open Simmu and allow microphone access.")
                            return
                        }
                        updateStatus("Listening again…")
                        mainHandler.postDelayed({ startListening() }, 650)
                    }

                    override fun onResults(results: Bundle?) {
                        val matches = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                        val spokenText = matches?.firstOrNull()?.trim().orEmpty()
                        if (spokenText.isBlank()) {
                            mainHandler.postDelayed({ startListening() }, 350)
                        } else {
                            handleSpokenRequest(spokenText)
                        }
                    }

                    override fun onPartialResults(partialResults: Bundle?) {
                        val partial = partialResults
                            ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                            ?.firstOrNull()
                        if (!partial.isNullOrBlank()) updateHeard(partial)
                    }

                    override fun onEvent(eventType: Int, params: Bundle?) = Unit
                })
            }

            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
                putExtra("android.speech.extra.LANGUAGE_DETECTION_ALLOWED", true)
                putExtra("android.speech.extra.LANGUAGE_SWITCHING_ALLOWED", true)
            }
            updateStatus("Listening · on-device")
            recognizer?.startListening(intent)
        } catch (error: Exception) {
            updateStatus("Speech engine error")
            updateReply(error.message ?: "The on-device speech engine could not start.")
        }
    }

    private fun handleSpokenRequest(spokenText: String) {
        updateHeard(spokenText)
        val deviceResult = AndroidDeviceActions.execute(context, spokenText)
        if (deviceResult != null) {
            updateStatus("Simmu · phone control")
            updateReply(deviceResult)
            speak(deviceResult, resume = true)
            return
        }
        updateStatus("Simmu is thinking…")
        val token = tokenStore.getToken()
        if (token.isNullOrBlank()) {
            speak("Please connect this phone in the Simmu app.", resume = false)
            return
        }

        Thread {
            try {
                val result = SimmuApiClient.chat(
                    token = token,
                    message = spokenText,
                    conversationId = tokenStore.getConversationId(),
                    allowCloud = true,
                    mode = "fast"
                )
                tokenStore.saveConversationId(result.conversationId)
                mainHandler.post {
                    updateStatus("Simmu · ${result.provider}")
                    updateReply(result.text)
                    speak(result.text, resume = true)
                }
            } catch (error: Exception) {
                mainHandler.post {
                    updateStatus("Connection problem")
                    val message = error.message ?: "I couldn't reach the Simmu homelab."
                    updateReply(message)
                    speak("I couldn't reach the Simmu server. Check that Tailscale is connected.", resume = true)
                }
            }
        }.start()
    }

    private fun speak(text: String, resume: Boolean) {
        resumeAfterSpeech = resume
        if (!ttsReady || textToSpeech == null) {
            if (resume) mainHandler.postDelayed({ if (sessionVisible) startListening() }, 1_500)
            return
        }
        val locale = when {
            text.any { it in '\u0A00'..'\u0A7F' } -> Locale("pa", "IN")
            text.any { it in '\u0900'..'\u097F' } -> Locale("hi", "IN")
            else -> Locale.getDefault()
        }
        val tts = textToSpeech
        if (tts != null && tts.isLanguageAvailable(locale) >= TextToSpeech.LANG_AVAILABLE) {
            tts.language = locale
        } else {
            tts?.language = Locale.getDefault()
        }
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, Bundle(), "simmu-${System.currentTimeMillis()}")
    }

    private fun stopListening() {
        try {
            recognizer?.cancel()
            recognizer?.destroy()
        } catch (_: Exception) {
            // Ignore shutdown races from the system assistant lifecycle.
        }
        recognizer = null
    }

    private fun updateStatus(value: String) {
        statusView?.text = value
    }

    private fun updateHeard(value: String) {
        heardView?.text = value
    }

    private fun updateReply(value: String) {
        replyView?.text = value
    }

    private fun dp(value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()
}
