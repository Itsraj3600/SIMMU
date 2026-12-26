package com.kirxt.simmu.data

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

data class ChatLine(
    val speaker: String,
    val text: String,
    val meta: String = "",
    val timestampMs: Long = System.currentTimeMillis(),
    val liveJobId: String? = null,
    val steps: List<SimmuStep> = emptyList()
)

data class ChatSession(
    val id: String = UUID.randomUUID().toString(),
    val serverConversationId: String? = null,
    val title: String = "New chat",
    val updatedAtMs: Long = System.currentTimeMillis(),
    val messages: List<ChatLine> = emptyList()
)

/**
 * Multi-conversation app-private chat history store so users can browse,
 * resume, and delete past conversations across restarts.
 */
object ChatHistoryStore {
    private const val SESSIONS_FILE = "simmu_conversations.json"
    private const val LEGACY_FILE = "simmu_chat_history.json"
    private const val MAX_SESSIONS = 40
    private const val MAX_LINES_PER_SESSION = 200

    fun loadSessions(context: Context): List<ChatSession> {
        val file = File(context.filesDir, SESSIONS_FILE)
        if (!file.exists()) {
            val migrated = migrateLegacy(context)
            if (migrated != null) {
                saveSessions(context, listOf(migrated))
                return listOf(migrated)
            }
            return emptyList()
        }
        return runCatching {
            val array = JSONArray(file.readText(Charsets.UTF_8))
            buildList {
                for (i in 0 until array.length()) {
                    val obj = array.optJSONObject(i) ?: continue
                    val id = obj.optString("id", "")
                    if (id.isBlank()) continue
                    val msgsArr = obj.optJSONArray("messages") ?: JSONArray()
                    val msgs = buildList {
                        for (j in 0 until msgsArr.length()) {
                            val m = msgsArr.optJSONObject(j) ?: continue
                            val speaker = m.optString("speaker", "")
                            val text = m.optString("text", "")
                            if (speaker.isNotBlank() && text.isNotBlank()) {
                                add(
                                    ChatLine(
                                        speaker = speaker,
                                        text = text,
                                        meta = m.optString("meta", ""),
                                        timestampMs = m.optLong("timestampMs", 0L)
                                    )
                                )
                            }
                        }
                    }
                    add(
                        ChatSession(
                            id = id,
                            serverConversationId = obj.optString("serverConversationId", "").ifBlank { null },
                            title = obj.optString("title", "Chat").ifBlank { "Chat" },
                            updatedAtMs = obj.optLong("updatedAtMs", 0L),
                            messages = msgs
                        )
                    )
                }
            }.sortedByDescending { it.updatedAtMs }
        }.getOrDefault(emptyList())
    }

    fun upsertSession(context: Context, session: ChatSession): List<ChatSession> {
        if (session.messages.isEmpty()) return loadSessions(context)
        val firstUser = session.messages.firstOrNull { it.speaker == "You" }?.text.orEmpty()
        val computedTitle = if (session.title == "New chat" && firstUser.isNotBlank()) {
            firstUser.replace(Regex("\\s+"), " ").trim().take(42)
        } else {
            session.title
        }
        val updated = session.copy(
            title = computedTitle,
            updatedAtMs = System.currentTimeMillis(),
            messages = session.messages.takeLast(MAX_LINES_PER_SESSION)
        )
        val list = loadSessions(context).filterNot { it.id == updated.id }.toMutableList()
        list.add(0, updated)
        val trimmed = list.take(MAX_SESSIONS)
        saveSessions(context, trimmed)
        return trimmed
    }

    fun deleteSession(context: Context, sessionId: String): List<ChatSession> {
        val remaining = loadSessions(context).filterNot { it.id == sessionId }
        saveSessions(context, remaining)
        return remaining
    }

    fun clearAll(context: Context) {
        runCatching { File(context.filesDir, SESSIONS_FILE).delete() }
        runCatching { File(context.filesDir, LEGACY_FILE).delete() }
    }

    private fun saveSessions(context: Context, sessions: List<ChatSession>) {
        runCatching {
            val array = JSONArray()
            sessions.take(MAX_SESSIONS).forEach { s ->
                val msgsArr = JSONArray()
                s.messages.takeLast(MAX_LINES_PER_SESSION).forEach { line ->
                    msgsArr.put(
                        JSONObject()
                            .put("speaker", line.speaker)
                            .put("text", line.text)
                            .put("meta", line.meta)
                            .put("timestampMs", line.timestampMs)
                    )
                }
                array.put(
                    JSONObject()
                        .put("id", s.id)
                        .put("serverConversationId", s.serverConversationId ?: "")
                        .put("title", s.title)
                        .put("updatedAtMs", s.updatedAtMs)
                        .put("messages", msgsArr)
                )
            }
            val file = File(context.filesDir, SESSIONS_FILE)
            val tmp = File(context.filesDir, "$SESSIONS_FILE.tmp")
            tmp.writeText(array.toString(), Charsets.UTF_8)
            tmp.renameTo(file)
        }
    }

    private fun migrateLegacy(context: Context): ChatSession? {
        val legacy = File(context.filesDir, LEGACY_FILE)
        if (!legacy.exists()) return null
        return runCatching {
            val array = JSONArray(legacy.readText(Charsets.UTF_8))
            val lines = buildList {
                for (i in 0 until array.length()) {
                    val obj = array.optJSONObject(i) ?: continue
                    val speaker = obj.optString("speaker", "")
                    val text = obj.optString("text", "")
                    if (speaker.isNotBlank() && text.isNotBlank()) {
                        add(ChatLine(speaker, text, obj.optString("meta", ""), obj.optLong("timestampMs", 0L)))
                    }
                }
            }
            legacy.delete()
            if (lines.isEmpty()) null
            else {
                val title = lines.firstOrNull { it.speaker == "You" }?.text?.take(42)?.ifBlank { "Previous chat" } ?: "Previous chat"
                ChatSession(title = title, messages = lines)
            }
        }.getOrNull()
    }
}
