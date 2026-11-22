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
import android.provider.ContactsContract
import android.provider.AlarmClock
import android.provider.Settings
import android.os.BatteryManager
import android.view.KeyEvent
import androidx.core.content.ContextCompat

/** Allow-listed local device actions; never evaluates shell commands. */
object AndroidDeviceActions {
    fun execute(context: Context, raw: String): String? {
        val normalized = raw.trim().lowercase()
            .replace(Regex("[’']"), "")
            .replace(Regex("\\s+"), " ")

        if (normalized in setOf("what can you do on my phone", "what can you do with my phone", "what phone controls do you have", "show phone capabilities")) {
            return "I can currently open installed apps, control the flashlight, adjust media volume, control media playback, check battery status, open Wi-Fi/Bluetooth/display/sound/location and other Android settings, search the web, prepare alarms and timers, and look up contacts for calls. Android permissions and confirmation screens still apply. Always-on wake-word activation and broader system controls are separate features we are still integrating."
        }

        if (normalized.matches(Regex("^(turn )?(on|enable) (the )?(flashlight|torch)$")) ||
            normalized.matches(Regex("^(flashlight|torch) on$"))) return setFlashlight(context, true)
        if (normalized.matches(Regex("^(turn )?(off|disable) (the )?(flashlight|torch)$")) ||
            normalized.matches(Regex("^(flashlight|torch) off$"))) return setFlashlight(context, false)

        // Accept natural phrasing from typed chat and speech recognition, including
        // polite wrappers and common Roman Punjabi commands. Never send these to the cloud.
        val command = normalized
            .replace(Regex("^(hey |hi )?simmu[, ]*"), "")
            .replace(Regex("^(please |can you |could you |would you |will you )+"), "")
            .replace(Regex("[,.!?]+$"), "")
            .trim()

        val volume = Regex("^(?:(?:set|make|put|keep) )?(?:my |the |media |phone )?(?:media )?volume(?: level)?(?: to| at| on)? (\\d{1,3})(?: ?percent| ?per cent| ?%)?$")
            .find(command)
        val audio = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        if (volume != null) {
            val percent = volume.groupValues[1].toInt().coerceIn(0, 100)
            val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
            audio.setStreamVolume(AudioManager.STREAM_MUSIC, (max * percent / 100.0).toInt(), AudioManager.FLAG_SHOW_UI)
            val actual = audio.getStreamVolume(AudioManager.STREAM_MUSIC)
            val actualPercent = (actual * 100.0 / max).toInt()
            return "Media volume is now " + actualPercent + " percent."
        }

        val raise = Regex(".*\\b(volume|sound|audio|awaaz|awaz)\\b.*\\b(up|increase|raise|higher|louder|tez|vadha|vadhau|wadh|wadhau|chadha)\\b.*").matches(command) ||
            Regex(".*\\b(up|increase|raise|higher|louder|tez|vadha|vadhau|wadh|wadhau|chadha)\\b.*\\b(volume|sound|audio|awaaz|awaz)\\b.*").matches(command) ||
            command in setOf("volume up", "louder", "awaz vadha", "awaaz vadha", "volume vadha", "volume vadhao")
        val lower = Regex(".*\\b(volume|sound|audio|awaaz|awaz)\\b.*\\b(down|decrease|lower|reduce|quieter|softer|ghata|ghatao|kat|cut|thalle|kaam)\\b.*").matches(command) ||
            Regex(".*\\b(down|decrease|lower|reduce|quieter|softer|ghata|ghatao|kat|cut|thalle|kaam)\\b.*\\b(volume|sound|audio|awaaz|awaz)\\b.*").matches(command) ||
            command in setOf("volume down", "quieter", "awaz ghata", "awaaz ghata", "volume ghata", "volume ghatao")
        val mute = command in setOf("mute", "mute volume", "mute media", "silence media", "awaz band", "awaaz band", "volume band") ||
            Regex(".*\\b(mute|silence)\\b.*\\b(volume|sound|audio|media)\\b.*").matches(command)

        if (raise) {
            audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
            val actualPercent = (audio.getStreamVolume(AudioManager.STREAM_MUSIC) * 100.0 / audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)).toInt()
            return "I increased media volume. It is now " + actualPercent + " percent."
        }
        if (lower) {
            audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
            val actualPercent = (audio.getStreamVolume(AudioManager.STREAM_MUSIC) * 100.0 / audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)).toInt()
            return "I lowered media volume. It is now " + actualPercent + " percent."
        }
        if (mute) {
            audio.setStreamVolume(AudioManager.STREAM_MUSIC, 0, AudioManager.FLAG_SHOW_UI)
            return "Media volume muted."
        }
        if (normalized in setOf("play", "play music", "resume", "resume music", "pause", "pause music", "next song", "skip song", "previous song")) {
            val key = when {
                normalized.startsWith("pause") -> KeyEvent.KEYCODE_MEDIA_PAUSE
                normalized.startsWith("next") || normalized.startsWith("skip") -> KeyEvent.KEYCODE_MEDIA_NEXT
                normalized.startsWith("previous") -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
                else -> KeyEvent.KEYCODE_MEDIA_PLAY
            }
            audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, key))
            audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, key))
            return "Sent the media playback command."
        }

        val alarm = Regex("^(?:set )?alarm for (\\d{1,2})(?::(\\d{2}))? ?(am|pm)?$").find(normalized)
        if (alarm != null) {
            var hour = alarm.groupValues[1].toIntOrNull() ?: return "That alarm time is not valid."
            val minute = alarm.groupValues[2].ifBlank { "0" }.toIntOrNull() ?: 0
            val meridiem = alarm.groupValues[3]
            if (hour !in 1..12 || minute !in 0..59) return "Please give me a valid alarm time."
            if (meridiem == "pm" && hour < 12) hour += 12
            if (meridiem == "am" && hour == 12) hour = 0
            return try {
                context.startActivity(Intent(AlarmClock.ACTION_SET_ALARM)
                    .putExtra(AlarmClock.EXTRA_HOUR, hour)
                    .putExtra(AlarmClock.EXTRA_MINUTES, minute)
                    .putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                "Opening the Clock app to set your alarm."
            } catch (_: Exception) { "I couldn't open the Clock app to set that alarm." }
        }

        val timer = Regex("^(?:set )?(?:a )?timer for (\\d+) (seconds?|minutes?|hours?)$").find(normalized)
        if (timer != null) {
            val amount = timer.groupValues[1].toIntOrNull()?.coerceIn(1, 86400) ?: return "That timer length is not valid."
            val unit = timer.groupValues[2]
            val seconds = when {
                unit.startsWith("hour") -> amount * 3600
                unit.startsWith("minute") -> amount * 60
                else -> amount
            }
            return try {
                context.startActivity(Intent(AlarmClock.ACTION_SET_TIMER)
                    .putExtra(AlarmClock.EXTRA_LENGTH, seconds)
                    .putExtra(AlarmClock.EXTRA_SKIP_UI, false)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                "Opening the clock to set a timer for " + amount + " " + unit + "."
            } catch (_: Exception) { "I couldn't open the Clock app to set that timer." }
        }

        if (normalized in setOf("battery", "battery status", "how much battery", "battery percentage")) {
            val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
                ?: return "Battery information is unavailable."
            val level = battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = battery.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
            val percent = if (level >= 0 && scale > 0) (level * 100 / scale) else -1
            val plugged = battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
            return if (percent >= 0) "Your battery is at " + percent + " percent" + if (plugged) " and charging." else "." else "Battery percentage is unavailable."
        }

        val settingsTarget = when (normalized) {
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
            return try {
                context.startActivity(Intent(settingsTarget).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                "Opening the relevant Android settings. Android controls whether this setting can be changed directly."
            } catch (_: Exception) { "I couldn't open that Android settings page." }
        }

        val call = Regex("^(?:call|phone|dial) (.+)$").find(normalized)
        if (call != null) return callContact(context, call.groupValues[1])

        val search = Regex("^(?:search (?:the web for |google )?|google )(.+)$").find(normalized)
        if (search != null) {
            val query = search.groupValues[1]
            val intent = Intent(Intent.ACTION_WEB_SEARCH)
                .putExtra(android.app.SearchManager.QUERY, query)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            return try {
                context.startActivity(intent)
                "Searching the web for " + query + "."
            } catch (_: Exception) {
                context.startActivity(
                    Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/search?q=" + Uri.encode(query)))
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                )
                "Opening a web search."
            }
        }

        val open = Regex("^(?:open|launch|start) (.+)$").find(normalized)
        if (open != null) return launchApp(context, open.groupValues[1])
        return null
    }

    private fun setFlashlight(context: Context, enabled: Boolean): String {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            return "Please open Simmu and enable Camera permission in Phone controls to use the flashlight."
        }
        return try {
            val manager = context.getSystemService(Context.CAMERA_SERVICE) as CameraManager
            val id = manager.cameraIdList.firstOrNull {
                manager.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true &&
                    manager.getCameraCharacteristics(it).get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
            } ?: return "I couldn't find a rear flashlight."
            manager.setTorchMode(id, enabled)
            if (enabled) "Flashlight is on." else "Flashlight is off."
        } catch (e: Exception) {
            "I couldn't change the flashlight: " + (e.message ?: "camera unavailable") + "."
        }
    }

    private fun callContact(context: Context, query: String): String {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return "Please open Simmu and enable Phone and Contacts permissions first. Then I can place calls directly when you ask."
        }
        val digits = query.filter { it.isDigit() || it == '+' }
        val number = if (digits.length >= 7 && query.all { it.isDigit() || it in "+ -()." }) {
            digits
        } else {
            val uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(query))
            val found = mutableListOf<Pair<String, String>>()
            context.contentResolver.query(uri,
                arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
                null, null, null)?.use { cursor ->
                val ni = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
                val pi = cursor.getColumnIndex(ContactsContract.CommonDataKinds.Phone.NUMBER)
                while (cursor.moveToNext()) {
                    val name = cursor.getString(ni) ?: continue
                    val phone = cursor.getString(pi) ?: continue
                    if (found.none { it.second == phone }) found.add(name to phone)
                }
            }
            if (found.isEmpty()) return "I couldn't find a phone number for " + query + " in your contacts."
            if (found.size > 1) return "I found multiple matches: " + found.take(4).joinToString(", ") { it.first } + ". Which one did you mean?"
            found.first().second.filter { it.isDigit() || it == '+' }
        }
        return try {
            context.startActivity(Intent(Intent.ACTION_CALL, Uri.fromParts("tel", number, null))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            "Calling now."
        } catch (e: Exception) {
            "I couldn't start the call: " + (e.message ?: "phone permission unavailable") + "."
        }
    }

    private fun launchApp(context: Context, requested: String): String {
        val pm = context.packageManager
        val apps = pm.getInstalledApplications(PackageManager.GET_META_DATA)
        val app = apps.firstOrNull { pm.getApplicationLabel(it).toString().equals(requested, true) }
            ?: apps.firstOrNull { pm.getApplicationLabel(it).toString().contains(requested, true) }
            ?: return "I couldn't find an installed app matching " + requested + "."
        val intent = pm.getLaunchIntentForPackage(app.packageName) ?: return "That app doesn't provide a launch screen."
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        return "Opening " + pm.getApplicationLabel(app) + "."
    }
}