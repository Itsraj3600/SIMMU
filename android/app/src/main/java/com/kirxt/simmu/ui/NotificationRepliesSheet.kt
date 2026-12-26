package com.kirxt.simmu.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.material.icons.rounded.NotificationsNone
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Send
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.SimmuServerAlert
import com.kirxt.simmu.voice.FoNotificationBridgeService
import com.kirxt.simmu.voice.FoProactiveAlert

private val QUICK_SUGGESTIONS = listOf("Okay 👍", "On my way!", "Call you back soon", "Busy right now")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NotificationRepliesSheet(
    foAlerts: List<FoProactiveAlert>,
    serverAlerts: List<SimmuServerAlert>,
    onDismissSheet: () -> Unit,
    onDismissServerAlert: (String) -> Unit,
    onAskSimmuInChat: (String) -> Unit
) {
    val context = LocalContext.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    ModalBottomSheet(
        onDismissRequest = onDismissSheet,
        sheetState = sheetState,
        containerColor = SimmuColors.SheetBg,
        contentColor = SimmuColors.TextPrimary
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp)
                .padding(bottom = 26.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        Icons.Rounded.NotificationsNone,
                        contentDescription = null,
                        tint = SimmuColors.Accent,
                        modifier = Modifier.size(22.dp)
                    )
                    Spacer(Modifier.width(10.dp))
                    Column {
                        Text(
                            "Notification Replies",
                            color = SimmuColors.TextPrimary,
                            fontSize = 17.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                        Text(
                            "${foAlerts.size + serverAlerts.size} pending alerts & quick replies",
                            color = SimmuColors.TextMuted,
                            fontSize = 12.sp
                        )
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (serverAlerts.isNotEmpty()) {
                        TextButton(onClick = {
                            serverAlerts.toList().forEach { onDismissServerAlert(it.id) }
                        }) {
                            Text("Clear all", color = SimmuColors.TextSecondary, fontSize = 12.5.sp)
                        }
                    }
                    IconButton(onClick = onDismissSheet) {
                        Icon(Icons.Rounded.Close, contentDescription = "Close", tint = SimmuColors.TextSecondary)
                    }
                }
            }

            if (foAlerts.isEmpty() && serverAlerts.isEmpty()) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(20.dp),
                    color = SimmuColors.SurfaceElevated,
                    border = BorderStroke(1.dp, SimmuColors.Border)
                ) {
                    Column(
                        modifier = Modifier.padding(24.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Icon(
                            Icons.Rounded.NotificationsNone,
                            contentDescription = null,
                            tint = SimmuColors.TextMuted,
                            modifier = Modifier.size(30.dp)
                        )
                        Text("All caught up!", color = SimmuColors.TextPrimary, fontWeight = FontWeight.Medium, fontSize = 15.sp)
                        Text(
                            "Incoming WhatsApp, Telegram, and server notifications with suggested replies will appear here instead of cluttering your main chat.",
                            color = SimmuColors.TextMuted,
                            fontSize = 12.5.sp,
                            lineHeight = 18.sp
                        )
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(max = 520.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(serverAlerts, key = { "srv_${it.id}" }) { srv ->
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            color = SimmuColors.Surface,
                            border = BorderStroke(1.dp, SimmuColors.BorderSubtle),
                            shape = RoundedCornerShape(20.dp)
                        ) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                    Icon(
                                        Icons.Rounded.AutoAwesome,
                                        contentDescription = null,
                                        tint = if (srv.severity == "warning") SimmuColors.Warning else SimmuColors.AccentBlue,
                                        modifier = Modifier.size(16.dp)
                                    )
                                    Spacer(Modifier.width(6.dp))
                                    Text(
                                        "${srv.source} · ${srv.title}",
                                        color = SimmuColors.Accent,
                                        fontSize = 11.5.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f)
                                    )
                                    IconButton(
                                        onClick = { onDismissServerAlert(srv.id) },
                                        modifier = Modifier.size(28.dp)
                                    ) {
                                        Icon(Icons.Rounded.Close, contentDescription = "Dismiss", tint = SimmuColors.TextSecondary, modifier = Modifier.size(16.dp))
                                    }
                                }
                                Text(srv.body, color = SimmuColors.TextPrimary, fontSize = 13.sp, lineHeight = 19.sp)
                            }
                        }
                    }

                    items(foAlerts, key = { "notif_${it.id}" }) { alert ->
                        var quickReplyDraft by remember(alert.id) { mutableStateOf("") }
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            color = SimmuColors.Surface,
                            border = BorderStroke(1.dp, SimmuColors.BorderSubtle),
                            shape = RoundedCornerShape(20.dp)
                        ) {
                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                    Icon(Icons.Rounded.AutoAwesome, contentDescription = null, tint = SimmuColors.AccentViolet, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text(
                                        alert.source,
                                        color = SimmuColors.Accent,
                                        fontSize = 11.5.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f)
                                    )
                                    IconButton(
                                        onClick = { FoNotificationBridgeService.dismissAlert(alert.id) },
                                        modifier = Modifier.size(28.dp)
                                    ) {
                                        Icon(Icons.Rounded.Close, contentDescription = "Dismiss", tint = SimmuColors.TextSecondary, modifier = Modifier.size(16.dp))
                                    }
                                }
                                Text(
                                    alert.body,
                                    color = SimmuColors.TextPrimary,
                                    fontSize = 13.5.sp,
                                    lineHeight = 19.sp,
                                    maxLines = 4,
                                    overflow = TextOverflow.Ellipsis
                                )
                                if (alert.isMessaging && alert.canDirectReply) {
                                    // One-tap suggested quick reply chips
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .horizontalScroll(rememberScrollState()),
                                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                                    ) {
                                        QUICK_SUGGESTIONS.forEach { chip ->
                                            Surface(
                                                onClick = {
                                                    val sent = FoNotificationBridgeService.sendDirectReply(context, alert.id, chip)
                                                    Toast.makeText(
                                                        context,
                                                        if (sent) "Sent \"$chip\" to ${alert.title}" else "Could not send quick reply.",
                                                        Toast.LENGTH_SHORT
                                                    ).show()
                                                },
                                                shape = RoundedCornerShape(50),
                                                color = SimmuColors.Surface,
                                                border = BorderStroke(1.dp, SimmuColors.Border)
                                            ) {
                                                Text(
                                                    chip,
                                                    color = SimmuColors.TextPrimary,
                                                    fontSize = 11.5.sp,
                                                    modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp)
                                                )
                                            }
                                        }
                                    }
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                                    ) {
                                        OutlinedTextField(
                                            value = quickReplyDraft,
                                            onValueChange = { quickReplyDraft = it },
                                            placeholder = { Text("Reply to ${alert.title}…", fontSize = 12.sp) },
                                            singleLine = true,
                                            modifier = Modifier.weight(1f)
                                        )
                                        Button(
                                            enabled = quickReplyDraft.isNotBlank(),
                                            onClick = {
                                                val sent = FoNotificationBridgeService.sendDirectReply(context, alert.id, quickReplyDraft)
                                                Toast.makeText(
                                                    context,
                                                    if (sent) "Reply sent to ${alert.title}!" else "Could not send direct reply.",
                                                    Toast.LENGTH_SHORT
                                                ).show()
                                            },
                                            colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                                            shape = RoundedCornerShape(50),
                                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp)
                                        ) {
                                            Icon(Icons.Rounded.Send, contentDescription = "Send", modifier = Modifier.size(15.dp))
                                        }
                                    }
                                } else {
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Button(
                                            onClick = {
                                                FoNotificationBridgeService.dismissAlert(alert.id)
                                                onDismissSheet()
                                                onAskSimmuInChat("Handle and draft a reply for this notification: ${alert.body}")
                                            },
                                            colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                                            shape = RoundedCornerShape(50),
                                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                                        ) {
                                            Text("Draft Reply", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                                        }
                                        OutlinedButton(
                                            onClick = {
                                                FoNotificationBridgeService.dismissAlert(alert.id)
                                                onDismissSheet()
                                                onAskSimmuInChat("Check details and handle this alert directly: ${alert.body}")
                                            },
                                            shape = RoundedCornerShape(50),
                                            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                                        ) {
                                            Text("Inspect", fontSize = 12.sp)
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
}

@Composable
fun AutonomousRunnerDialog(
    onDismiss: () -> Unit,
    onDispatch: (target: String, title: String, instructions: String) -> Unit
) {
    var target by remember { mutableStateOf("kirats_pc") }
    var title by remember { mutableStateOf("") }
    var instructions by remember { mutableStateOf("") }

    val targets = listOf(
        "kirats_pc" to "KiratsPC (Antigravity)",
        "homelab" to "Homelab Server",
        "antigravity" to "Antigravity Self-Update"
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = SimmuColors.SheetBg,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.Dns, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text("Autonomous Runner", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold)
            }
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    "Run commands directly on your Homelab or KiratsPC, or instruct Antigravity to add updates/features to Simmu.",
                    color = SimmuColors.TextSecondary,
                    fontSize = 12.5.sp,
                    lineHeight = 18.sp
                )
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    targets.forEach { (key, label) ->
                        FilterChip(
                            selected = target == key,
                            onClick = { target = key },
                            label = { Text(label, fontSize = 11.5.sp) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = SimmuColors.AccentSoft,
                                selectedLabelColor = SimmuColors.Accent
                            )
                        )
                    }
                }
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("Task title (optional)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = instructions,
                    onValueChange = { instructions = it },
                    label = { Text("Command or self-update instructions") },
                    placeholder = { Text("e.g. Add a weather widget to Simmu, or run docker ps on homelab") },
                    minLines = 3,
                    maxLines = 5,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            Button(
                enabled = instructions.isNotBlank(),
                onClick = {
                    onDispatch(
                        target,
                        title.trim().ifBlank { "Autonomous Task ($target)" },
                        instructions.trim()
                    )
                    onDismiss()
                },
                colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
            ) {
                Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Run Now", fontWeight = FontWeight.SemiBold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel", color = SimmuColors.TextSecondary)
            }
        }
    )
}
