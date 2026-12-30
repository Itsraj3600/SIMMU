package com.kirxt.simmu.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Call
import androidx.compose.material.icons.rounded.CallEnd
import androidx.compose.material.icons.rounded.Mic
import androidx.compose.material.icons.rounded.MicOff
import androidx.compose.material.icons.rounded.PhoneForwarded
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.ActiveCallStatus
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.voice.CallCompanionAudioClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Floating 1-tap Call Companion & Take-Over banner shown whenever Simmu is live on a call
 * (works for both OnePlus 2ndLine/SIM calls and Galaxy S24 Bluetooth HFP calls).
 */
@Composable
fun LiveCallCompanionPopup(
    tokenStore: TokenStore,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
    var activeCall by remember { mutableStateOf<ActiveCallStatus?>(null) }
    var joined by remember { mutableStateOf(false) }
    var micMuted by remember { mutableStateOf(false) }
    var simmuMuted by remember { mutableStateOf(false) }
    var statusText by remember { mutableStateOf("") }
    var audioClient by remember { mutableStateOf<CallCompanionAudioClient?>(null) }

    DisposableEffect(Unit) {
        onDispose {
            audioClient?.stop()
            audioClient = null
        }
    }

    LaunchedEffect(Unit) {
        while (true) {
            val tok = tokenStore.getToken().orEmpty()
            if (tok.isNotBlank()) {
                val st = withContext(Dispatchers.IO) {
                    runCatching { SimmuApiClient.getActiveCallStatus(tok) }.getOrNull()
                }
                activeCall = st
                if (st?.active != true && joined) {
                    audioClient?.stop()
                    audioClient = null
                    joined = false
                    statusText = ""
                }
            }
            delay(3000L)
        }
    }

    val call = activeCall?.takeIf { it.active } ?: return
    val isS24Call = call.device.equals("s24", ignoreCase = true)

    Surface(
        color = Color(0xFF0A1118),
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.dp, Color(0xFF10B981)),
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp)
    ) {
        Column(Modifier.padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .size(10.dp)
                        .clip(CircleShape)
                        .background(Color(0xFF10B981))
                )
                Spacer(Modifier.width(8.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        text = "Simmu Live on Call · ${call.caller.ifBlank { "Active Call" }}",
                        color = Color.White,
                        fontSize = 13.5.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = statusText.ifBlank {
                            if (isS24Call) "S24 call · Tap Take Over to talk on earpiece, or Listen Live"
                            else "OnePlus call · Tap Join Companion to hear & talk live"
                        },
                        color = Color(0xFF9CA3AF),
                        fontSize = 11.5.sp
                    )
                }
            }
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!joined) {
                    Button(
                        onClick = {
                            val tok = tokenStore.getToken().orEmpty()
                            scope.launch {
                                withContext(Dispatchers.IO) {
                                    runCatching { SimmuApiClient.setCallControl(tok, "companion", simmuMuted) }
                                }
                                val client = CallCompanionAudioClient(
                                    host = call.companionHost,
                                    port = call.companionPort,
                                    token = tok,
                                    enableMic = !isS24Call,
                                    onStatus = { msg -> statusText = msg }
                                )
                                audioClient = client
                                client.start()
                                joined = true
                            }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF059669)),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                    ) {
                        Icon(Icons.Rounded.Call, contentDescription = null, modifier = Modifier.size(15.dp))
                        Spacer(Modifier.width(5.dp))
                        Text(if (isS24Call) "Listen Live" else "Join Companion", fontSize = 12.sp)
                    }
                    if (isS24Call) {
                        OutlinedButton(
                            onClick = {
                                val tok = tokenStore.getToken().orEmpty()
                                scope.launch {
                                    withContext(Dispatchers.IO) {
                                        runCatching { SimmuApiClient.setCallControl(tok, "handoff", true) }
                                    }
                                    statusText = "Handed call audio back to S24"
                                }
                            },
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                        ) {
                            Icon(Icons.Rounded.PhoneForwarded, contentDescription = null, tint = Color(0xFF60A5FA), modifier = Modifier.size(15.dp))
                            Spacer(Modifier.width(5.dp))
                            Text("Take Over Call", color = Color(0xFF60A5FA), fontSize = 12.sp)
                        }
                    }
                } else {
                    if (!isS24Call) {
                        OutlinedButton(
                            onClick = {
                                micMuted = !micMuted
                                audioClient?.micMuted = micMuted
                            },
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                        ) {
                            Icon(
                                if (micMuted) Icons.Rounded.MicOff else Icons.Rounded.Mic,
                                contentDescription = null,
                                tint = if (micMuted) Color(0xFFF87171) else Color.White,
                                modifier = Modifier.size(15.dp)
                            )
                            Spacer(Modifier.width(4.dp))
                            Text(if (micMuted) "Unmute Mic" else "Mute Mic", color = Color.White, fontSize = 12.sp)
                        }
                    }
                    OutlinedButton(
                        onClick = {
                            val tok = tokenStore.getToken().orEmpty()
                            simmuMuted = !simmuMuted
                            scope.launch {
                                withContext(Dispatchers.IO) {
                                    runCatching { SimmuApiClient.setCallControl(tok, "companion", simmuMuted) }
                                }
                            }
                        },
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                    ) {
                        Text(
                            if (simmuMuted) "Unmute Simmu" else "Mute Simmu",
                            color = if (simmuMuted) Color(0xFFFBBF24) else Color.White,
                            fontSize = 12.sp
                        )
                    }
                    Button(
                        onClick = {
                            audioClient?.stop()
                            audioClient = null
                            joined = false
                            statusText = ""
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFDC2626)),
                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)
                    ) {
                        Icon(Icons.Rounded.CallEnd, contentDescription = null, modifier = Modifier.size(15.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Leave", fontSize = 12.sp)
                    }
                }
            }
        }
    }
}
