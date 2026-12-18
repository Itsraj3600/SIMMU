package com.kirxt.simmu.ui

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.graphics.Color as AndroidColor
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.voice.LiveWakeActivity
import com.kirxt.simmu.voice.WakeWordService
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

private class SimmuAndroidJsBridge(
    private val context: Context,
    private val tokenStore: TokenStore,
    private val scope: CoroutineScope,
    private val webViewProvider: () -> WebView?,
    private val onOpenNative: () -> Unit
) {
    @JavascriptInterface
    fun sendChatMessage(threadId: String, text: String, model: String, speed: String) {
        scope.launch(Dispatchers.IO) {
            val token = tokenStore.getToken()
            val (replyText, providerLabel) = if (token.isNullOrBlank()) {
                "Not paired with your Simmu backend yet. Pair your device first or check your connection." to "Simmu · Unpaired"
            } else {
                val mappedProvider = when (model) {
                    "gemini-2.5" -> "gemini"
                    "groq" -> "groq"
                    "openrouter" -> "openrouter"
                    else -> "auto"
                }
                val mappedMode = when (speed) {
                    "think" -> "reasoning"
                    "fast" -> "fast"
                    else -> "balanced"
                }
                runCatching {
                    val res = SimmuApiClient.chat(
                        token = token,
                        message = text,
                        conversationId = tokenStore.getConversationId(),
                        allowCloud = true,
                        mode = mappedMode,
                        provider = mappedProvider
                    )
                    val label = if (res.model.isNotBlank()) {
                        "Simmu · ${res.provider} (${res.model})"
                    } else {
                        "Simmu · ${res.provider}"
                    }
                    res.text to label
                }.getOrElse { err ->
                    "Backend error: ${err.message ?: "Unable to reach Simmu server"}" to "Simmu · Error"
                }
            }

            withContext(Dispatchers.Main) {
                val wv = webViewProvider() ?: return@withContext
                val safeThread = JSONObject.quote(threadId)
                val safeReply = JSONObject.quote(replyText)
                val safeLabel = JSONObject.quote(providerLabel)
                wv.evaluateJavascript(
                    "window.__simmuOnReply && window.__simmuOnReply($safeThread, $safeReply, $safeLabel);",
                    null
                )
            }
        }
    }

    @JavascriptInterface
    fun openLiveVoice() {
        scope.launch(Dispatchers.Main) {
            runCatching {
                val intent = Intent(context, LiveWakeActivity::class.java).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(intent)
            }
        }
    }

    @JavascriptInterface
    fun setWakeWordEnabled(enabled: Boolean) {
        scope.launch(Dispatchers.Main) {
            val prefs = context.getSharedPreferences(WakeWordService.PREFS, Context.MODE_PRIVATE)
            prefs.edit()
                .putBoolean(WakeWordService.KEY_WAKE_ENABLED, enabled)
                .putString(
                    WakeWordService.KEY_WAKE_MODE,
                    if (enabled) WakeWordService.MODE_ALWAYS else WakeWordService.MODE_OFF
                )
                .apply()
            runCatching {
                val intent = Intent(context, WakeWordService::class.java)
                if (enabled) {
                    ContextCompat.startForegroundService(context, intent)
                } else {
                    context.stopService(intent)
                }
            }
        }
    }

    @JavascriptInterface
    fun openNativeSettings() {
        scope.launch(Dispatchers.Main) {
            onOpenNative()
        }
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
fun AiStudioWebViewHost(
    tokenStore: TokenStore,
    onOpenNative: () -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val webViewHolder = remember { arrayOfNulls<WebView>(1) }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black)
            .windowInsetsPadding(WindowInsets.safeDrawing)
            .imePadding()
    ) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                WebView(ctx).apply {
                    webViewHolder[0] = this
                    setBackgroundColor(AndroidColor.BLACK)
                    settings.javaScriptEnabled = true
                    settings.domStorageEnabled = true
                    settings.allowFileAccess = true
                    @Suppress("DEPRECATION")
                    settings.allowFileAccessFromFileURLs = true
                    @Suppress("DEPRECATION")
                    settings.allowUniversalAccessFromFileURLs = true
                    settings.mediaPlaybackRequiresUserGesture = false
                    settings.cacheMode = WebSettings.LOAD_DEFAULT
                    webViewClient = object : WebViewClient() {
                        override fun shouldInterceptRequest(
                            view: WebView?,
                            request: WebResourceRequest?
                        ): WebResourceResponse? {
                            val uri = request?.url ?: return null
                            if (uri.host != "simmu.local") return null
                            val rawPath = uri.path?.trimStart('/').orEmpty().ifEmpty { "index.html" }
                            val assetPath = "simmu-ui/$rawPath"
                            val mime = when {
                                rawPath.endsWith(".html") -> "text/html"
                                rawPath.endsWith(".js") || rawPath.endsWith(".mjs") -> "application/javascript"
                                rawPath.endsWith(".css") -> "text/css"
                                rawPath.endsWith(".json") -> "application/json"
                                rawPath.endsWith(".svg") -> "image/svg+xml"
                                rawPath.endsWith(".png") -> "image/png"
                                rawPath.endsWith(".jpg") || rawPath.endsWith(".jpeg") -> "image/jpeg"
                                rawPath.endsWith(".webp") -> "image/webp"
                                rawPath.endsWith(".woff2") -> "font/woff2"
                                else -> "application/octet-stream"
                            }
                            return runCatching {
                                val stream = ctx.assets.open(assetPath)
                                val headers = mapOf("Access-Control-Allow-Origin" to "*")
                                WebResourceResponse(mime, "UTF-8", 200, "OK", headers, stream)
                            }.getOrNull()
                        }
                    }
                    webChromeClient = WebChromeClient()
                    addJavascriptInterface(
                        SimmuAndroidJsBridge(
                            context = ctx.applicationContext,
                            tokenStore = tokenStore,
                            scope = scope,
                            webViewProvider = { webViewHolder[0] },
                            onOpenNative = onOpenNative
                        ),
                        "SimmuAndroid"
                    )
                    loadUrl("https://simmu.local/index.html")
                }
            }
        )
    }
}
