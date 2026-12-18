package com.kirxt.simmu.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.nio.charset.StandardCharsets
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class TokenStore(context: Context) {
    private val preferences = context.getSharedPreferences("simmu_secure_store", Context.MODE_PRIVATE)

    private fun encryptionKey(): SecretKey {
        val keyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (keyStore.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setRandomizedEncryptionRequired(true)
            .build()
        generator.init(spec)
        return generator.generateKey()
    }

    private fun saveEncrypted(ivKey: String, dataKey: String, value: String) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, encryptionKey())
        val encrypted = cipher.doFinal(value.toByteArray(StandardCharsets.UTF_8))
        preferences.edit()
            .putString(ivKey, Base64.encodeToString(cipher.iv, Base64.NO_WRAP))
            .putString(dataKey, Base64.encodeToString(encrypted, Base64.NO_WRAP))
            .apply()
    }

    private fun readEncrypted(ivKey: String, dataKey: String): String? {
        val ivText = preferences.getString(ivKey, null) ?: return null
        val dataText = preferences.getString(dataKey, null) ?: return null
        return try {
            val iv = Base64.decode(ivText, Base64.NO_WRAP)
            val encrypted = Base64.decode(dataText, Base64.NO_WRAP)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, encryptionKey(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(encrypted), StandardCharsets.UTF_8)
        } catch (_: Exception) {
            null
        }
    }

    fun saveToken(value: String) {
        val token = value.trim()
        require(token.length in 20..256) { "The device token length is invalid." }
        saveEncrypted(KEY_IV, KEY_DATA, token)
    }

    fun getToken(): String? {
        val v = readEncrypted(KEY_IV, KEY_DATA)
        if (v == null && preferences.contains(KEY_DATA)) clearToken()
        return v
    }

    fun clearToken() {
        preferences.edit()
            .remove(KEY_IV)
            .remove(KEY_DATA)
            .remove(KEY_CONVERSATION)
            .apply()
    }

    fun saveGeminiLiveKey(apiKey: String) {
        val trimmed = apiKey.trim()
        if (trimmed.isBlank()) {
            clearGeminiLiveKey()
            return
        }
        saveEncrypted(KEY_GEMINI_IV, KEY_GEMINI_DATA, trimmed)
    }

    fun getGeminiLiveKey(): String? = readEncrypted(KEY_GEMINI_IV, KEY_GEMINI_DATA)

    fun clearGeminiLiveKey() {
        preferences.edit().remove(KEY_GEMINI_IV).remove(KEY_GEMINI_DATA).apply()
    }

    fun getLiveVoiceName(): String = preferences.getString(KEY_LIVE_VOICE, "Aoede") ?: "Aoede"

    fun saveLiveVoiceName(name: String) {
        preferences.edit().putString(KEY_LIVE_VOICE, name).apply()
    }

    fun getConversationId(): String? = preferences.getString(KEY_CONVERSATION, null)

    fun saveConversationId(value: String) {
        if (value.matches(Regex("[A-Za-z0-9_-]{1,80}"))) {
            preferences.edit().putString(KEY_CONVERSATION, value).apply()
        }
    }

    private companion object {
        const val KEY_ALIAS = "com.kirxt.simmu.device-token"
        const val KEY_IV = "token_iv"
        const val KEY_DATA = "token_ciphertext"
        const val KEY_GEMINI_IV = "gemini_live_iv"
        const val KEY_GEMINI_DATA = "gemini_live_ciphertext"
        const val KEY_LIVE_VOICE = "gemini_live_voice"
        const val KEY_CONVERSATION = "conversation_id"
    }
}
