package com.kirxt.simmu.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import com.kirxt.simmu.data.EncryptedVaultRecord
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class VaultEntry(
    val id: String = UUID.randomUUID().toString(),
    val title: String,
    val url: String = "",
    val username: String,
    val password: String,
    val notes: String = ""
)

/**
 * Client-side AES-256-GCM encryption backed by Android Keystore.
 * Plaintext passwords never leave this device or touch disk unencrypted.
 */
object VaultCryptoStore {
    private const val KEY_ALIAS = "com.kirxt.simmu.vault-master"
    private const val CACHE_FILE = "simmu_vault_encrypted.json"

    private fun vaultKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (keyStore.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setKeySize(256)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true)
            .build()
        generator.init(spec)
        return generator.generateKey()
    }

    fun encrypt(entry: VaultEntry): EncryptedVaultRecord {
        val json = JSONObject()
            .put("id", entry.id)
            .put("title", entry.title)
            .put("url", entry.url)
            .put("username", entry.username)
            .put("password", entry.password)
            .put("notes", entry.notes)
            .toString()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, vaultKey())
        val ct = cipher.doFinal(json.toByteArray(StandardCharsets.UTF_8))
        return EncryptedVaultRecord(
            recordId = entry.id,
            ciphertext = Base64.encodeToString(ct, Base64.NO_WRAP),
            nonce = Base64.encodeToString(cipher.iv, Base64.NO_WRAP),
            algorithm = "AES-256-GCM",
            keyVersion = 1
        )
    }

    fun decrypt(record: EncryptedVaultRecord): VaultEntry? = runCatching {
        val iv = Base64.decode(record.nonce, Base64.NO_WRAP)
        val ct = Base64.decode(record.ciphertext, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, vaultKey(), GCMParameterSpec(128, iv))
        val raw = String(cipher.doFinal(ct), StandardCharsets.UTF_8)
        val obj = JSONObject(raw)
        VaultEntry(
            id = obj.optString("id", record.recordId),
            title = obj.optString("title", "Untitled"),
            url = obj.optString("url", ""),
            username = obj.optString("username", ""),
            password = obj.optString("password", ""),
            notes = obj.optString("notes", "")
        )
    }.getOrNull()

    fun loadEncryptedCache(context: Context): List<EncryptedVaultRecord> {
        val file = File(context.filesDir, CACHE_FILE)
        if (!file.exists()) return emptyList()
        return runCatching {
            val arr = JSONArray(file.readText(Charsets.UTF_8))
            buildList {
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    add(
                        EncryptedVaultRecord(
                            recordId = o.optString("record_id", ""),
                            ciphertext = o.optString("ciphertext", ""),
                            nonce = o.optString("nonce", ""),
                            algorithm = o.optString("algorithm", "AES-256-GCM"),
                            keyVersion = o.optInt("key_version", 1)
                        )
                    )
                }
            }
        }.getOrDefault(emptyList())
    }

    fun saveEncryptedCache(context: Context, records: List<EncryptedVaultRecord>) {
        runCatching {
            val arr = JSONArray()
            records.forEach { r ->
                arr.put(
                    JSONObject()
                        .put("record_id", r.recordId)
                        .put("ciphertext", r.ciphertext)
                        .put("nonce", r.nonce)
                        .put("algorithm", r.algorithm)
                        .put("key_version", r.keyVersion)
                )
            }
            val file = File(context.filesDir, CACHE_FILE)
            val tmp = File(context.filesDir, "$CACHE_FILE.tmp")
            tmp.writeText(arr.toString(), Charsets.UTF_8)
            tmp.renameTo(file)
        }
    }

    /**
     * Parses standard Chrome / Edge / Bitwarden / Samsung Pass CSV exports.
     */
    fun parsePasswordCsv(csvText: String): List<VaultEntry> {
        val rows = parseCsvRows(csvText)
        if (rows.size < 2) return emptyList()
        val header = rows.first().map { it.trim().lowercase() }
        fun col(vararg names: String): Int = names.firstNotNullOfOrNull { n ->
            header.indexOfFirst { it == n || it.contains(n) }.takeIf { it >= 0 }
        } ?: -1

        val nameIdx = col("name", "title", "site")
        val urlIdx = col("url", "website", "uri", "login_uri")
        val userIdx = col("username", "login_username", "user", "email")
        val passIdx = col("password", "login_password")
        val noteIdx = col("note", "notes", "extra")
        if (passIdx < 0) return emptyList()

        return rows.drop(1).mapNotNull { row ->
            val password = row.getOrNull(passIdx)?.trim().orEmpty()
            if (password.isBlank()) return@mapNotNull null
            val url = if (urlIdx >= 0) row.getOrNull(urlIdx)?.trim().orEmpty() else ""
            val title = (if (nameIdx >= 0) row.getOrNull(nameIdx)?.trim().orEmpty() else "")
                .ifBlank { url.removePrefix("https://").removePrefix("http://").substringBefore("/") }
                .ifBlank { "Imported credential" }
            val username = if (userIdx >= 0) row.getOrNull(userIdx)?.trim().orEmpty() else ""
            val notes = if (noteIdx >= 0) row.getOrNull(noteIdx)?.trim().orEmpty() else ""
            VaultEntry(title = title, url = url, username = username, password = password, notes = notes)
        }
    }

    private fun parseCsvRows(text: String): List<List<String>> {
        val rows = mutableListOf<List<String>>()
        val currentRow = mutableListOf<String>()
        val field = StringBuilder()
        var inQuotes = false
        var i = 0
        while (i < text.length) {
            val c = text[i]
            when {
                inQuotes && c == '"' -> {
                    if (i + 1 < text.length && text[i + 1] == '"') {
                        field.append('"'); i++
                    } else {
                        inQuotes = false
                    }
                }
                !inQuotes && c == '"' -> inQuotes = true
                !inQuotes && c == ',' -> {
                    currentRow.add(field.toString()); field.clear()
                }
                !inQuotes && (c == '\n' || c == '\r') -> {
                    if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                    currentRow.add(field.toString()); field.clear()
                    if (currentRow.any { it.isNotBlank() }) rows.add(currentRow.toList())
                    currentRow.clear()
                }
                else -> field.append(c)
            }
            i++
        }
        if (field.isNotEmpty() || currentRow.isNotEmpty()) {
            currentRow.add(field.toString())
            if (currentRow.any { it.isNotBlank() }) rows.add(currentRow.toList())
        }
        return rows
    }
}
