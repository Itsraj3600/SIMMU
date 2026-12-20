package com.kirxt.simmu.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.Cancel
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Shield
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.kirxt.simmu.data.SimmuStep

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
