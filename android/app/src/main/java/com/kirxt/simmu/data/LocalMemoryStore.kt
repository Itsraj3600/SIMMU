package com.kirxt.simmu.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

enum class MemorySyncMode(val label: String) {
    LOCAL_ONLY("Local Only"),
    BACKEND("Backend"),
    CLOUDFLARE_D1("Cloudflare D1"),
    SUPABASE("Supabase")
}

data class LocalMemoryFact(
    val id: Long,
    val content: String,
    val category: String,
    val createdAt: Long
)

/**
 * On-device SQLite FTS5 persistent memory store for offline-accessible recall.
 */
class LocalMemoryStore(context: Context) : SQLiteOpenHelper(context, DB_NAME, null, DB_VERSION) {

    companion object {
        private const val DB_NAME = "simmu_local_memory.db"
        private const val DB_VERSION = 1
        private const val PREFS_NAME = "simmu_memory_prefs"
        private const val KEY_SYNC_MODE = "memory_sync_mode"
    }

    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE IF NOT EXISTS memory_facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL UNIQUE COLLATE NOCASE,
                category TEXT NOT NULL DEFAULT 'fact',
                created_at INTEGER NOT NULL
            )
            """.trimIndent()
        )
        try {
            db.execSQL(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memory_facts_fts USING fts5(
                    content,
                    category,
                    content='memory_facts',
                    content_rowid='id'
                )
                """.trimIndent()
            )
            db.execSQL(
                """
                CREATE TRIGGER IF NOT EXISTS memory_facts_ai AFTER INSERT ON memory_facts BEGIN
                    INSERT INTO memory_facts_fts(rowid, content, category) VALUES (new.id, new.content, new.category);
                END
                """.trimIndent()
            )
            db.execSQL(
                """
                CREATE TRIGGER IF NOT EXISTS memory_facts_ad AFTER DELETE ON memory_facts BEGIN
                    INSERT INTO memory_facts_fts(memory_facts_fts, rowid, content, category) VALUES ('delete', old.id, old.content, old.category);
                END
                """.trimIndent()
            )
        } catch (_: Throwable) {
            // Fallback to LIKE search if device SQLite build lacks FTS5
        }
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        onCreate(db)
    }

    fun getSyncMode(): MemorySyncMode {
        val raw = prefs.getString(KEY_SYNC_MODE, MemorySyncMode.LOCAL_ONLY.name)
        return MemorySyncMode.entries.firstOrNull { it.name == raw } ?: MemorySyncMode.LOCAL_ONLY
    }

    fun setSyncMode(mode: MemorySyncMode) {
        prefs.edit().putString(KEY_SYNC_MODE, mode.name).apply()
    }

    fun addFact(content: String, category: String = "fact"): Long {
        val cleaned = content.trim()
        if (cleaned.length < 3) return -1L
        val cv = ContentValues().apply {
            put("content", cleaned)
            put("category", category)
            put("created_at", System.currentTimeMillis())
        }
        return writableDatabase.insertWithOnConflict(
            "memory_facts",
            null,
            cv,
            SQLiteDatabase.CONFLICT_REPLACE
        )
    }

    fun listFacts(limit: Int = 50): List<LocalMemoryFact> {
        val out = mutableListOf<LocalMemoryFact>()
        readableDatabase.rawQuery(
            "SELECT id, content, category, created_at FROM memory_facts ORDER BY created_at DESC LIMIT ?",
            arrayOf(limit.toString())
        ).use { c ->
            while (c.moveToNext()) {
                out.add(LocalMemoryFact(c.getLong(0), c.getString(1), c.getString(2), c.getLong(3)))
            }
        }
        return out
    }

    fun searchFacts(query: String, limit: Int = 10): List<LocalMemoryFact> {
        val q = query.trim()
        if (q.isBlank()) return listFacts(limit)
        val out = mutableListOf<LocalMemoryFact>()
        try {
            val ftsQuery = q.split(Regex("\\s+"))
                .filter { it.length >= 2 }
                .take(6)
                .joinToString(" OR ") { "\"${it.replace("\"", "")}\"*" }
            if (ftsQuery.isNotBlank()) {
                readableDatabase.rawQuery(
                    """
                    SELECT m.id, m.content, m.category, m.created_at
                    FROM memory_facts_fts f
                    JOIN memory_facts m ON m.id = f.rowid
                    WHERE memory_facts_fts MATCH ?
                    ORDER BY bm25(memory_facts_fts), m.created_at DESC
                    LIMIT ?
                    """.trimIndent(),
                    arrayOf(ftsQuery, limit.toString())
                ).use { c ->
                    while (c.moveToNext()) {
                        out.add(LocalMemoryFact(c.getLong(0), c.getString(1), c.getString(2), c.getLong(3)))
                    }
                }
                if (out.isNotEmpty()) return out
            }
        } catch (_: Throwable) {
            // Fall through to LIKE query
        }
        readableDatabase.rawQuery(
            "SELECT id, content, category, created_at FROM memory_facts WHERE content LIKE ? ORDER BY created_at DESC LIMIT ?",
            arrayOf("%$q%", limit.toString())
        ).use { c ->
            while (c.moveToNext()) {
                out.add(LocalMemoryFact(c.getLong(0), c.getString(1), c.getString(2), c.getLong(3)))
            }
        }
        return out
    }

    fun deleteFact(id: Long): Boolean {
        return writableDatabase.delete("memory_facts", "id = ?", arrayOf(id.toString())) > 0
    }
}
