package com.kirxt.simmu.scheduler

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

enum class ScheduledTaskKind(val label: String) {
    CALL("Phone Call"),
    CALL_AGENT("AI Voice Call"),
    SMS("Text Message (SMS)"),
    WHATSAPP("WhatsApp Message"),
    EMAIL("Email"),
    COMMAND("Autonomous Command")
}

data class ScheduledTask(
    val id: String = UUID.randomUUID().toString(),
    val kind: ScheduledTaskKind,
    val target: String,
    val resolvedAddress: String = "",
    val subject: String = "",
    val body: String = "",
    val triggerAtMs: Long,
    val createdAtMs: Long = System.currentTimeMillis(),
    val status: String = STATUS_SCHEDULED, // scheduled | completed | failed | cancelled
    val resultNote: String = ""
) {
    fun toJson(): JSONObject = JSONObject()
        .put("id", id)
        .put("kind", kind.name)
        .put("target", target)
        .put("resolvedAddress", resolvedAddress)
        .put("subject", subject)
        .put("body", body)
        .put("triggerAtMs", triggerAtMs)
        .put("createdAtMs", createdAtMs)
        .put("status", status)
        .put("resultNote", resultNote)

    companion object {
        const val STATUS_SCHEDULED = "scheduled"
        const val STATUS_COMPLETED = "completed"
        const val STATUS_FAILED = "failed"
        const val STATUS_CANCELLED = "cancelled"

        fun fromJson(obj: JSONObject): ScheduledTask? {
            val id = obj.optString("id", "")
            if (id.isBlank()) return null
            val kind = runCatching { ScheduledTaskKind.valueOf(obj.optString("kind", "COMMAND")) }
                .getOrDefault(ScheduledTaskKind.COMMAND)
            return ScheduledTask(
                id = id,
                kind = kind,
                target = obj.optString("target", ""),
                resolvedAddress = obj.optString("resolvedAddress", ""),
                subject = obj.optString("subject", ""),
                body = obj.optString("body", ""),
                triggerAtMs = obj.optLong("triggerAtMs", 0L),
                createdAtMs = obj.optLong("createdAtMs", System.currentTimeMillis()),
                status = obj.optString("status", STATUS_SCHEDULED),
                resultNote = obj.optString("resultNote", "")
            )
        }
    }
}

object ScheduledTaskStore {
    private const val PREFS = "simmu_scheduled_tasks"
    private const val KEY_TASKS = "tasks_json"

    private val lock = Any()
    private val _tasks = MutableStateFlow<List<ScheduledTask>>(emptyList())
    val tasks: StateFlow<List<ScheduledTask>> = _tasks.asStateFlow()

    fun loadAll(context: Context): List<ScheduledTask> = synchronized(lock) {
        val raw = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_TASKS, "[]") ?: "[]"
        val list = mutableListOf<ScheduledTask>()
        runCatching {
            val arr = JSONArray(raw)
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.let { ScheduledTask.fromJson(it)?.let(list::add) }
            }
        }
        val sorted = list.sortedWith(
            compareBy<ScheduledTask> { if (it.status == ScheduledTask.STATUS_SCHEDULED) 0 else 1 }
                .thenBy { it.triggerAtMs }
        )
        _tasks.value = sorted
        sorted
    }

    fun getById(context: Context, id: String): ScheduledTask? =
        loadAll(context).firstOrNull { it.id == id }

    fun upsert(context: Context, task: ScheduledTask): List<ScheduledTask> = synchronized(lock) {
        val current = loadAll(context).filterNot { it.id == task.id }.toMutableList()
        current.add(0, task)
        persist(context, current.take(80))
    }

    fun updateStatus(context: Context, id: String, status: String, resultNote: String): List<ScheduledTask> =
        synchronized(lock) {
            val updated = loadAll(context).map {
                if (it.id == id) it.copy(status = status, resultNote = resultNote) else it
            }
            persist(context, updated)
        }

    fun delete(context: Context, id: String): List<ScheduledTask> = synchronized(lock) {
        val updated = loadAll(context).filterNot { it.id == id }
        persist(context, updated)
    }

    private fun persist(context: Context, list: List<ScheduledTask>): List<ScheduledTask> {
        val sorted = list.sortedWith(
            compareBy<ScheduledTask> { if (it.status == ScheduledTask.STATUS_SCHEDULED) 0 else 1 }
                .thenBy { it.triggerAtMs }
        )
        val arr = JSONArray()
        sorted.forEach { arr.put(it.toJson()) }
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .edit().putString(KEY_TASKS, arr.toString()).apply()
        _tasks.value = sorted
        return sorted
    }
}
