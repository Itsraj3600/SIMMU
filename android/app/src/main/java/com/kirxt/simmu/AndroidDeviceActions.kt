package com.kirxt.simmu

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.provider.AlarmClock
import android.provider.ContactsContract
import android.provider.Settings
import android.telephony.SmsManager
import android.view.KeyEvent
import androidx.core.content.ContextCompat
import com.kirxt.simmu.agent.SimmuUiAgentService
import com.kirxt.simmu.agent.UiAutomationTaskType
import com.kirxt.simmu.security.RiskPolicyStore

sealed class PendingPhoneAction {
    abstract val title: String
    abstract val summary: String
    abstract val impact: String

    data class PlaceCall(
        val displayName: String,
        val phoneNumber: String
    ) : PendingPhoneAction() {
        override val title = "Confirm phone call"
        override val summary = "Call $displayName ($phoneNumber)"
        override val impact = "Simmu will place a live phone call directly using your Galaxy S24 SIM."
    }

    data class SendSms(
        val displayName: String,
        val phoneNumber: String,
        val body: String,
        val directSendAllowed: Boolean
    ) : PendingPhoneAction() {
        override val title = if (directSendAllowed) "Confirm direct SMS" else "Confirm SMS (Messages app)"
        override val summary = "Text $displayName ($phoneNumber): \"$body\""
        override val impact = if (directSendAllowed) {
            "Simmu will send this SMS directly from your phone number. Sent messages cannot be unsent."
        } else {
            "Direct SMS permission is blocked by Android Restricted Settings. Approving will open Messages pre-filled, or allow Restricted Settings in App Info."
        }
    }

    data class SendWhatsApp(
        val displayName: String,
        val phoneNumber: String,
        val body: String
    ) : PendingPhoneAction() {
        override val title = "Confirm WhatsApp message"
        override val summary = "WhatsApp $displayName ($phoneNumber): \"$body\""
        override val impact = if (SimmuUiAgentService.isConnected) {
            "Simmu will open WhatsApp to $displayName and automatically tap Send."
        } else {
            "Simmu will open WhatsApp to $displayName with your message pre-filled (enable Simmu Action Agent in Settings to auto-tap Send)."
        }
    }
}

sealed class DeviceActionOutcome {
    data object NotLocal : DeviceActionOutcome()
    data class Completed(val message: String) : DeviceActionOutcome()
    data class NeedsConfirmation(val action: PendingPhoneAction) : DeviceActionOutcome()
    data class NeedsPermission(
        val permissions: List<String>,
        val reason: String,
        val pendingCommand: String,
        val mayNeedRestrictedSettings: Boolean = false
    ) : DeviceActionOutcome()
}

/** Universal allow-listed local phone & screen actions respecting RiskPolicyStore. */
object AndroidDeviceActions {
    private val REMOTE_DEVICE_GUARD = Regex(
        "\\b(kirats?\\s*pc|my\\s+pc|on\\s+pc|laptop|desktop|windows|homelab|server|chromecast|android\\s*tv|living\\s*room\\s*tv|on\\s+tv)\\b",
        RegexOption.IGNORE_CASE
    )

    fun execute(context: Context, raw: String): String? {
        return when (val outcome = planOrExecute(context, raw)) {
            DeviceActionOutcome.NotLocal -> null
            is DeviceActionOutcome.Completed -> outcome.message
            is DeviceActionOutcome.NeedsConfirmation -> executeConfirmed(context, outcome.action)
            is DeviceActionOutcome.NeedsPermission -> outcome.reason
        }
    }

    fun planOrExecute(context: Context, raw: String): DeviceActionOutcome {
        if (REMOTE_DEVICE_GUARD.containsMatchIn(raw)) {
            return DeviceActionOutcome.NotLocal
        }
        val policy = RiskPolicyStore.load(context)
        val normalized = raw.trim().lowercase()
            .replace(Regex("[’']"), "")
            .replace(Regex("\\s+"), " ")

        if (normalized in setOf("what can you do on my phone", "what can you do with my phone", "what phone controls do you have", "show phone capabilities")) {
            return DeviceActionOutcome.Completed(
                "Hey Kirat! I can open any app, install apps from Play Store, play songs on YouTube, message people on WhatsApp or SMS, place direct calls, tap/type/scroll inside any app (with Simmu Action Agent), control flashlight/volume/media/alarms/settings, and check battery."
            )
        }

        if (normalized.matches(Regex("^(turn )?(on|enable) (the )?(flashlight|torch)$")) ||
            normalized.matches(Regex("^(flashlight|torch) on$"))) return setFlashlight(context, true, raw)
        if (normalized.matches(Regex("^(turn )?(off|disable) (the )?(flashlight|torch)$")) ||
            normalized.matches(Regex("^(flashlight|torch) off$"))) return setFlashlight(context, false, raw)

        val command = normalized
            .replace(Regex("^(hey |hi )?simmu[, ]*"), "")
            .replace(Regex("^(please |can you |could you |would you |will you )+"), "")
            .replace(Regex("[,.!?]+$"), "")
            .trim()

        val rawPreservingCase = raw.trim()
            .replace(Regex("^(?i)(hey |hi )?simmu[, ]*"), "")
            .replace(Regex("^(?i)(please |can you |could you |would you |will you )+"), "")
            .trim()

        // Native autonomous scheduler: intercept future-scheduled calls, SMS, WhatsApp, emails, or commands
        // BEFORE immediate action matchers so Simmu never dials or sends right away when asked to schedule!
        com.kirxt.simmu.scheduler.SimmuTaskScheduler.tryScheduleFromNaturalText(context, raw)?.let { return it }

        // Universal on-screen actions ("tap ...", "type ...", "scroll down", "go back", "go home")
        parseScreenCommand(rawPreservingCase)?.let { return DeviceActionOutcome.Completed(it) }

        // Tier 2: WhatsApp message
        parseWhatsAppCommand(context, rawPreservingCase, raw, policy.tier2ImpactApproval)?.let { return it }

        // Play Store install
        parsePlayStoreInstall(context, rawPreservingCase)?.let { return it }

        // YouTube play
        parseYouTubePlay(context, rawPreservingCase)?.let { return it }

        // Tier 2: Direct SMS
        parseSmsCommand(context, rawPreservingCase, raw, policy.tier2ImpactApproval)?.let { return it }

        // Simple direct SIM dial ONLY when there are no task/script/schedule instructions
        val call = Regex("^(?:make a )?(?:call|phone|dial)(?: to)? (.+)$").find(command)
        if (call != null) {
            if (com.kirxt.simmu.scheduler.SimmuTaskScheduler.hasSchedulingIntent(raw)) {
                return DeviceActionOutcome.NotLocal
            }
            val targetRaw = call.groupValues[1].trim()
            val isAutonomousCall = Regex("\\b(ask|tell|talk|speak|punjabi|english|hindi|check|confirm|book|introduce|fo|find out|see if|and|to|about|tomorrow|tonight|schedule|later|am|pm)\\b")
                .containsMatchIn(targetRaw) || targetRaw.split(" ").size > 4
            if (!isAutonomousCall) {
                return prepareCall(context, targetRaw, raw, policy.tier2ImpactApproval)
            }
            return DeviceActionOutcome.NotLocal
        }

        // Volume
        val volume = Regex("^(?:(?:set|make|put|keep) )?(?:my |the |media |phone )?(?:media )?volume(?: level)?(?: to| at| on)? (\\d{1,3})(?: ?percent| ?per cent| ?%)?$")
            .find(command)
        val audio = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        if (volume != null) {
            val percent = volume.groupValues[1].toInt().coerceIn(0, 100)
            val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
            audio.setStreamVolume(AudioManager.STREAM_MUSIC, (max * percent / 100.0).toInt(), AudioManager.FLAG_SHOW_UI)
            val actual = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
            val actualPercent = (actual * 100.0 / max).toInt()
            return DeviceActionOutcome.Completed("Media volume is now $actualPercent percent.")
        }

        val isShortCommand = command.split(" ").size <= 7 && !command.contains('\n')
        val raise = isShortCommand && (
            Regex("^(?:turn |put |make |set |please )?(?:my |the |media |phone )?(?:volume|sound|audio|awaaz|awaz)(?: level)? (?:up|higher|louder|tez|vadha|vadhau|wadh|wadhau|chadha)$").matches(command) ||
            Regex("^(?:turn up|increase|raise|boost|higher|louder|vadha|vadhao|vadhau|wadha|wadhao|chadha) (?:my |the |media |phone )?(?:volume|sound|audio|awaaz|awaz)$").matches(command) ||
            command in setOf("volume up", "louder", "awaz vadha", "awaaz vadha", "volume vadha", "volume vadhao")
        )
        val lower = isShortCommand && (
            Regex("^(?:turn |put |make |set |please )?(?:my |the |media |phone )?(?:volume|sound|audio|awaaz|awaz)(?: level)? (?:down|lower|quieter|softer|ghata|ghatao|kat|cut|thalle|kaam)$").matches(command) ||
            Regex("^(?:turn down|decrease|lower|reduce|quieter|softer|ghata|ghatao|kat|thalle) (?:my |the |media |phone )?(?:volume|sound|audio|awaaz|awaz)$").matches(command) ||
            command in setOf("volume down", "quieter", "awaz ghata", "awaaz ghata", "volume ghata", "volume ghatao")
        )
        val mute = isShortCommand && (
            command in setOf("mute", "mute volume", "mute media", "silence media", "awaz band", "awaaz band", "volume band") ||
            Regex("^(?:mute|silence) (?:my |the )?(?:volume|sound|audio|media)$").matches(command)
        )

        if (raise) {
            audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
            val actualPercent = (audio.getStreamVolume(AudioManager.STREAM_MUSIC) * 100.0 / audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)).toInt()
            return DeviceActionOutcome.Completed("Media volume is now $actualPercent percent.")
        }
        if (lower) {
            audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
            val actualPercent = (audio.getStreamVolume(AudioManager.STREAM_MUSIC) * 100.0 / audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)).toInt()
            return DeviceActionOutcome.Completed("Media volume is now $actualPercent percent.")
        }
        if (mute) {
            audio.setStreamVolume(AudioManager.STREAM_MUSIC, 0, AudioManager.FLAG_SHOW_UI)
            return DeviceActionOutcome.Completed("Media volume muted.")
        }
        if (command in setOf("play", "play music", "resume", "resume music", "pause", "pause music", "next song", "skip song", "previous song")) {
            val key = when {
                command.startsWith("pause") -> KeyEvent.KEYCODE_MEDIA_PAUSE
                command.startsWith("next") || command.startsWith("skip") -> KeyEvent.KEYCODE_MEDIA_NEXT
                command.startsWith("previous") -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
                else -> KeyEvent.KEYCODE_MEDIA_PLAY
            }
            audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, key))
            audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, key))
            return DeviceActionOutcome.Completed("Sent the media playback command.")
        }

        val alarm = Regex("^(?:set )?alarm for (\\d{1,2})(?::(\\d{2}))? ?(am|pm)?$").find(command)
        if (alarm != null) {
            var hour = alarm.groupValues[1].toIntOrNull() ?: return DeviceActionOutcome.Completed("That alarm time is not valid.")
            val minute = alarm.groupValues[2].ifBlank { "0" }.toIntOrNull() ?: 0
            val meridiem = alarm.groupValues[3]
            if (hour !in 1..12 || minute !in 0..59) return DeviceActionOutcome.Completed("Please give me a valid alarm time.")
            if (meridiem == "pm" && hour < 12) hour += 12
            if (meridiem == "am" && hour == 12) hour = 0
            return DeviceActionOutcome.Completed(
                try {
                    context.startActivity(Intent(AlarmClock.ACTION_SET_ALARM)
                        .putExtra(AlarmClock.EXTRA_HOUR, hour)
                        .putExtra(AlarmClock.EXTRA_MINUTES, minute)
                        .putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    "Opening the Clock app to set your alarm."
                } catch (_: Exception) { "I couldn't open the Clock app to set that alarm." }
            )
        }

        val timer = Regex("^(?:set )?(?:a )?timer for (\\d+) (seconds?|minutes?|hours?)$").find(command)
        if (timer != null) {
            val amount = timer.groupValues[1].toIntOrNull()?.coerceIn(1, 86400) ?: return DeviceActionOutcome.Completed("That timer length is not valid.")
            val unit = timer.groupValues[2]
            val seconds = when {
                unit.startsWith("hour") -> amount * 3600
                unit.startsWith("minute") -> amount * 60
                else -> amount
            }
            return DeviceActionOutcome.Completed(
                try {
                    context.startActivity(Intent(AlarmClock.ACTION_SET_TIMER)
                        .putExtra(AlarmClock.EXTRA_LENGTH, seconds)
                        .putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    "Opening the Clock app to set a timer for $amount $unit."
                } catch (_: Exception) { "I couldn't open the Clock app to set that timer." }
            )
        }

        if (command in setOf("battery", "battery status", "how much battery", "battery percentage")) {
            val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
                ?: return DeviceActionOutcome.Completed("Battery information is unavailable.")
            val level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
            val percent = if (level >= 0 && scale > 0) (level * 100 / scale) else -1
            val plugged = battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
            return DeviceActionOutcome.Completed(
                if (percent >= 0) "Your battery is at $percent percent" + if (plugged) " and charging." else "." else "Battery percentage is unavailable."
            )
        }

        val settingsTarget = when (command) {
            "open wifi settings", "wifi settings", "open wi-fi settings", "turn on wifi", "turn off wifi", "connect to wifi" -> Settings.ACTION_WIFI_SETTINGS
            "open bluetooth settings", "bluetooth settings", "turn on bluetooth", "turn off bluetooth" -> Settings.ACTION_BLUETOOTH_SETTINGS
            "open display settings", "brightness settings", "change brightness" -> Settings.ACTION_DISPLAY_SETTINGS
            "open sound settings", "sound settings", "ringer settings" -> Settings.ACTION_SOUND_SETTINGS
            "open location settings", "location settings", "turn on location" -> Settings.ACTION_LOCATION_SOURCE_SETTINGS
            "open notification settings", "notification settings" -> Settings.ACTION_APP_NOTIFICATION_SETTINGS
            "open do not disturb settings", "do not disturb settings", "enable do not disturb" -> Settings.ACTION_ZEN_MODE_PRIORITY_SETTINGS
            "open battery settings", "battery settings", "battery saver settings" -> Settings.ACTION_BATTERY_SAVER_SETTINGS
            else -> null
        }
        if (settingsTarget != null) {
            return DeviceActionOutcome.Completed(
                try {
                    context.startActivity(Intent(settingsTarget).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    "Opening the relevant Android settings."
                } catch (_: Exception) { "I couldn't open that Android settings page." }
            )
        }

        val search = Regex("^(?:search (?:the web for |google )?|google )(.+)$").find(command)
        if (search != null) {
            val query = search.groupValues[1]
            val intent = Intent(Intent.ACTION_WEB_SEARCH)
                .putExtra(android.app.SearchManager.QUERY, query)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            return DeviceActionOutcome.Completed(
                try {
                    context.startActivity(intent)
                    "Searching the web for $query."
                } catch (_: Exception) {
                    context.startActivity(
                        Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/search?q=" + Uri.encode(query)))
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    )
                    "Opening a web search for $query."
                }
            )
        }

        val open = Regex("^(?:open|launch|start) (.+)$").find(command)
        if (open != null) return DeviceActionOutcome.Completed(launchApp(context, open.groupValues[1]))
        return DeviceActionOutcome.NotLocal
    }

    private fun parseScreenCommand(raw: String): String? {
        val lower = raw.lowercase().trim()
        return when {
            lower in setOf("go back", "press back", "back") -> SimmuUiAgentService.performScreenAction("back")
            lower in setOf("go home", "home screen") -> SimmuUiAgentService.performScreenAction("home")
            lower in setOf("scroll down", "swipe up") -> SimmuUiAgentService.performScreenAction("scroll_down")
            lower in setOf("scroll up", "swipe down") -> SimmuUiAgentService.performScreenAction("scroll_up")
            lower in setOf("open notifications", "show notifications") -> SimmuUiAgentService.performScreenAction("notifications")
            lower in setOf("open quick settings", "quick settings") -> SimmuUiAgentService.performScreenAction("quick_settings")
            lower.startsWith("tap ") -> SimmuUiAgentService.performScreenAction("tap", target = raw.substring(4).trim())
            lower.startsWith("click ") -> SimmuUiAgentService.performScreenAction("tap", target = raw.substring(6).trim())
            lower.startsWith("type ") -> SimmuUiAgentService.performScreenAction("type", text = raw.substring(5).trim())
            else -> null
        }
    }

    private fun parsePlayStoreInstall(context: Context, raw: String): DeviceActionOutcome? {
        val m = Regex("^(?i)(?:install|download|get) (.+?)(?: (?:app|game))?(?: from (?:google )?(?:play ?store|paly ?store)| on (?:google )?play ?store)?$").find(raw)
            ?: return null
        val appName = m.groupValues[1]
            .replace(Regex("(?i)\\b(game|app|from play store|from paly store|from google play)\\b"), "")
            .replace(Regex("\\s+"), " ")
            .trim()
        if (appName.isBlank()) return null
        return try {
            if (SimmuUiAgentService.isConnected) {
                SimmuUiAgentService.queue(UiAutomationTaskType.PLAY_STORE_INSTALL, appName)
            }
            val marketUri = Uri.parse("market://search?q=" + Uri.encode(appName) + "&c=apps")
            val intent = Intent(Intent.ACTION_VIEW, marketUri).apply {
                setPackage("com.android.vending")
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            try {
                context.startActivity(intent)
            } catch (_: Exception) {
                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/search?q=" + Uri.encode(appName) + "&c=apps")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            if (SimmuUiAgentService.isConnected) {
                DeviceActionOutcome.Completed("Opening Play Store and installing $appName for you, Kirat.")
            } else {
                DeviceActionOutcome.Completed("Opened Play Store for $appName, Kirat! Turn on Simmu Action Agent in Settings once if you want me to tap Install automatically.")
            }
        } catch (e: Exception) {
            DeviceActionOutcome.Completed("Couldn't open Play Store: ${e.message ?: "unavailable"}.")
        }
    }

    private fun parseYouTubePlay(context: Context, raw: String): DeviceActionOutcome? {
        val patterns = listOf(
            Regex("^(?i)(?:open youtube(?: and)? )?play (.+?)(?: on it| on youtube)?$"),
            Regex("^(?i)open youtube (?:and )?(?:search|watch|find) (.+)$"),
            Regex("^(?i)youtube (?:play |search )?(.+)$")
        )
        var query: String? = null
        for (p in patterns) {
            val m = p.find(raw)
            if (m != null) {
                val candidate = m.groupValues[1]
                    .replace(Regex("(?i)\\b(on it|on youtube)\\b"), "")
                    .replace(Regex("\\s+"), " ")
                    .trim()
                if (candidate.isNotBlank() && (raw.contains("youtube", true) || candidate.split(" ").size >= 2)) {
                    query = candidate
                    break
                }
            }
        }
        val finalQuery = query ?: return null
        return try {
            if (SimmuUiAgentService.isConnected) {
                SimmuUiAgentService.queue(UiAutomationTaskType.YOUTUBE_PLAY_FIRST, finalQuery)
            }
            val ytUrl = Uri.parse("https://www.youtube.com/results?search_query=" + Uri.encode(finalQuery))
            val intent = Intent(Intent.ACTION_VIEW, ytUrl).apply {
                setPackage("com.google.android.youtube")
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            try {
                context.startActivity(intent)
            } catch (_: Exception) {
                context.startActivity(Intent(Intent.ACTION_VIEW, ytUrl).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            if (SimmuUiAgentService.isConnected) {
                DeviceActionOutcome.Completed("Opening YouTube and playing $finalQuery for you, Kirat.")
            } else {
                DeviceActionOutcome.Completed("Opened YouTube for \"$finalQuery\", Kirat! Turn on Simmu Action Agent in Settings once if you want me to tap the video automatically.")
            }
        } catch (e: Exception) {
            DeviceActionOutcome.Completed("Couldn't open YouTube: ${e.message ?: "unavailable"}.")
        }
    }

    private fun parseWhatsAppCommand(context: Context, raw: String, fullRaw: String, requireApproval: Boolean): DeviceActionOutcome? {
        if (!raw.contains("whatsapp", ignoreCase = true)) return null
        val msgTo = Regex("^(?i)(?:send |message |text )?(?:a )?(?:message )?(.+?) to (.+?) on whatsapp$").find(raw)
        if (msgTo != null) {
            val body = msgTo.groupValues[1].replace(Regex("(?i)^(message|send|text)\\s+"), "").trim()
            val target = msgTo.groupValues[2].trim()
            if (body.isNotBlank() && target.isNotBlank()) return prepareWhatsApp(context, target, body, fullRaw, requireApproval)
        }
        val waSaying = Regex("^(?i)(?:send (?:a )?whatsapp(?: message)? to|whatsapp|message on whatsapp) (.+?) (?:saying|that|:|-) (.+)$").find(raw)
        if (waSaying != null) {
            return prepareWhatsApp(context, waSaying.groupValues[1].trim(), waSaying.groupValues[2].trim(), fullRaw, requireApproval)
        }
        val waDirect = Regex("^(?i)(?:send (?:a )?whatsapp(?: message)? to|whatsapp) (.+)$").find(raw)
        if (waDirect != null) {
            val words = waDirect.groupValues[1].trim().split(Regex("\\s+"))
            if (words.size >= 2) {
                if (words.size >= 3) {
                    val twoWord = "${words[0]} ${words[1]}"
                    val res2 = resolveRecipient(context, twoWord)
                    if (res2 is RecipientResolution.Matched) {
                        val action = PendingPhoneAction.SendWhatsApp(res2.name, res2.number, words.drop(2).joinToString(" "))
                        return if (requireApproval) DeviceActionOutcome.NeedsConfirmation(action)
                        else DeviceActionOutcome.Completed(executeConfirmed(context, action))
                    }
                }
                return prepareWhatsApp(context, words[0], words.drop(1).joinToString(" "), fullRaw, requireApproval)
            }
        }
        return null
    }

    private fun prepareWhatsApp(context: Context, target: String, body: String, fullRaw: String, requireApproval: Boolean): DeviceActionOutcome {
        val isNumber = target.filter { it.isDigit() || it == '+' }.length >= 7 && target.all { it.isDigit() || it in "+ -()." }
        if (!isNumber && ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return DeviceActionOutcome.NeedsPermission(
                permissions = listOf(Manifest.permission.READ_CONTACTS),
                reason = "Simmu needs Contacts permission to look up $target for WhatsApp.",
                pendingCommand = fullRaw
            )
        }
        return when (val resolved = resolveRecipient(context, target)) {
            is RecipientResolution.Error -> DeviceActionOutcome.Completed(resolved.message)
            is RecipientResolution.Matched -> {
                val action = PendingPhoneAction.SendWhatsApp(resolved.name, resolved.number, body)
                if (requireApproval) DeviceActionOutcome.NeedsConfirmation(action)
                else DeviceActionOutcome.Completed(executeConfirmed(context, action))
            }
        }
    }

    private fun parseSmsCommand(context: Context, raw: String, fullRaw: String, requireApproval: Boolean): DeviceActionOutcome? {
        val explicit = Regex("^(?i)(?:send (?:an? )?(?:sms|text|message)(?: message)? to|text|sms|message) (.+?) (?:saying|that|:|-) (.+)$").find(raw)
        if (explicit != null) {
            return prepareSms(context, explicit.groupValues[1].trim(), explicit.groupValues[2].trim(), fullRaw, requireApproval)
        }
        val byNumber = Regex("^(?i)(?:send (?:an? )?(?:sms|text|message)(?: message)? to|text|sms|message) (\\+?[0-9][0-9\\- ()]{6,})\\s+(.+)$").find(raw)
        if (byNumber != null) {
            return prepareSms(context, byNumber.groupValues[1].trim(), byNumber.groupValues[2].trim(), fullRaw, requireApproval)
        }
        val natural = Regex("^(?i)(?:send (?:an? )?(?:sms|text|message)(?: message)? to|text|sms) (.+)$").find(raw)
        if (natural != null) {
            val rest = natural.groupValues[1].trim()
            val words = rest.split(Regex("\\s+"))
            val nonContactStarters = setOf(
                "ni", "nahi", "na", "nu", "ne", "no", "not", "is", "are", "was", "to",
                "the", "a", "an", "this", "that", "it", "my", "print", "file", "image",
                "picture", "photo", "only", "message", "format", "copy", "read"
            )
            if (words.size >= 2 && words[0].lowercase() !in nonContactStarters) {
                if (words.size >= 3) {
                    val twoWord = "${words[0]} ${words[1]}"
                    val res2 = resolveRecipient(context, twoWord)
                    if (res2 is RecipientResolution.Matched) {
                        val body = words.drop(2).joinToString(" ")
                        return finalizeSms(context, res2.name, res2.number, body, fullRaw, requireApproval)
                    }
                }
                return prepareSms(context, words[0], words.drop(1).joinToString(" "), fullRaw, requireApproval)
            }
        }
        return null
    }

    fun executeConfirmed(context: Context, action: PendingPhoneAction): String {
        return when (action) {
            is PendingPhoneAction.PlaceCall -> {
                if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
                    return "Phone permission is required to place calls."
                }
                try {
                    com.kirxt.simmu.sdcp.SdcpPhoneCallHandler.placeSystemCall(
                        context = context,
                        displayName = action.displayName,
                        dialNumber = action.phoneNumber,
                        speakerphone = false
                    )
                    "Calling ${action.displayName} (${action.phoneNumber}) now, Kirat."
                } catch (e: Exception) {
                    "Could not place the call: ${e.message ?: "phone error"}."
                }
            }
            is PendingPhoneAction.SendSms -> {
                val hasDirectSms = ContextCompat.checkSelfPermission(context, Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED
                if (hasDirectSms) {
                    try {
                        val smsManager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                            context.getSystemService(SmsManager::class.java)
                        } else {
                            @Suppress("DEPRECATION")
                            SmsManager.getDefault()
                        } ?: return "Android SMS service is unavailable on this device."
                        val parts = smsManager.divideMessage(action.body)
                        if (parts.size > 1) {
                            smsManager.sendMultipartTextMessage(action.phoneNumber, null, parts, null, null)
                        } else {
                            smsManager.sendTextMessage(action.phoneNumber, null, action.body, null, null)
                        }
                        "SMS sent directly to ${action.displayName} (${action.phoneNumber}), Kirat."
                    } catch (e: Exception) {
                        "Could not send direct SMS: ${e.message ?: "SMS error"}."
                    }
                } else {
                    try {
                        val intent = Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + Uri.encode(action.phoneNumber)))
                            .putExtra("sms_body", action.body)
                            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        context.startActivity(intent)
                        "Opened Messages pre-filled to ${action.displayName}."
                    } catch (e: Exception) {
                        "Could not open Messages app: ${e.message ?: "unavailable"}."
                    }
                }
            }
            is PendingPhoneAction.SendWhatsApp -> {
                val digits = action.phoneNumber.filter { it.isDigit() }
                if (digits.length < 7) return "I need a valid phone number for ${action.displayName} to message on WhatsApp."
                try {
                    if (SimmuUiAgentService.isConnected) {
                        SimmuUiAgentService.queue(UiAutomationTaskType.WHATSAPP_SEND, action.displayName)
                    }
                    val url = "https://api.whatsapp.com/send?phone=$digits&text=" + Uri.encode(action.body)
                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url)).apply {
                        setPackage("com.whatsapp")
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    try {
                        context.startActivity(intent)
                    } catch (_: Exception) {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                    }
                    if (SimmuUiAgentService.isConnected) {
                        "Opening WhatsApp and sending \"${action.body}\" to ${action.displayName}, Kirat."
                    } else {
                        "Opened WhatsApp to ${action.displayName} with \"${action.body}\" ready, Kirat! Turn on Simmu Action Agent in Settings if you want me to tap Send automatically."
                    }
                } catch (e: Exception) {
                    "Couldn't open WhatsApp right now: ${e.message ?: "unavailable"}."
                }
            }
        }
    }

    /**
     * If a message asks to call a contact by name, resolve their phone number from S24 Contacts
     * and append it so Wajo Fo has the exact dialable number.
     */
    fun enrichWithContactNumber(context: Context, rawText: String): String {
        val m = Regex("(?i)\\b(?:call|phone|dial)\\s+(?:to\\s+)?([a-zA-Z][a-zA-Z0-9 .'-]{1,45}?)(?=\\s+(?:ask|tell|and|to|for|about|in|talk|speak|check|confirm|please)\\b|,|$)").find(rawText)
            ?: return rawText
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return rawText
        }
        val candidate = m.groupValues[1].trim()
        if (candidate.isBlank()) return rawText
        val resolved = runCatching { resolveRecipient(context, candidate) }.getOrNull()
        return if (resolved is RecipientResolution.Matched) {
            "$rawText\n[S24 Contact: ${resolved.name} = ${resolved.number}]"
        } else {
            rawText
        }
    }

    private fun prepareCall(context: Context, query: String, fullRaw: String, requireApproval: Boolean): DeviceActionOutcome {
        val missing = mutableListOf<String>()
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.CALL_PHONE)
        }
        val isNumber = query.filter { it.isDigit() || it == '+' }.length >= 7 && query.all { it.isDigit() || it in "+ -()." }
        if (!isNumber && ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.READ_CONTACTS)
        }
        if (missing.isNotEmpty()) {
            return DeviceActionOutcome.NeedsPermission(
                permissions = missing,
                reason = "Simmu needs Phone/Contacts permission to place this call.",
                pendingCommand = fullRaw
            )
        }
        return when (val resolved = resolveRecipient(context, query)) {
            is RecipientResolution.Error -> DeviceActionOutcome.Completed(resolved.message)
            is RecipientResolution.Matched -> {
                val action = PendingPhoneAction.PlaceCall(resolved.name, resolved.number)
                if (requireApproval) DeviceActionOutcome.NeedsConfirmation(action)
                else DeviceActionOutcome.Completed(executeConfirmed(context, action))
            }
        }
    }

    private fun prepareSms(context: Context, target: String, body: String, fullRaw: String, requireApproval: Boolean): DeviceActionOutcome {
        val missing = mutableListOf<String>()
        val isNumber = target.filter { it.isDigit() || it == '+' }.length >= 7 && target.all { it.isDigit() || it in "+ -()." }
        if (!isNumber && ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.READ_CONTACTS)
        }
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.SEND_SMS) != PackageManager.PERMISSION_GRANTED) {
            missing.add(Manifest.permission.SEND_SMS)
        }
        if (missing.isNotEmpty()) {
            return DeviceActionOutcome.NeedsPermission(
                permissions = missing,
                reason = "Simmu needs SMS permission to text directly from your phone number.",
                pendingCommand = fullRaw,
                mayNeedRestrictedSettings = missing.contains(Manifest.permission.SEND_SMS)
            )
        }
        return when (val resolved = resolveRecipient(context, target)) {
            is RecipientResolution.Error -> DeviceActionOutcome.Completed(resolved.message)
            is RecipientResolution.Matched -> finalizeSms(context, resolved.name, resolved.number, body, fullRaw, requireApproval)
        }
    }

    private fun finalizeSms(
        context: Context,
        name: String,
        number: String,
        body: String,
        fullRaw: String,
        requireApproval: Boolean
    ): DeviceActionOutcome {
        val directAllowed = ContextCompat.checkSelfPermission(context, Manifest.permission.SEND_SMS) == PackageManager.PERMISSION_GRANTED
        val action = PendingPhoneAction.SendSms(name, number, body, directAllowed)
        return if (requireApproval) DeviceActionOutcome.NeedsConfirmation(action)
        else DeviceActionOutcome.Completed(executeConfirmed(context, action))
    }

    private sealed class RecipientResolution {
        data class Matched(val name: String, val number: String) : RecipientResolution()
        data class Error(val message: String) : RecipientResolution()
    }

    private fun resolveRecipient(context: Context, query: String): RecipientResolution {
        val digits = query.filter { it.isDigit() || it == '+' }
        if (digits.length >= 7 && query.all { it.isDigit() || it in "+ -()." }) {
            return RecipientResolution.Matched(digits, digits)
        }
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return RecipientResolution.Error("Contacts permission is required to look up $query.")
        }
        val uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(query))
        val found = mutableListOf<Pair<String, String>>()
        context.contentResolver.query(
            uri,
            arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
            null, null, null
        )?.use { cursor ->
            val ni = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
            val pi = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER)
            while (cursor.moveToNext()) {
                val name = cursor.getString(ni) ?: continue
                val phone = cursor.getString(pi) ?: continue
                if (found.none { it.second == phone }) found.add(name to phone)
            }
        }
        if (found.isEmpty()) return RecipientResolution.Error("I couldn't find a phone number for $query in your contacts.")
        if (found.size > 1) return RecipientResolution.Error("Multiple contacts matched: ${found.take(4).joinToString(", ") { it.first }}. Please specify the full name or number.")
        val (name, rawPhone) = found.first()
        return RecipientResolution.Matched(name, rawPhone.filter { it.isDigit() || it == '+' })
    }

    private fun setFlashlight(context: Context, enabled: Boolean, fullRaw: String): DeviceActionOutcome {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            return DeviceActionOutcome.NeedsPermission(
                permissions = listOf(Manifest.permission.CAMERA),
                reason = "Simmu needs Camera permission to control the flashlight.",
                pendingCommand = fullRaw
            )
        }
        return DeviceActionOutcome.Completed(
            try {
                val manager = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
                val id = manager.cameraIdList.firstOrNull {
                    manager.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true &&
                        manager.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
                } ?: return DeviceActionOutcome.Completed("I couldn't find a rear flashlight.")
                manager.setTorchMode(id, enabled)
                if (enabled) "Flashlight is on." else "Flashlight is off."
            } catch (e: Exception) {
                "I couldn't change the flashlight: ${e.message ?: "camera unavailable"}."
            }
        )
    }

    private fun launchApp(context: Context, requested: String): String {
        val pm = context.packageManager
        val apps = pm.getInstalledApplications(PackageManager.GET_META_DATA)
        val app = apps.firstOrNull { pm.getApplicationLabel(it).toString().equals(requested, true) }
            ?: apps.firstOrNull { pm.getApplicationLabel(it).toString().contains(requested, true) }
            ?: return "I couldn't find an installed app matching $requested."
        val intent = pm.getLaunchIntentForPackage(app.packageName) ?: return "That app doesn't provide a launch screen."
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        return "Opening ${pm.getApplicationLabel(app)}, Kirat."
    }
}
