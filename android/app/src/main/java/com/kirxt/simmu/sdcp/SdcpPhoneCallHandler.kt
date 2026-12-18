package com.kirxt.simmu.sdcp

import android.Manifest
import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.ContactsContract
import android.telecom.TelecomManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.kirxt.simmu.R
import com.kirxt.simmu.voice.SimmuCallAgentService
import org.json.JSONObject
import java.io.IOException

/**
 * Reliable Android 15 (SDK 35) phone.call executor for SDCP commands.
 * - Verifies CALL_PHONE / READ_CONTACTS permissions and returns explicit error codes.
 * - Resolves contact names via ContentResolver when target is not already a dialable number.
 * - Prefers TelecomManager.placeCall(..., EXTRA_START_CALL_WITH_SPEAKERPHONE) so background
 *   calls succeed on Android 15 without Background Activity Launch (BAL) blocks.
 * - Falls back to ACTION_CALL, and if BAL blocks that, posts a high-priority full-screen
 *   intent notification to launch CallLaunchActivity.
 */
object SdcpPhoneCallHandler {
    private const val TAG = "SdcpPhoneCall"
    const val CALL_LAUNCH_CHANNEL_ID = "simmu_sdcp_call_launch"
    const val CALL_LAUNCH_NOTIFICATION_ID = 6425

    fun execute(
        context: Context,
        target: String,
        speakerphone: Boolean = true,
        goal: String = "",
        speak: Boolean = false
    ): JSONObject {
        val clean = target.trim()
        if (clean.isBlank()) throw IOException("call_target_required")

        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE)
            != PackageManager.PERMISSION_GRANTED
        ) {
            throw IOException("missing_call_permission")
        }

        val (displayName, dialNumber) = resolveTarget(context, clean)

        if (speak || goal.isNotBlank()) {
            val intent = Intent(context, SimmuCallAgentService::class.java).apply {
                putExtra(SimmuCallAgentService.EXTRA_TARGET, dialNumber)
                putExtra(SimmuCallAgentService.EXTRA_GOAL, goal.trim())
            }
            ContextCompat.startForegroundService(context, intent)
            return JSONObject()
                .put("success", true)
                .put("operation", "phone.call")
                .put("target", clean)
                .put("resolved_name", displayName)
                .put("phone_number", dialNumber)
                .put("speakerphone", speakerphone)
                .put("mode", "autonomous_call_agent")
                .put("goal", goal.trim())
                .put("status", "dispatched")
        }

        val method = placeSystemCall(context, displayName, dialNumber, speakerphone)
        return JSONObject()
            .put("success", true)
            .put("operation", "phone.call")
            .put("target", clean)
            .put("resolved_name", displayName)
            .put("phone_number", dialNumber)
            .put("speakerphone", speakerphone)
            .put("method", method)
            .put("status", "dispatched")
            .put("message", "Calling $displayName ($dialNumber)" + if (speakerphone) " on speakerphone." else ".")
    }

    @SuppressLint("MissingPermission")
    fun placeSystemCall(
        context: Context,
        displayName: String,
        dialNumber: String,
        speakerphone: Boolean,
        allowFullScreenFallback: Boolean = true
    ): String {
        val telUri = Uri.fromParts("tel", dialNumber, null)

        // 1) Preferred on Android 15: TelecomManager.placeCall works from background services
        // and natively supports EXTRA_START_CALL_WITH_SPEAKERPHONE.
        val telecomError = runCatching {
            val tm = context.getSystemService(Context.TELECOM_SERVICE) as? TelecomManager
                ?: throw IllegalStateException("telecom_unavailable")
            val extras = Bundle().apply {
                putBoolean(TelecomManager.EXTRA_START_CALL_WITH_SPEAKERPHONE, speakerphone)
            }
            tm.placeCall(telUri, extras)
            if (speakerphone) scheduleSpeakerphoneBoost(context)
            return "telecom_manager"
        }.exceptionOrNull()
        if (telecomError != null) {
            Log.w(TAG, "TelecomManager.placeCall failed (${telecomError.javaClass.simpleName}): ${telecomError.message}")
        }

        // 2) Fallback: ACTION_CALL with FLAG_ACTIVITY_NEW_TASK.
        val actionCallError = runCatching {
            val intent = Intent(Intent.ACTION_CALL, telUri).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                if (speakerphone) {
                    putExtra(TelecomManager.EXTRA_START_CALL_WITH_SPEAKERPHONE, true)
                }
            }
            context.startActivity(intent)
            if (speakerphone) scheduleSpeakerphoneBoost(context)
            return "action_call"
        }.exceptionOrNull()
        if (actionCallError != null) {
            Log.w(TAG, "ACTION_CALL failed (${actionCallError.javaClass.simpleName}): ${actionCallError.message}")
        }

        // 3) Android 15 background launch fallback: high-priority full-screen intent notification
        // that launches CallLaunchActivity to execute the call from a foreground Activity.
        if (allowFullScreenFallback) {
            val fsiError = runCatching {
                postFullScreenCallLaunch(context, displayName, dialNumber, speakerphone)
                return "full_screen_intent"
            }.exceptionOrNull()
            if (fsiError != null) {
                Log.e(TAG, "Full-screen intent fallback failed: ${fsiError.message}")
            }
        }

        throw IOException("call_launch_failed")
    }

    private fun postFullScreenCallLaunch(
        context: Context,
        displayName: String,
        dialNumber: String,
        speakerphone: Boolean
    ) {
        val nm = context.getSystemService(NotificationManager::class.java)
            ?: throw IOException("notification_manager_unavailable")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(
                    CALL_LAUNCH_CHANNEL_ID,
                    "Simmu Call Launcher",
                    NotificationManager.IMPORTANCE_HIGH
                ).apply {
                    description = "Launches outgoing phone calls requested via Simmu"
                    lockscreenVisibility = android.app.Notification.VISIBILITY_PUBLIC
                }
            )
        }
        val launchIntent = Intent(context, CallLaunchActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            putExtra(CallLaunchActivity.EXTRA_DISPLAY_NAME, displayName)
            putExtra(CallLaunchActivity.EXTRA_PHONE_NUMBER, dialNumber)
            putExtra(CallLaunchActivity.EXTRA_SPEAKERPHONE, speakerphone)
        }
        val pi = PendingIntent.getActivity(
            context,
            CALL_LAUNCH_NOTIFICATION_ID,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notification = NotificationCompat.Builder(context, CALL_LAUNCH_CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_simmu)
            .setContentTitle("Calling $displayName")
            .setContentText("Tap to place call to $dialNumber")
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setCategory(NotificationCompat.CATEGORY_CALL)
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setAutoCancel(true)
            .setTimeoutAfter(15_000L)
            .setContentIntent(pi)
            .setFullScreenIntent(pi, true)
            .build()
        nm.notify(CALL_LAUNCH_NOTIFICATION_ID, notification)
    }

    @Suppress("DEPRECATION")
    private fun scheduleSpeakerphoneBoost(context: Context) {
        val handler = Handler(Looper.getMainLooper())
        val enable = Runnable {
            runCatching {
                val am = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return@runCatching
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    val speaker = am.availableCommunicationDevices
                        .firstOrNull { it.type == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER }
                    if (speaker != null) am.setCommunicationDevice(speaker)
                }
                am.isSpeakerphoneOn = true
            }
        }
        handler.postDelayed(enable, 1500L)
        handler.postDelayed(enable, 3000L)
    }

    fun isPhoneNumber(raw: String): Boolean {
        val trimmed = raw.trim()
        if (trimmed.isEmpty()) return false
        if (trimmed.any { it.isLetter() }) return false
        val digits = trimmed.count { it.isDigit() }
        val allowedChars = trimmed.all { it.isDigit() || it in "+ -().*#" }
        return allowedChars && digits >= 3
    }

    fun normalizeDialNumber(raw: String): String {
        val cleaned = buildString {
            raw.trim().forEachIndexed { idx, ch ->
                when {
                    ch.isDigit() || ch == '*' || ch == '#' -> append(ch)
                    ch == '+' && idx == 0 -> append(ch)
                    ch == '+' && isEmpty() -> append(ch)
                }
            }
        }
        return cleaned
    }

    private fun resolveTarget(context: Context, rawTarget: String): Pair<String, String> {
        if (isPhoneNumber(rawTarget)) {
            val number = normalizeDialNumber(rawTarget)
            if (number.count { it.isDigit() } >= 3) {
                return number to number
            }
        }

        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS)
            != PackageManager.PERMISSION_GRANTED
        ) {
            throw IOException("missing_contacts_permission")
        }

        val cleanedQuery = rawTarget.lowercase()
            .replace(Regex("^(?:my |the |to |call |phone |dial )+"), "")
            .replace(Regex("[^a-z0-9\\s]"), " ")
            .replace(Regex("\\s+"), " ")
            .trim()
        if (cleanedQuery.isBlank()) throw IOException("contact_not_found")

        val queryTokens = cleanedQuery.split(" ").filter { it.length >= 2 }

        // Pass 1: fast ContactsContract filter URI
        val filterUri = Uri.withAppendedPath(
            ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI,
            Uri.encode(rawTarget.trim())
        )
        queryBestContact(context, filterUri, cleanedQuery, queryTokens)?.let { return it }

        // Pass 2: full phone contacts scan with fuzzy token scoring
        queryBestContact(
            context,
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            cleanedQuery,
            queryTokens
        )?.let { return it }

        throw IOException("contact_not_found")
    }

    private fun queryBestContact(
        context: Context,
        uri: Uri,
        cleanedQuery: String,
        queryTokens: List<String>
    ): Pair<String, String>? {
        val projection = arrayOf(
            ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
            ContactsContract.CommonDataKinds.Phone.NUMBER
        )
        context.contentResolver.query(uri, projection, null, null, null)?.use { cursor ->
            val nameIdx = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
            val numIdx = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER)
            if (nameIdx < 0 || numIdx < 0) return null

            var best: Pair<String, String>? = null
            var bestScore = 0

            while (cursor.moveToNext()) {
                val name = cursor.getString(nameIdx)?.trim().orEmpty()
                val rawNum = cursor.getString(numIdx)?.trim().orEmpty()
                if (name.isBlank() || rawNum.isBlank()) continue
                val dialNum = normalizeDialNumber(rawNum)
                if (dialNum.count { it.isDigit() } < 3) continue

                val normName = name.lowercase()
                    .replace(Regex("[^a-z0-9\\s]"), " ")
                    .replace(Regex("\\s+"), " ")
                    .trim()

                if (normName == cleanedQuery) {
                    return name to dialNum
                }

                var score = 0
                if (normName.startsWith(cleanedQuery)) score += 16
                if (normName.contains(cleanedQuery)) score += 10
                if (cleanedQuery.contains(normName) && normName.length >= 3) score += 8
                val nameTokens = normName.split(" ").filter { it.isNotBlank() }
                var matchedTokens = 0
                for (tok in queryTokens) {
                    if (nameTokens.any { it == tok }) {
                        score += 6
                        matchedTokens++
                    } else if (normName.contains(tok)) {
                        score += 3
                        matchedTokens++
                    }
                }
                val minTokensNeeded = if (queryTokens.size <= 1) 1 else (queryTokens.size + 1) / 2
                val fullMatch = normName.contains(cleanedQuery) || (cleanedQuery.contains(normName) && normName.length >= 4)
                if ((fullMatch || matchedTokens >= minTokensNeeded) && score > bestScore) {
                    bestScore = score
                    best = name to dialNum
                }
            }
            return if (bestScore > 0) best else null
        }
        return null
    }
}
