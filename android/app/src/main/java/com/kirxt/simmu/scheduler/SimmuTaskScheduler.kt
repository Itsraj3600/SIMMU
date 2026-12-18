package com.kirxt.simmu.scheduler

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.ContactsContract
import android.telephony.SmsManager
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.kirxt.simmu.AndroidDeviceActions
import com.kirxt.simmu.DeviceActionOutcome
import com.kirxt.simmu.PendingPhoneAction
import com.kirxt.simmu.R
import com.kirxt.simmu.data.SimmuApiClient
import com.kirxt.simmu.sdcp.SdcpPhoneCallHandler
import com.kirxt.simmu.security.TokenStore
import com.kirxt.simmu.voice.SimmuCallAgentService
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/**
 * Native, self-sufficient on-device scheduler for Simmu.
 * Schedules calls, AI voice calls, SMS, WhatsApp messages, emails, and commands
 * using Android AlarmManager without depending on third-party bots.
 */
object SimmuTaskScheduler {
    const val EXTRA_TASK_ID = "simmu_scheduled_task_id"
    private const val CHANNEL_ID = "simmu_scheduler_channel"

    private val FUTURE_TIME_HINT = Regex(
        "(?i)\\b(schedule|tomorrow|tonight|later today|next\\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|week)|on\\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|in\\s+\\d+\\s+(?:sec(?:ond)?s?|min(?:ute)?s?|hours?|hrs?|days?)|after\\s+\\d+\\s+(?:sec(?:ond)?s?|min(?:ute)?s?|hours?|hrs?|days?)|at\\s+\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?|\\d{1,2}(?::\\d{2})?\\s*(?:am|pm))\\b"
    )

    fun hasSchedulingIntent(raw: String): Boolean {
        val lower = raw.lowercase()
        if (lower.startsWith("schedule ") || lower.contains(" schedule ") || lower.startsWith("remind me ")) {
            return true
        }
        return FUTURE_TIME_HINT.containsMatchIn(raw) &&
            Regex("(?i)\\b(call|phone|dial|text|sms|message|whatsapp|email|mail|send|remind|run|update)\\b").containsMatchIn(raw)
    }

    /**
     * Intercepts natural language scheduling requests BEFORE immediate actions run,
     * so "call Mom using fo at 10 am tomorrow" is scheduled instead of dialed immediately.
     */
    fun tryScheduleFromNaturalText(context: Context, raw: String): DeviceActionOutcome? {
        if (!hasSchedulingIntent(raw)) return null
        val triggerAtMs = parseTriggerTime(raw) ?: return null

        // Strip polite prefixes, time phrases, and "using fo / via fo" so Simmu owns the task cleanly
        val cleaned = raw.trim()
            .replace(Regex("(?i)^(hey |hi )?simmu[, ]*"), "")
            .replace(Regex("(?i)^(please |can you |could you |would you |will you )+"), "")
            .replace(Regex("(?i)^(schedule|set up|plan|arrange)\\s+(?:a\\s+|an\\s+|to\\s+)?"), "")
            .replace(Regex("(?i)\\b(?:using|via|with|through|by)\\s+(?:wajo\\s+)?fo\\b"), "")
            .replace(Regex("(?i)\\b(?:for\\s+)?(?:tomorrow|today|tonight)\\b"), "")
            .replace(Regex("(?i)\\b(?:on|next)\\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\\b"), "")
            .replace(Regex("(?i)\\b(?:in|after)\\s+\\d+\\s+(?:sec(?:ond)?s?|min(?:ute)?s?|hours?|hrs?|days?)\\b"), "")
            .replace(Regex("(?i)\\b(?:at|for)\\s+\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)?\\b"), "")
            .replace(Regex("(?i)\\b\\d{1,2}(?::\\d{2})?\\s*(?:am|pm)\\b"), "")
            .replace(Regex("(?i)\\b(morning|afternoon|evening|night)\\b"), "")
            .replace(Regex("\\s+"), " ")
            .trim()
            .trimEnd('.', ',', '!', '?')

        val lower = cleaned.lowercase()

        // 1) Email
        val emailMatch = Regex("(?i)^(?:send\\s+(?:an?\\s+)?)?(?:email|mail)\\s+(?:to\\s+)?([^\\s,]+@[^\\s,]+|[a-zA-Z][a-zA-Z0-9 .'-]{1,35}?)(?:\\s+(?:about|subject|saying|that|:|-)\\s*(.+))?$")
            .find(cleaned)
        if (emailMatch != null && Regex("(?i)\\b(email|mail)\\b").containsMatchIn(lower)) {
            val target = emailMatch.groupValues[1].trim()
            val body = emailMatch.groupValues[2].trim().ifBlank { "Scheduled email to $target" }
            val resolvedEmail = if (target.contains("@")) target else resolveContactEmail(context, target).orEmpty()
            val task = scheduleTask(
                context = context,
                kind = ScheduledTaskKind.EMAIL,
                target = target,
                resolvedAddress = resolvedEmail,
                subject = "Message from Kirat",
                body = body,
                triggerAtMs = triggerAtMs
            )
            return DeviceActionOutcome.Completed(buildConfirmationText(task))
        }

        // 2) WhatsApp
        if (lower.contains("whatsapp")) {
            val waMatch = Regex("(?i)^(?:send\\s+(?:a\\s+)?)?(?:whatsapp(?:\\s+message)?|message\\s+on\\s+whatsapp)\\s+(?:to\\s+)?(.+?)(?:\\s+(?:saying|that|:|-)\\s+(.+))?$")
                .find(cleaned)
                ?: Regex("(?i)^(?:send|message|text)\\s+(.+?)\\s+to\\s+(.+?)\\s+on\\s+whatsapp$").find(cleaned)
            if (waMatch != null) {
                val isReverse = cleaned.lowercase().endsWith("on whatsapp")
                val target = (if (isReverse) waMatch.groupValues[2] else waMatch.groupValues[1]).trim()
                val body = (if (isReverse) waMatch.groupValues[1] else waMatch.groupValues[2]).trim().ifBlank { "Hi!" }
                val phone = resolveContactPhone(context, target).orEmpty()
                val task = scheduleTask(
                    context = context,
                    kind = ScheduledTaskKind.WHATSAPP,
                    target = target,
                    resolvedAddress = phone,
                    body = body,
                    triggerAtMs = triggerAtMs
                )
                return DeviceActionOutcome.Completed(buildConfirmationText(task))
            }
        }

        // 3) SMS / Text
        val smsMatch = Regex("(?i)^(?:send\\s+(?:an?\\s+)?)?(?:sms|text|message)(?:\\s+message)?\\s+(?:to\\s+)?(.+?)(?:\\s+(?:saying|that|:|-)\\s+(.+))?$")
            .find(cleaned)
        if (smsMatch != null && !lower.contains("whatsapp") && !lower.contains("email")) {
            val targetAndMaybeBody = smsMatch.groupValues[1].trim()
            val explicitBody = smsMatch.groupValues[2].trim()
            val target: String
            val body: String
            if (explicitBody.isNotBlank()) {
                target = targetAndMaybeBody
                body = explicitBody
            } else {
                val parts = targetAndMaybeBody.split(" ")
                target = parts.firstOrNull().orEmpty()
                body = parts.drop(1).joinToString(" ").ifBlank { "Hi!" }
            }
            if (target.isNotBlank()) {
                val phone = resolveContactPhone(context, target).orEmpty()
                val task = scheduleTask(
                    context = context,
                    kind = ScheduledTaskKind.SMS,
                    target = target,
                    resolvedAddress = phone,
                    body = body,
                    triggerAtMs = triggerAtMs
                )
                return DeviceActionOutcome.Completed(buildConfirmationText(task))
            }
        }

        // 4) Call (Direct or AI Call Agent)
        val callMatch = Regex("(?i)^(?:make\\s+a\\s+)?(?:call|phone|dial)\\s+(?:to\\s+)?(.+)$").find(cleaned)
        if (callMatch != null) {
            val rest = callMatch.groupValues[1].trim()
            val goalSplit = Regex("(?i)^(.+?)\\s+(?:and\\s+|to\\s+|about\\s+|regarding\\s+)(.+)$").find(rest)
            val target = (goalSplit?.groupValues?.get(1) ?: rest).trim()
            val goal = goalSplit?.groupValues?.get(2)?.trim().orEmpty()
            val phone = resolveContactPhone(context, target).orEmpty()
            val kind = if (goal.isNotBlank()) ScheduledTaskKind.CALL_AGENT else ScheduledTaskKind.CALL
            val task = scheduleTask(
                context = context,
                kind = kind,
                target = target,
                resolvedAddress = phone,
                subject = goal,
                body = goal.ifBlank { "Scheduled call to $target" },
                triggerAtMs = triggerAtMs
            )
            return DeviceActionOutcome.Completed(buildConfirmationText(task))
        }

        // 5) Reminder / General Scheduled Command
        val remindMatch = Regex("(?i)^(?:remind\\s+me\\s+(?:to\\s+)?|set\\s+a\\s+reminder\\s+(?:to\\s+)?)(.+)$").find(cleaned)
        if (remindMatch != null || raw.lowercase().startsWith("schedule ")) {
            val commandText = (remindMatch?.groupValues?.get(1) ?: cleaned).trim()
            if (commandText.isNotBlank()) {
                val task = scheduleTask(
                    context = context,
                    kind = ScheduledTaskKind.COMMAND,
                    target = "Simmu",
                    body = commandText,
                    triggerAtMs = triggerAtMs
                )
                return DeviceActionOutcome.Completed(buildConfirmationText(task))
            }
        }

        return null
    }

    fun scheduleTask(
        context: Context,
        kind: ScheduledTaskKind,
        target: String,
        resolvedAddress: String = "",
        subject: String = "",
        body: String = "",
        triggerAtMs: Long
    ): ScheduledTask {
        val safeTrigger = maxOf(triggerAtMs, System.currentTimeMillis() + 5_000L)
        val resolved = resolvedAddress.ifBlank {
            when (kind) {
                ScheduledTaskKind.CALL, ScheduledTaskKind.CALL_AGENT, ScheduledTaskKind.SMS, ScheduledTaskKind.WHATSAPP ->
                    resolveContactPhone(context, target).orEmpty()
                ScheduledTaskKind.EMAIL ->
                    if (target.contains("@")) target else resolveContactEmail(context, target).orEmpty()
                ScheduledTaskKind.COMMAND -> ""
            }
        }
        val task = ScheduledTask(
            kind = kind,
            target = target.ifBlank { "Simmu" },
            resolvedAddress = resolved,
            subject = subject,
            body = body,
            triggerAtMs = safeTrigger
        )
        ScheduledTaskStore.upsert(context, task)
        scheduleAlarm(context, task)
        return task
    }

    fun scheduleAlarm(context: Context, task: ScheduledTask) {
        val am = context.getSystemService(Context.ALARM_SERVICE) as? AlarmManager ?: return
        val pi = buildPendingIntent(context, task.id)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                if (am.canScheduleExactAlarms()) {
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, task.triggerAtMs, pi)
                } else {
                    am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, task.triggerAtMs, pi)
                }
            } else {
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, task.triggerAtMs, pi)
            }
        } catch (_: SecurityException) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, task.triggerAtMs, pi)
        }
    }

    fun cancelTask(context: Context, taskId: String) {
        val am = context.getSystemService(Context.ALARM_SERVICE) as? AlarmManager
        am?.cancel(buildPendingIntent(context, taskId))
        ScheduledTaskStore.updateStatus(context, taskId, ScheduledTask.STATUS_CANCELLED, "Cancelled by Kirat")
    }

    fun rescheduleAllPending(context: Context) {
        val now = System.currentTimeMillis()
        ScheduledTaskStore.loadAll(context)
            .filter { it.status == ScheduledTask.STATUS_SCHEDULED }
            .forEach { task ->
                if (task.triggerAtMs > now - 60_000L) {
                    scheduleAlarm(context, task)
                }
            }
    }

    fun executeTaskNow(context: Context, task: ScheduledTask): String {
        val outcome = try {
            when (task.kind) {
                ScheduledTaskKind.CALL -> {
                    val number = task.resolvedAddress.ifBlank { resolveContactPhone(context, task.target).orEmpty() }
                    if (number.isBlank()) {
                        "Could not find phone number for ${task.target}."
                    } else if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
                        "CALL_PHONE permission missing to call ${task.target}."
                    } else {
                        SdcpPhoneCallHandler.placeSystemCall(context, task.target, number, speakerphone = false)
                        "Placed scheduled call to ${task.target} ($number)."
                    }
                }
                ScheduledTaskKind.CALL_AGENT -> {
                    val target = task.resolvedAddress.ifBlank { task.target }
                    val intent = Intent(context, SimmuCallAgentService::class.java).apply {
                        putExtra(SimmuCallAgentService.EXTRA_TARGET, target)
                        putExtra(SimmuCallAgentService.EXTRA_GOAL, task.body.ifBlank { task.subject })
                    }
                    ContextCompat.startForegroundService(context, intent)
                    "Started Simmu Call Agent for ${task.target}: ${task.body.ifBlank { task.subject }}"
                }
                ScheduledTaskKind.SMS -> {
                    val number = task.resolvedAddress.ifBlank { resolveContactPhone(context, task.target).orEmpty() }
                    if (number.isBlank()) {
                        "Could not find phone number for ${task.target}."
                    } else if (ContextCompat.checkSelfPermission(context, Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED) {
                        val smsManager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                            context.getSystemService(SmsManager::class.java)
                        } else {
                            @Suppress("DEPRECATION")
                            SmsManager.getDefault()
                        }
                        if (smsManager != null) {
                            val parts = smsManager.divideMessage(task.body)
                            if (parts.size > 1) smsManager.sendMultipartTextMessage(number, null, parts, null, null)
                            else smsManager.sendTextMessage(number, null, task.body, null, null)
                            "Sent scheduled SMS to ${task.target} ($number)."
                        } else {
                            "SMS service unavailable."
                        }
                    } else {
                        val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + Uri.encode(number)))
                            .putExtra("sms_body", task.body)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        context.startActivity(intent)
                        "Opened Messages with scheduled text to ${task.target}."
                    }
                }
                ScheduledTaskKind.WHATSAPP -> {
                    val number = task.resolvedAddress.ifBlank { resolveContactPhone(context, task.target).orEmpty() }
                    if (number.isBlank()) {
                        "Could not find phone number for ${task.target}."
                    } else {
                        AndroidDeviceActions.executeConfirmed(
                            context,
                            PendingPhoneAction.SendWhatsApp(task.target, number, task.body)
                        )
                    }
                }
                ScheduledTaskKind.EMAIL -> {
                    val recipient = task.resolvedAddress.ifBlank { task.target }
                    val token = TokenStore(context).getToken()
                    if (!token.isNullOrBlank()) {
                        runCatching {
                            val res = SimmuApiClient.chat(
                                token = token,
                                message = "Send an email immediately to $recipient with subject \"${task.subject.ifBlank { "Message from Kirat" }}\" and body: ${task.body}",
                                conversationId = null,
                                allowCloud = true,
                                mode = "fast",
                                provider = "auto"
                            )
                            "Scheduled email dispatched to $recipient: ${res.text.take(140)}"
                        }.getOrElse {
                            openEmailIntent(context, recipient, task.subject, task.body)
                        }
                    } else {
                        openEmailIntent(context, recipient, task.subject, task.body)
                    }
                }
                ScheduledTaskKind.COMMAND -> {
                    val local = AndroidDeviceActions.execute(context, task.body)
                    if (local != null) {
                        local
                    } else {
                        val token = TokenStore(context).getToken()
                        if (!token.isNullOrBlank()) {
                            runCatching {
                                val res = SimmuApiClient.chat(
                                    token = token,
                                    message = task.body,
                                    conversationId = null,
                                    allowCloud = true,
                                    mode = "fast",
                                    provider = "auto"
                                )
                                res.text.take(200)
                            }.getOrElse { "Reminder: ${task.body}" }
                        } else {
                            "Reminder: ${task.body}"
                        }
                    }
                }
            }
        } catch (e: Exception) {
            ScheduledTaskStore.updateStatus(context, task.id, ScheduledTask.STATUS_FAILED, e.message ?: "Execution error")
            postNotification(context, "Scheduled ${task.kind.label} failed", "${task.target}: ${e.message ?: "error"}")
            return "Failed: ${e.message ?: "error"}"
        }

        val failed = outcome.startsWith("Could not", ignoreCase = true) || outcome.contains("permission missing", ignoreCase = true)
        ScheduledTaskStore.updateStatus(
            context,
            task.id,
            if (failed) ScheduledTask.STATUS_FAILED else ScheduledTask.STATUS_COMPLETED,
            outcome
        )
        postNotification(context, "Simmu · ${task.kind.label}", outcome)
        return outcome
    }

    private fun openEmailIntent(context: Context, recipient: String, subject: String, body: String): String {
        val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:" + Uri.encode(recipient))).apply {
            putExtra(Intent.EXTRA_SUBJECT, subject.ifBlank { "Message from Kirat" })
            putExtra(Intent.EXTRA_TEXT, body)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
        return "Opened Email app pre-filled for $recipient."
    }

    /**
     * Parses natural-language or ISO-8601 date/time strings into epoch milliseconds.
     */
    fun parseTriggerTime(raw: String, nowMs: Long = System.currentTimeMillis()): Long? {
        val trimmed = raw.trim()
        // 1) ISO-8601: 2026-12-07T10:00 or 2026-12-07 10:00:00
        val iso = Regex("(\\d{4})-(\\d{2})-(\\d{2})[T ](\\d{2}):(\\d{2})(?::(\\d{2}))?").find(trimmed)
        if (iso != null) {
            val cal = Calendar.getInstance().apply {
                set(Calendar.YEAR, iso.groupValues[1].toInt())
                set(Calendar.MONTH, iso.groupValues[2].toInt() - 1)
                set(Calendar.DAY_OF_MONTH, iso.groupValues[3].toInt())
                set(Calendar.HOUR_OF_DAY, iso.groupValues[4].toInt())
                set(Calendar.MINUTE, iso.groupValues[5].toInt())
                set(Calendar.SECOND, iso.groupValues[6].toIntOrNull() ?: 0)
                set(Calendar.MILLISECOND, 0)
            }
            return cal.timeInMillis
        }

        val lower = trimmed.lowercase(Locale.US)

        // 2) Relative duration: "in 15 minutes", "after 2 hours", "in 1 day"
        val rel = Regex("\\b(?:in|after)\\s+(\\d+)\\s+(sec(?:ond)?s?|min(?:ute)?s?|hours?|hrs?|days?)\\b").find(lower)
        if (rel != null) {
            val amount = rel.groupValues[1].toLongOrNull() ?: return null
            val unit = rel.groupValues[2]
            val deltaMs = when {
                unit.startsWith("sec") -> amount * 1_000L
                unit.startsWith("min") -> amount * 60_000L
                unit.startsWith("h") -> amount * 3_600_000L
                unit.startsWith("d") -> amount * 86_400_000L
                else -> return null
            }
            return nowMs + deltaMs
        }

        // 3) Day + clock time: "tomorrow at 10 am", "at 10:30 pm tomorrow", "on monday at 9 am", "at 6 pm"
        val cal = Calendar.getInstance().apply { timeInMillis = nowMs }
        var hasDayModifier = false
        var hasTimeModifier = false

        when {
            lower.contains("tomorrow") -> {
                cal.add(Calendar.DAY_OF_YEAR, 1)
                hasDayModifier = true
            }
            lower.contains("today") || lower.contains("tonight") -> {
                hasDayModifier = true
            }
            else -> {
                val dayMatch = Regex("\\b(?:on|next)?\\s*(sunday|monday|tuesday|wednesday|thursday|friday|saturday)\\b").find(lower)
                if (dayMatch != null) {
                    val targetDow = when (dayMatch.groupValues[1]) {
                        "sunday" -> Calendar.SUNDAY
                        "monday" -> Calendar.MONDAY
                        "tuesday" -> Calendar.TUESDAY
                        "wednesday" -> Calendar.WEDNESDAY
                        "thursday" -> Calendar.THURSDAY
                        "friday" -> Calendar.FRIDAY
                        else -> Calendar.SATURDAY
                    }
                    var diff = (targetDow - cal.get(Calendar.DAY_OF_WEEK) + 7) % 7
                    if (diff == 0) diff = 7
                    cal.add(Calendar.DAY_OF_YEAR, diff)
                    hasDayModifier = true
                }
            }
        }

        val clockMatch = Regex("\\b(?:at\\s+)?(\\d{1,2})(?::(\\d{2}))?\\s*(am|pm)\\b").find(lower)
            ?: Regex("\\bat\\s+(\\d{1,2})(?::(\\d{2}))?\\b").find(lower)

        if (clockMatch != null) {
            var hour = clockMatch.groupValues[1].toIntOrNull() ?: return null
            val minute = clockMatch.groupValues[2].toIntOrNull() ?: 0
            val ampm = clockMatch.groupValues.getOrNull(3).orEmpty()
            if (minute !in 0..59) return null
            if (ampm == "pm" && hour in 1..11) hour += 12
            else if (ampm == "am" && hour == 12) hour = 0
            else if (ampm.isBlank() && lower.contains("tonight") && hour in 1..11) hour += 12
            if (hour !in 0..23) return null
            cal.set(Calendar.HOUR_OF_DAY, hour)
            cal.set(Calendar.MINUTE, minute)
            cal.set(Calendar.SECOND, 0)
            cal.set(Calendar.MILLISECOND, 0)
            hasTimeModifier = true
        } else if (hasDayModifier) {
            val defaultHour = when {
                lower.contains("morning") -> 9
                lower.contains("afternoon") -> 14
                lower.contains("evening") -> 18
                lower.contains("night") || lower.contains("tonight") -> 21
                else -> 9
            }
            cal.set(Calendar.HOUR_OF_DAY, defaultHour)
            cal.set(Calendar.MINUTE, 0)
            cal.set(Calendar.SECOND, 0)
            cal.set(Calendar.MILLISECOND, 0)
            hasTimeModifier = true
        }

        if (!hasTimeModifier) return null
        if (!hasDayModifier && cal.timeInMillis <= nowMs + 10_000L) {
            cal.add(Calendar.DAY_OF_YEAR, 1)
        }
        return cal.timeInMillis
    }

    fun formatTime(epochMs: Long): String {
        val fmt = SimpleDateFormat("EEE, MMM d 'at' h:mm a", Locale.getDefault())
        return fmt.format(Date(epochMs))
    }

    fun buildConfirmationText(task: ScheduledTask): String {
        val whenStr = formatTime(task.triggerAtMs)
        return when (task.kind) {
            ScheduledTaskKind.CALL ->
                "Scheduled a call to ${task.target}${if (task.resolvedAddress.isNotBlank()) " (${task.resolvedAddress})" else ""} for $whenStr. I won't dial right now — I'll handle it automatically at that time, Kirat."
            ScheduledTaskKind.CALL_AGENT ->
                "Scheduled an AI voice call to ${task.target} for $whenStr (Goal: ${task.body}). I'll take care of it automatically, Kirat."
            ScheduledTaskKind.SMS ->
                "Scheduled an SMS to ${task.target} for $whenStr: \"${task.body}\". I'll send it automatically."
            ScheduledTaskKind.WHATSAPP ->
                "Scheduled a WhatsApp message to ${task.target} for $whenStr: \"${task.body}\". I'll send it automatically."
            ScheduledTaskKind.EMAIL ->
                "Scheduled an email to ${task.resolvedAddress.ifBlank { task.target }} for $whenStr."
            ScheduledTaskKind.COMMAND ->
                "Scheduled for $whenStr: \"${task.body}\"."
        }
    }

    private fun buildPendingIntent(context: Context, taskId: String): PendingIntent {
        val intent = Intent(context, ScheduledTaskReceiver::class.java).apply {
            action = "com.kirxt.simmu.ACTION_RUN_SCHEDULED_TASK"
            putExtra(EXTRA_TASK_ID, taskId)
        }
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        return PendingIntent.getBroadcast(context, taskId.hashCode(), intent, flags)
    }

    private fun postNotification(context: Context, title: String, body: String) {
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(CHANNEL_ID, "Simmu Scheduled Tasks", NotificationManager.IMPORTANCE_HIGH)
            nm.createNotificationChannel(ch)
        }
        val notif = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_simmu)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(NotificationCompat.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .build()
        runCatching { nm.notify((System.currentTimeMillis() % 100000).toInt(), notif) }
    }

    private fun resolveContactPhone(context: Context, query: String): String? {
        val digits = query.filter { it.isDigit() || it == '+' }
        if (digits.length >= 7 && query.all { it.isDigit() || it in "+ -()." }) return digits
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) return null
        val uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(query))
        return runCatching {
            context.contentResolver.query(uri, arrayOf(ContactsContract.CommonDataKinds.Phone.NUMBER), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0)?.filter { it.isDigit() || it == '+' } else null
            }
        }.getOrNull()
    }

    private fun resolveContactEmail(context: Context, query: String): String? {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) return null
        val uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Email.CONTENT_FILTER_URI, Uri.encode(query))
        return runCatching {
            context.contentResolver.query(uri, arrayOf(ContactsContract.CommonDataKinds.Email.ADDRESS), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0)?.trim() else null
            }
        }.getOrNull()
    }
}
