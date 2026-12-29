package com.kirxt.simmu.ui

import android.media.AudioAttributes
import android.media.MediaPlayer
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material.icons.rounded.Stop
import androidx.compose.material.icons.rounded.Voicemail
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.security.TokenStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

data class SimmuMailItem(
    val id: String,
    val callerName: String,
    val callerNumber: String,
    val relation: String,
    val language: String,
    val startedAt: Long,
    val durationSec: Int,
    val transcript: String,
    val recordingUrl: String
)

private fun fetchSimmuMail(baseUrl: String, token: String): Pair<List<SimmuMailItem>, String?> {
    return try {
        val url = URL("${baseUrl.trimEnd('/')}/api/simmu-mail")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 7000
            readTimeout = 8000
            if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        val code = conn.responseCode
        val body = (if (code in 200..299) conn.inputStream else conn.errorStream)
            ?.bufferedReader()?.readText().orEmpty()
        if (code !in 200..299) return emptyList<SimmuMailItem>() to "HTTP $code"
        val arr = JSONObject(body).optJSONArray("items")
        val out = mutableListOf<SimmuMailItem>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val o = arr.optJSONObject(i) ?: continue
                out.add(
                    SimmuMailItem(
                        id = o.optString("id"),
                        callerName = o.optString("caller_name", "Unknown"),
                        callerNumber = o.optString("caller_number", ""),
                        relation = o.optString("relation", ""),
                        language = o.optString("language", "English"),
                        startedAt = (o.optDouble("started_at", 0.0) * 1000.0).toLong(),
                        durationSec = o.optInt("duration_sec", 0),
                        transcript = o.optString("transcript", ""),
                        recordingUrl = o.optString("recording_url", "")
                    )
                )
            }
        }
        out to null
    } catch (e: Exception) {
        emptyList<SimmuMailItem>() to (e.message ?: "Failed to load simmu-mail")
    }
}

private fun deleteSimmuMail(baseUrl: String, token: String, id: String): Boolean {
    return try {
        val url = URL("${baseUrl.trimEnd('/')}/api/simmu-mail/$id")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "DELETE"
            connectTimeout = 6000
            readTimeout = 6000
            if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer $token")
        }
        conn.responseCode in 200..299
    } catch (_: Exception) {
        false
    }
}

private fun formatDuration(sec: Int): String {
    val m = sec / 60
    val s = sec % 60
    return if (m > 0) "${m}m ${s}s" else "${s}s"
}

@Composable
fun SimmuMailScreen(
    tokenStore: TokenStore,
    onBack: () -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val baseUrl = remember { com.kirxt.simmu.data.SimmuApiClient.BASE_URL }
    val token = remember { tokenStore.getToken().orEmpty() }

    var items by remember { mutableStateOf<List<SimmuMailItem>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var playingId by remember { mutableStateOf<String?>(null) }
    var mediaPlayer by remember { mutableStateOf<MediaPlayer?>(null) }
    val dateFmt = remember { SimpleDateFormat("MMM d, h:mm a", Locale.getDefault()) }

    fun stopPlayback() {
        try {
            mediaPlayer?.stop()
            mediaPlayer?.release()
        } catch (_: Exception) {}
        mediaPlayer = null
        playingId = null
    }

    fun reload() {
        scope.launch {
            loading = true
            val (list, err) = withContext(Dispatchers.IO) { fetchSimmuMail(baseUrl, token) }
            items = list
            errorMsg = err
            loading = false
        }
    }

    LaunchedEffect(Unit) { reload() }
    DisposableEffect(Unit) { onDispose { stopPlayback() } }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(SimmuColors.Black)
            .padding(horizontal = 16.dp, vertical = 12.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = {
                    stopPlayback()
                    onBack()
                }) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Back", tint = SimmuColors.TextPrimary)
                }
                Spacer(Modifier.width(4.dp))
                Column {
                    Text(
                        "simmu-mail",
                        color = SimmuColors.TextPrimary,
                        fontFamily = PlusJakartaSans,
                        fontWeight = FontWeight.Bold,
                        fontSize = 20.sp,
                        letterSpacing = (-0.3).sp
                    )
                    Text(
                        "Call recordings & live transcripts",
                        color = SimmuColors.TextSecondary,
                        fontFamily = Manrope,
                        fontSize = 12.5.sp
                    )
                }
            }
            IconButton(onClick = { reload() }) {
                Icon(Icons.Rounded.Refresh, contentDescription = "Refresh", tint = SimmuColors.TextSecondary)
            }
        }

        Spacer(Modifier.height(12.dp))

        when {
            loading -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = SimmuColors.AccentBlue, strokeWidth = 2.5.dp)
                }
            }
            errorMsg != null -> {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(18.dp),
                    color = SimmuColors.Surface,
                    border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                ) {
                    Text(
                        "Couldn't load simmu-mail: $errorMsg",
                        color = SimmuColors.Danger,
                        fontFamily = Manrope,
                        fontSize = 14.sp,
                        modifier = Modifier.padding(16.dp)
                    )
                }
            }
            items.isEmpty() -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Box(
                            modifier = Modifier
                                .size(56.dp)
                                .clip(RoundedCornerShape(16.dp))
                                .background(SimmuColors.AccentBlue.copy(alpha = 0.14f)),
                            contentAlignment = Alignment.Center
                        ) {
                            Icon(Icons.Rounded.Voicemail, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(28.dp))
                        }
                        Spacer(Modifier.height(12.dp))
                        Text("No voicemails yet", color = SimmuColors.TextPrimary, fontFamily = PlusJakartaSans, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                        Spacer(Modifier.height(4.dp))
                        Text(
                            "Calls answered by SIMMU Live will appear here with recordings and transcripts.",
                            color = SimmuColors.TextSecondary,
                            fontFamily = Manrope,
                            fontSize = 13.5.sp,
                            modifier = Modifier.padding(horizontal = 28.dp)
                        )
                    }
                }
            }
            else -> {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                    contentPadding = PaddingValues(bottom = 24.dp)
                ) {
                    items(items, key = { it.id }) { item ->
                        val isPlaying = playingId == item.id
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(20.dp),
                            color = SimmuColors.Surface,
                            border = BorderStroke(SimmuColors.HairlineWidth, SimmuColors.Border)
                        ) {
                            Column(Modifier.padding(16.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(Modifier.weight(1f)) {
                                        Text(
                                            item.callerName.ifBlank { item.callerNumber.ifBlank { "Unknown Caller" } },
                                            color = SimmuColors.TextPrimary,
                                            fontFamily = PlusJakartaSans,
                                            fontWeight = FontWeight.SemiBold,
                                            fontSize = 16.sp
                                        )
                                        val meta = buildString {
                                            if (item.startedAt > 0) append(dateFmt.format(Date(item.startedAt)))
                                            append(" · ")
                                            append(formatDuration(item.durationSec))
                                            if (item.callerNumber.isNotBlank() && item.callerNumber != item.callerName) {
                                                append(" · ")
                                                append(item.callerNumber)
                                            }
                                        }
                                        Text(meta, color = SimmuColors.TextSecondary, fontFamily = Manrope, fontSize = 12.sp)
                                    }
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        if (item.recordingUrl.isNotBlank()) {
                                            Surface(
                                                onClick = {
                                                    if (isPlaying) {
                                                        stopPlayback()
                                                    } else {
                                                        stopPlayback()
                                                        playingId = item.id
                                                        scope.launch {
                                                            val tmp = withContext(Dispatchers.IO) {
                                                                try {
                                                                    val u = URL("${baseUrl.trimEnd('/')}${item.recordingUrl}")
                                                                    val c = (u.openConnection() as HttpURLConnection).apply {
                                                                        if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer $token")
                                                                        connectTimeout = 8000
                                                                        readTimeout = 15000
                                                                    }
                                                                    if (c.responseCode in 200..299) {
                                                                        val f = File(context.cacheDir, "simmu_mail_${item.id}.wav")
                                                                        c.inputStream.use { inp -> f.outputStream().use { inp.copyTo(it) } }
                                                                        f
                                                                    } else null
                                                                } catch (_: Exception) { null }
                                                            }
                                                            if (tmp != null && tmp.exists()) {
                                                                try {
                                                                    val mp = MediaPlayer().apply {
                                                                        setAudioAttributes(
                                                                            AudioAttributes.Builder()
                                                                                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                                                                                .setUsage(AudioAttributes.USAGE_MEDIA)
                                                                                .build()
                                                                        )
                                                                        setDataSource(tmp.absolutePath)
                                                                        setOnCompletionListener { stopPlayback() }
                                                                        prepare()
                                                                        start()
                                                                    }
                                                                    mediaPlayer = mp
                                                                } catch (_: Exception) {
                                                                    stopPlayback()
                                                                }
                                                            } else {
                                                                stopPlayback()
                                                            }
                                                        }
                                                    }
                                                },
                                                shape = CircleShape,
                                                color = if (isPlaying) SimmuColors.Danger.copy(alpha = 0.2f) else SimmuColors.AccentBlue.copy(alpha = 0.16f)
                                            ) {
                                                Box(Modifier.size(38.dp), contentAlignment = Alignment.Center) {
                                                    Icon(
                                                        if (isPlaying) Icons.Rounded.Stop else Icons.Rounded.PlayArrow,
                                                        contentDescription = if (isPlaying) "Stop" else "Play",
                                                        tint = if (isPlaying) SimmuColors.Danger else SimmuColors.AccentBlue,
                                                        modifier = Modifier.size(20.dp)
                                                    )
                                                }
                                            }
                                        }
                                        IconButton(onClick = {
                                            scope.launch {
                                                val shareText = buildString {
                                                    append("SIMMU Voicemail — ")
                                                    append(item.callerName.ifBlank { item.callerNumber.ifBlank { "Unknown Caller" } })
                                                    if (item.callerNumber.isNotBlank()) append(" (${item.callerNumber})")
                                                    if (item.startedAt > 0) append("\nTime: ${dateFmt.format(Date(item.startedAt))}")
                                                    append("\nDuration: ${formatDuration(item.durationSec)}")
                                                    if (item.transcript.isNotBlank()) {
                                                        append("\n\nTranscript:\n")
                                                        append(item.transcript)
                                                    }
                                                }
                                                val audioFile = if (item.recordingUrl.isNotBlank()) {
                                                    withContext(Dispatchers.IO) {
                                                        try {
                                                            val f = File(context.cacheDir, "simmu_mail_${item.id}.wav")
                                                            if (!f.exists() || f.length() == 0L) {
                                                                val u = URL("${baseUrl.trimEnd('/')}${item.recordingUrl}")
                                                                val c = (u.openConnection() as HttpURLConnection).apply {
                                                                    if (token.isNotBlank()) setRequestProperty("Authorization", "Bearer $token")
                                                                    connectTimeout = 8000
                                                                    readTimeout = 15000
                                                                }
                                                                if (c.responseCode in 200..299) {
                                                                    c.inputStream.use { inp -> f.outputStream().use { inp.copyTo(it) } }
                                                                }
                                                            }
                                                            if (f.exists() && f.length() > 0L) f else null
                                                        } catch (_: Exception) { null }
                                                    }
                                                } else null

                                                runCatching {
                                                    val intent = android.content.Intent(android.content.Intent.ACTION_SEND).apply {
                                                        putExtra(android.content.Intent.EXTRA_SUBJECT, "SIMMU Voicemail")
                                                        putExtra(android.content.Intent.EXTRA_TEXT, shareText)
                                                        if (audioFile != null) {
                                                            val uri = androidx.core.content.FileProvider.getUriForFile(
                                                                context,
                                                                "${context.packageName}.fileprovider",
                                                                audioFile
                                                            )
                                                            type = "audio/wav"
                                                            putExtra(android.content.Intent.EXTRA_STREAM, uri)
                                                            addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                                        } else {
                                                            type = "text/plain"
                                                        }
                                                    }
                                                    context.startActivity(android.content.Intent.createChooser(intent, "Share or Save Voicemail"))
                                                }
                                            }
                                        }) {
                                            Icon(Icons.Rounded.Share, contentDescription = "Share or Download", tint = SimmuColors.AccentBlue.copy(alpha = 0.85f), modifier = Modifier.size(20.dp))
                                        }
                                        IconButton(onClick = {
                                            if (isPlaying) stopPlayback()
                                            scope.launch {
                                                val ok = withContext(Dispatchers.IO) { deleteSimmuMail(baseUrl, token, item.id) }
                                                if (ok) items = items.filterNot { it.id == item.id }
                                            }
                                        }) {
                                            Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete", tint = Color.White.copy(alpha = 0.3f), modifier = Modifier.size(20.dp))
                                        }
                                    }
                                }
                                if (item.transcript.isNotBlank()) {
                                    var expandedTranscript by remember(item.id) { mutableStateOf(false) }
                                    Spacer(Modifier.height(10.dp))
                                    HorizontalDivider(thickness = SimmuColors.DividerWidth, color = SimmuColors.BorderSubtle)
                                    Spacer(Modifier.height(8.dp))
                                    Surface(
                                        onClick = { expandedTranscript = !expandedTranscript },
                                        shape = RoundedCornerShape(10.dp),
                                        color = Color.Transparent
                                    ) {
                                        Row(
                                            modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.SpaceBetween
                                        ) {
                                            Text(
                                                if (expandedTranscript) "Hide transcript" else "Show transcript",
                                                color = SimmuColors.AccentBlue,
                                                fontFamily = Manrope,
                                                fontWeight = FontWeight.Medium,
                                                fontSize = 13.sp
                                            )
                                            Text(
                                                if (expandedTranscript) "▲" else "▼",
                                                color = SimmuColors.TextSecondary,
                                                fontSize = 11.sp
                                            )
                                        }
                                    }
                                    if (expandedTranscript) {
                                        Spacer(Modifier.height(6.dp))
                                        Text(
                                            item.transcript,
                                            color = Color(0xFFCBD5E1),
                                            fontFamily = Manrope,
                                            fontSize = 13.5.sp,
                                            lineHeight = 20.sp
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
