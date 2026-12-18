package com.kirxt.simmu.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.DeleteSweep
import androidx.compose.material.icons.rounded.Lock
import androidx.compose.material.icons.rounded.PhotoLibrary
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.kirxt.simmu.security.CapturesStore
import com.kirxt.simmu.security.EphemeralCapture

@Composable
fun CapturesScreen() {
    val context = LocalContext.current
    val captures = remember { mutableStateListOf<EphemeralCapture>() }
    var preview by remember { mutableStateOf<EphemeralCapture?>(null) }

    fun refresh() {
        captures.clear()
        captures.addAll(CapturesStore.listActive(context))
    }

    LaunchedEffect(Unit) { refresh() }

    preview?.let { cap ->
        val bmp = remember(cap.id) { runCatching { BitmapFactory.decodeFile(cap.file.absolutePath) }.getOrNull() }
        Dialog(
            onDismissRequest = { preview = null },
            properties = DialogProperties(usePlatformDefaultWidth = false)
        ) {
            Box(
                Modifier
                    .fillMaxSize()
                    .background(Color.Black)
                    .padding(16.dp)
            ) {
                if (bmp != null) {
                    Image(
                        bitmap = bmp.asImageBitmap(),
                        contentDescription = "Simmu capture",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize()
                    )
                }
                Row(
                    Modifier.fillMaxWidth().align(Alignment.TopCenter),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    StatusPill("${cap.facing} camera · Deletes in ${cap.minutesRemaining()}m", SimmuColors.AccentBlue)
                    Row {
                        IconButton(onClick = {
                            CapturesStore.deleteOne(context, cap.id)
                            preview = null
                            refresh()
                        }) {
                            Icon(Icons.Rounded.DeleteOutline, contentDescription = "Delete", tint = SimmuColors.Danger)
                        }
                        IconButton(onClick = { preview = null }) {
                            Icon(Icons.Rounded.Close, contentDescription = "Close", tint = Color.White)
                        }
                    }
                }
            }
        }
    }

    Column(Modifier.fillMaxSize().padding(top = 6.dp)) {
        Row(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text("Captures", color = SimmuColors.TextPrimary, fontSize = 22.sp, fontWeight = FontWeight.Bold)
                Text("What Simmu saw · auto-deletes after 1 hour", color = SimmuColors.TextSecondary, fontSize = 12.sp)
            }
            if (captures.isNotEmpty()) {
                TextButton(onClick = {
                    CapturesStore.deleteAll(context)
                    refresh()
                }) {
                    Icon(Icons.Rounded.DeleteSweep, contentDescription = null, tint = SimmuColors.Danger, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("Clear all", color = SimmuColors.Danger, fontSize = 12.sp)
                }
            }
        }

        Spacer(Modifier.height(10.dp))
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(16.dp),
            color = SimmuColors.Surface,
            border = BorderStroke(1.dp, SimmuColors.Border)
        ) {
            Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Rounded.Lock, contentDescription = null, tint = SimmuColors.Success, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(8.dp))
                Text(
                    "100% private on this Galaxy S24. Never saved to Gallery, never uploaded to any server or cloud, and securely wiped after 60 minutes.",
                    color = SimmuColors.TextSecondary,
                    fontSize = 11.sp,
                    lineHeight = 16.sp
                )
            }
        }

        Spacer(Modifier.height(12.dp))

        if (captures.isEmpty()) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Icon(Icons.Rounded.PhotoLibrary, contentDescription = null, tint = SimmuColors.TextMuted, modifier = Modifier.size(44.dp))
                    Spacer(Modifier.height(10.dp))
                    Text("No active captures", color = SimmuColors.TextSecondary, fontSize = 15.sp, fontWeight = FontWeight.Medium)
                    Text("Photos Simmu sees in Live mode appear here for 1 hour.", color = SimmuColors.TextMuted, fontSize = 12.sp)
                }
            }
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(2),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                contentPadding = PaddingValues(bottom = 24.dp),
                modifier = Modifier.fillMaxSize()
            ) {
                items(captures, key = { it.id }) { cap ->
                    val bmp = remember(cap.id) { runCatching { BitmapFactory.decodeFile(cap.file.absolutePath) }.getOrNull() }
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .aspectRatio(0.95f)
                            .clickable { preview = cap },
                        shape = RoundedCornerShape(20.dp),
                        color = SimmuColors.Surface,
                        border = BorderStroke(1.dp, SimmuColors.Border)
                    ) {
                        Box(Modifier.fillMaxSize()) {
                            if (bmp != null) {
                                Image(
                                    bitmap = bmp.asImageBitmap(),
                                    contentDescription = cap.facing,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(20.dp))
                                )
                            }
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .align(Alignment.BottomCenter)
                                    .background(Color.Black.copy(alpha = 0.65f))
                                    .padding(horizontal = 10.dp, vertical = 6.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text("${cap.facing} · ${cap.minutesRemaining()}m left", color = Color.White, fontSize = 11.sp)
                                Icon(
                                    Icons.Rounded.DeleteOutline,
                                    contentDescription = "Delete",
                                    tint = SimmuColors.Danger,
                                    modifier = Modifier.size(16.dp).clickable {
                                        CapturesStore.deleteOne(context, cap.id)
                                        refresh()
                                    }
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
