package com.kirxt.simmu.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.Email
import androidx.compose.material.icons.rounded.Phone
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Sms
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.scheduler.ScheduledTask
import com.kirxt.simmu.scheduler.ScheduledTaskKind
import com.kirxt.simmu.scheduler.ScheduledTaskStore
import com.kirxt.simmu.scheduler.SimmuTaskScheduler
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun ScheduledTasksScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val tasks by ScheduledTaskStore.tasks.collectAsState()
    var showCreateDialog by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        ScheduledTaskStore.loadAll(context)
    }

    if (showCreateDialog) {
        var selectedKind by remember { mutableStateOf(ScheduledTaskKind.CALL) }
        var target by remember { mutableStateOf("") }
        var body by remember { mutableStateOf("") }
        var timeInput by remember { mutableStateOf("tomorrow at 10 am") }
        var errorMsg by remember { mutableStateOf<String?>(null) }

        AlertDialog(
            onDismissRequest = { showCreateDialog = false },
            containerColor = SimmuColors.SurfaceElevated,
            title = {
                Text(
                    "Schedule with Simmu",
                    color = SimmuColors.TextPrimary,
                    fontWeight = FontWeight.SemiBold
                )
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        ScheduledTaskKind.entries.forEach { k ->
                            FilterChip(
                                selected = selectedKind == k,
                                onClick = { selectedKind = k },
                                label = { Text(k.label, fontSize = 11.sp) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = SimmuColors.AccentSoft,
                                    selectedLabelColor = SimmuColors.Accent
                                )
                            )
                        }
                    }
                    OutlinedTextField(
                        value = target,
                        onValueChange = { target = it; errorMsg = null },
                        label = { Text(if (selectedKind == ScheduledTaskKind.EMAIL) "Recipient email or name" else "Contact name / number") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = timeInput,
                        onValueChange = { timeInput = it; errorMsg = null },
                        label = { Text("When (e.g. tomorrow at 10 am, in 30 minutes)") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    OutlinedTextField(
                        value = body,
                        onValueChange = { body = it },
                        label = { Text(if (selectedKind == ScheduledTaskKind.CALL || selectedKind == ScheduledTaskKind.CALL_AGENT) "Call goal / notes" else "Message / command") },
                        minLines = 2,
                        maxLines = 4,
                        modifier = Modifier.fillMaxWidth()
                    )
                    errorMsg?.let { Text(it, color = SimmuColors.Danger, fontSize = 12.sp) }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        val triggerMs = SimmuTaskScheduler.parseTriggerTime(timeInput)
                        if (triggerMs == null) {
                            errorMsg = "Couldn't understand \"$timeInput\". Try 'tomorrow at 10 am' or 'in 15 minutes'."
                            return@Button
                        }
                        if (target.isBlank() && selectedKind != ScheduledTaskKind.COMMAND) {
                            errorMsg = "Please enter a recipient."
                            return@Button
                        }
                        val task = SimmuTaskScheduler.scheduleTask(
                            context = context,
                            kind = selectedKind,
                            target = target.trim(),
                            body = body.trim(),
                            triggerAtMs = triggerMs
                        )
                        Toast.makeText(context, "Scheduled for ${SimmuTaskScheduler.formatTime(task.triggerAtMs)}", Toast.LENGTH_LONG).show()
                        showCreateDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F))
                ) {
                    Text("Schedule", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(onClick = { showCreateDialog = false }) {
                    Text("Cancel", color = SimmuColors.TextSecondary)
                }
            }
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(horizontal = 4.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            color = SimmuColors.Surface,
            border = BorderStroke(1.dp, SimmuColors.Border),
            shape = RoundedCornerShape(22.dp)
        ) {
            Row(
                modifier = Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Autonomous Scheduler", color = SimmuColors.TextPrimary, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                    Spacer(Modifier.height(3.dp))
                    Text(
                        "Simmu schedules and executes calls, texts, WhatsApp messages, emails, and commands on her own.",
                        color = SimmuColors.TextSecondary,
                        fontSize = 12.sp,
                        lineHeight = 17.sp
                    )
                }
                Spacer(Modifier.width(10.dp))
                Button(
                    onClick = { showCreateDialog = true },
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(containerColor = SimmuColors.Accent, contentColor = Color(0xFF062E6F)),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp)
                ) {
                    Icon(Icons.Rounded.Add, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("New", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
                }
            }
        }

        if (tasks.isEmpty()) {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = SimmuColors.Surface,
                border = BorderStroke(1.dp, SimmuColors.Border),
                shape = RoundedCornerShape(20.dp)
            ) {
                Column(
                    modifier = Modifier.padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(Icons.Rounded.Schedule, contentDescription = null, tint = SimmuColors.AccentBlue, modifier = Modifier.size(34.dp))
                    Text("No scheduled tasks yet", color = SimmuColors.TextPrimary, fontWeight = FontWeight.Medium, fontSize = 15.sp)
                    Text(
                        "Try asking Simmu: \"Schedule a call to Mom tomorrow at 10 am\" or \"Text Prabh in 30 minutes saying I'm on my way\".",
                        color = SimmuColors.TextMuted,
                        fontSize = 12.5.sp,
                        lineHeight = 18.sp
                    )
                }
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f).fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                contentPadding = PaddingValues(bottom = 16.dp)
            ) {
                items(tasks, key = { it.id }) { task ->
                    val icon = when (task.kind) {
                        ScheduledTaskKind.CALL, ScheduledTaskKind.CALL_AGENT -> Icons.Rounded.Phone
                        ScheduledTaskKind.SMS, ScheduledTaskKind.WHATSAPP -> Icons.Rounded.Sms
                        ScheduledTaskKind.EMAIL -> Icons.Rounded.Email
                        ScheduledTaskKind.COMMAND -> Icons.Rounded.Bolt
                    }
                    val statusColor = when (task.status) {
                        ScheduledTask.STATUS_SCHEDULED -> SimmuColors.AccentBlue
                        ScheduledTask.STATUS_COMPLETED -> SimmuColors.Success
                        ScheduledTask.STATUS_FAILED -> SimmuColors.Danger
                        else -> SimmuColors.TextMuted
                    }
                    Surface(
                        modifier = Modifier.fillMaxWidth(),
                        color = SimmuColors.Surface,
                        border = BorderStroke(1.dp, SimmuColors.Border),
                        shape = RoundedCornerShape(20.dp)
                    ) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Icon(icon, contentDescription = null, tint = statusColor, modifier = Modifier.size(18.dp))
                                Spacer(Modifier.width(8.dp))
                                Text(
                                    "${task.kind.label} · ${task.target}",
                                    color = SimmuColors.TextPrimary,
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = 14.sp,
                                    modifier = Modifier.weight(1f)
                                )
                                Surface(
                                    shape = RoundedCornerShape(50),
                                    color = statusColor.copy(alpha = 0.16f)
                                ) {
                                    Text(
                                        task.status.replaceFirstChar { it.uppercase() },
                                        color = statusColor,
                                        fontSize = 11.sp,
                                        fontWeight = FontWeight.Medium,
                                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 3.dp)
                                    )
                                }
                            }
                            Text(
                                SimmuTaskScheduler.formatTime(task.triggerAtMs),
                                color = SimmuColors.Accent,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Medium
                            )
                            if (task.body.isNotBlank()) {
                                Text(task.body, color = SimmuColors.TextSecondary, fontSize = 13.sp, lineHeight = 18.sp)
                            }
                            if (task.resultNote.isNotBlank()) {
                                Text(task.resultNote, color = SimmuColors.TextMuted, fontSize = 11.5.sp)
                            }
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.End,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                if (task.status == ScheduledTask.STATUS_SCHEDULED) {
                                    OutlinedButton(
                                        onClick = {
                                            scope.launch {
                                                val res = withContext(Dispatchers.IO) { SimmuTaskScheduler.executeTaskNow(context, task) }
                                                Toast.makeText(context, res, Toast.LENGTH_SHORT).show()
                                            }
                                        },
                                        shape = RoundedCornerShape(50),
                                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp)
                                    ) {
                                        Icon(Icons.Rounded.PlayArrow, contentDescription = null, modifier = Modifier.size(15.dp))
                                        Spacer(Modifier.width(4.dp))
                                        Text("Run now", fontSize = 12.sp)
                                    }
                                    Spacer(Modifier.width(6.dp))
                                    IconButton(
                                        onClick = { SimmuTaskScheduler.cancelTask(context, task.id) },
                                        modifier = Modifier.size(34.dp)
                                    ) {
                                        Icon(Icons.Rounded.Close, contentDescription = "Cancel task", tint = SimmuColors.Warning, modifier = Modifier.size(18.dp))
                                    }
                                }
                                IconButton(
                                    onClick = { ScheduledTaskStore.delete(context, task.id) },
                                    modifier = Modifier.size(34.dp)
                                ) {
                                    Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete", tint = SimmuColors.TextMuted, modifier = Modifier.size(18.dp))
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
