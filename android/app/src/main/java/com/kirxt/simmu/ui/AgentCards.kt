package com.kirxt.simmu.ui

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.Build
import androidx.compose.material.icons.rounded.Cancel
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.Edit
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Science
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material.icons.rounded.Terminal
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.data.SimmuJobTimeline
import com.kirxt.simmu.data.SimmuStep
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/**
 * Live 8-step counter + Cancel button for active online agent runs.
 */
@Composable
fun AgentStepProgressBar(
    currentStep: Int,
    maxSteps: Int = 8,
    statusLabel: String,
    onCancel: () -> Unit,
    showStepCounter: Boolean = true,
    modifier: Modifier = Modifier
) {
    Surface(
        color = Color(0xFF0E1117),
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, Color(0xFF1F2937)),
        modifier = modifier.fillMaxWidth()
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(Modifier.weight(1f)) {
                if (showStepCounter) {
                    Text(
                        text = "Step ${currentStep.coerceIn(1, maxSteps)} / $maxSteps",
                        color = Color(0xFF93C5FD),
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 12.sp
                    )
                }
                Text(
                    text = statusLabel,
                    color = if (showStepCounter) Color(0xFFD1D5DB) else Color(0xFF93C5FD),
                    fontWeight = if (showStepCounter) FontWeight.Normal else FontWeight.Medium,
                    fontSize = if (showStepCounter) 11.sp else 12.sp
                )
            }
            TextButton(onClick = onCancel) {
                Icon(Icons.Rounded.Cancel, contentDescription = "Cancel", tint = Color(0xFFF87171), modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(4.dp))
                Text("Cancel", color = Color(0xFFF87171), fontSize = 12.sp)
            }
        }
    }
}

/**
 * Collapsible Action Log rendered on assistant messages.
 */
@Composable
fun CollapsibleActionLog(
    steps: List<SimmuStep>,
    modifier: Modifier = Modifier
) {
    if (steps.isEmpty()) return
    var expanded by remember { mutableStateOf(false) }
    Surface(
        color = Color(0xFF0B0D12),
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, Color(0xFF1F2937)),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(Modifier.padding(10.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth().clickable { expanded = !expanded },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text("Action Log (${steps.size} steps)", color = Color(0xFF9CA3AF), fontSize = 12.sp, fontWeight = FontWeight.Medium)
                Icon(
                    if (expanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                    contentDescription = null,
                    tint = Color(0xFF9CA3AF),
                    modifier = Modifier.size(18.dp)
                )
            }
            if (expanded) {
                Spacer(Modifier.height(6.dp))
                steps.forEach { step ->
                    val label = step.toolName.ifBlank { step.title }
                    Text(
                        text = "• [$label] (${step.tier}) — ${step.status}${if (step.latencyMs > 0) " • ${step.latencyMs}ms" else ""}",
                        color = Color(0xFFD1D5DB),
                        fontSize = 11.sp,
                        modifier = Modifier.padding(vertical = 2.dp)
                    )
                }
            }
        }
    }
}

/**
 * Inline AMOLED Confirmation Card for Guarded actions.
 */
@Composable
fun GuardedConfirmationCard(
    toolName: String,
    argsSummary: String,
    riskReason: String,
    onApprove: () -> Unit,
    onDeny: () -> Unit,
    modifier: Modifier = Modifier
) {
    Surface(
        color = Color(0xFF0A0A0D),
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, Color(0xFFF59E0B)),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.Shield, contentDescription = null, tint = Color(0xFFFBBF24), modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(8.dp))
                Text("Guarded Action Confirmation", color = Color(0xFFFDE68A), fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
            }
            Spacer(Modifier.height(6.dp))
            Text("Tool: $toolName", color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Medium)
            if (argsSummary.isNotBlank()) {
                Text("Args: $argsSummary", color = Color(0xFFD1D5DB), fontSize = 12.sp)
            }
            Spacer(Modifier.height(4.dp))
            Text(riskReason, color = Color(0xFF9CA3AF), fontSize = 11.sp)
            Spacer(Modifier.height(10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = onApprove,
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF059669))
                ) {
                    Text("Approve & Execute", fontSize = 12.sp)
                }
                OutlinedButton(onClick = onDeny) {
                    Text("Deny", color = Color(0xFFF87171), fontSize = 12.sp)
                }
            }
        }
    }
}

/**
 * Antigravity-style pure-AMOLED collapsible Live Job Timeline card.
 * Auto-polls GET /api/antigravity/jobs/{jobId}/steps every 2.5s while active.
 */
@Composable
fun LiveJobTimelineCard(
    token: String,
    jobId: String,
    modifier: Modifier = Modifier
) {
    var timeline by remember(jobId) { mutableStateOf<SimmuJobTimeline?>(null) }
    var expanded by remember(jobId) { mutableStateOf(true) }

    LaunchedEffect(jobId, token) {
        if (jobId.isBlank() || token.isBlank()) return@LaunchedEffect
        while (true) {
            val fetched = withContext(Dispatchers.IO) {
                runCatching { SimmuApiClient.getJobTimeline(token, jobId) }.getOrNull()
            }
            if (fetched != null) {
                timeline = fetched
                val st = fetched.status.lowercase()
                if (st == "done" || st == "failed") break
            }
            delay(2500L)
        }
    }

    val tl = timeline
    val st = (tl?.status ?: "running").lowercase()
    val isActive = st in listOf("queued", "running", "building", "ci_watching")
    val isFailed = st == "failed"

    val pulseAlpha = if (isActive) {
        val transition = rememberInfiniteTransition(label = "jobPulse")
        transition.animateFloat(
            initialValue = 0.35f,
            targetValue = 1f,
            animationSpec = infiniteRepeatable(tween(750), RepeatMode.Reverse),
            label = "pulseAlpha"
        ).value
    } else 1f

    val elapsedText = remember(tl?.elapsedSec) {
        val sec = tl?.elapsedSec ?: 0
        val m = sec / 60
        val s = sec % 60
        if (m > 0) "${m}m ${s}s" else "${s}s"
    }

    val headerLabel = when {
        isActive -> "Working · $elapsedText · ${tl?.stepCount ?: 1} steps"
        isFailed -> "Failed after $elapsedText · ${tl?.doneCount ?: 0}/${tl?.stepCount ?: 0} steps"
        else -> "Worked for $elapsedText · ${tl?.doneCount ?: 0}/${tl?.stepCount ?: 0} steps"
    }

    Surface(
        color = Color(0xFF050608),
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(
            1.dp,
            when {
                isFailed -> Color(0xFF7F1D1D)
                isActive -> Color(0xFF1E3A5F)
                else -> Color(0xFF1F2937)
            }
        ),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(Modifier.padding(12.dp)) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { expanded = !expanded },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                    when {
                        isActive -> Box(
                            modifier = Modifier
                                .size(9.dp)
                                .alpha(pulseAlpha)
                                .clip(CircleShape)
                                .background(Color(0xFF60A5FA))
                        )
                        isFailed -> Icon(
                            Icons.Rounded.ErrorOutline,
                            contentDescription = null,
                            tint = Color(0xFFF87171),
                            modifier = Modifier.size(16.dp)
                        )
                        else -> Icon(
                            Icons.Rounded.CheckCircle,
                            contentDescription = null,
                            tint = Color(0xFF34D399),
                            modifier = Modifier.size(16.dp)
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = headerLabel,
                        color = Color(0xFFE5E7EB),
                        fontSize = 12.5.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                Icon(
                    if (expanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                    contentDescription = null,
                    tint = Color(0xFF9CA3AF),
                    modifier = Modifier.size(18.dp)
                )
            }

            if (expanded) {
                Spacer(Modifier.height(8.dp))
                HorizontalDivider(color = Color(0xFF161B22), thickness = 1.dp)
                Spacer(Modifier.height(6.dp))
                val steps = tl?.steps.orEmpty()
                if (steps.isEmpty()) {
                    Text(
                        "Connecting to kirxt-homelab…",
                        color = Color(0xFF9CA3AF),
                        fontSize = 11.5.sp,
                        modifier = Modifier.padding(vertical = 3.dp)
                    )
                } else {
                    steps.forEach { step ->
                        val icon = when (step.kind) {
                            "analyze" -> Icons.Rounded.Search
                            "edit" -> Icons.Rounded.Edit
                            "command" -> Icons.Rounded.Terminal
                            "test" -> Icons.Rounded.Science
                            "deploy" -> Icons.Rounded.CloudDone
                            "ci" -> Icons.Rounded.Build
                            else -> Icons.Rounded.CheckCircle
                        }
                        val tint = when (step.status) {
                            "failed" -> Color(0xFFF87171)
                            "running" -> Color(0xFF60A5FA)
                            else -> Color(0xFF9CA3AF)
                        }
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 3.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(13.dp))
                            Spacer(Modifier.width(7.dp))
                            Text(
                                text = step.title,
                                color = Color(0xFFD1D5DB),
                                fontSize = 11.5.sp,
                                modifier = Modifier.weight(1f)
                            )
                            if (step.diffBadge.isNotBlank()) {
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    text = step.diffBadge,
                                    color = Color(0xFF34D399),
                                    fontSize = 10.5.sp,
                                    fontFamily = FontFamily.Monospace
                                )
                            }
                        }
                    }
                }
                if (!isActive && !tl?.resultSummary.isNullOrBlank()) {
                    Spacer(Modifier.height(8.dp))
                    HorizontalDivider(color = Color(0xFF161B22), thickness = 1.dp)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = tl?.resultSummary.orEmpty().take(500),
                        color = Color(0xFFD1D5DB),
                        fontSize = 12.sp,
                        lineHeight = 17.sp
                    )
                }
            }
        }
    }
}

/**
 * Red-tinted Hard-Restricted Blocked Callout.
 */
@Composable
fun HardRestrictedCallout(
    reason: String,
    modifier: Modifier = Modifier
) {
    Surface(
        color = Color(0xFF230E10),
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, Color(0xFFEF4444)),
        modifier = modifier.fillMaxWidth()
    ) {
        Row(
            modifier = Modifier.padding(12.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(Icons.Rounded.Block, contentDescription = null, tint = Color(0xFFF87171), modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text(
                text = "Blocked (Hard-Restricted): $reason",
                color = Color(0xFFFECACA),
                fontSize = 12.sp
            )
        }
    }
}
