package com.kirxt.simmu.agent

import android.accessibilityservice.AccessibilityService
import android.os.Bundle
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo

enum class UiAutomationTaskType {
    PLAY_STORE_INSTALL,
    YOUTUBE_PLAY_FIRST,
    WHATSAPP_SEND
}

private data class QueuedUiTask(
    val type: UiAutomationTaskType,
    val query: String,
    val expiresAtMs: Long,
    var step: Int = 0
)

/**
 * Universal opt-in Android UI Agent across all apps.
 * - Executes explicit queued tasks (Play Store install, YouTube play, WhatsApp send)
 * - Exposes universal live screen inspection & interaction (read UI tree, tap text,
 *   type text, scroll, back, home, notifications, quick settings) for Simmu Live & chat
 * - Never reads password fields (isPassword == true).
 */
class SimmuUiAgentService : AccessibilityService() {

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
        isConnected = true
    }

    override fun onDestroy() {
        if (instance === this) instance = null
        isConnected = false
        super.onDestroy()
    }

    override fun onInterrupt() = Unit

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val task = activeTask ?: return
        if (System.currentTimeMillis() > task.expiresAtMs) {
            activeTask = null
            return
        }
        val pkg = event?.packageName?.toString().orEmpty()
        val root = rootInActiveWindow ?: return

        when (task.type) {
            UiAutomationTaskType.PLAY_STORE_INSTALL -> {
                if (pkg != "com.android.vending") return
                val installBtn = findClickableByText(root, listOf("Install", "Get", "Update"))
                if (installBtn != null) {
                    installBtn.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    activeTask = null
                    return
                }
                if (task.step == 0 && task.query.isNotBlank()) {
                    val match = findClickableContaining(root, task.query)
                    if (match != null) {
                        match.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                        task.step = 1
                    }
                }
            }

            UiAutomationTaskType.YOUTUBE_PLAY_FIRST -> {
                if (pkg != "com.google.android.youtube") return
                val target = findYouTubeVideoNode(root, task.query)
                if (target != null) {
                    target.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    activeTask = null
                }
            }

            UiAutomationTaskType.WHATSAPP_SEND -> {
                if (pkg != "com.whatsapp" && pkg != "com.whatsapp.w4b") return
                val sendBtn = findNodeByViewIdOrDesc(
                    root,
                    viewIds = listOf("com.whatsapp:id/send", "com.whatsapp.w4b:id/send"),
                    descriptions = listOf("Send")
                )
                if (sendBtn != null) {
                    sendBtn.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    activeTask = null
                }
            }
        }
    }

    private fun readScreenInternal(): String {
        val root = rootInActiveWindow ?: return "No active app window available."
        val pkg = root.packageName?.toString() ?: "unknown"
        // Security hardening: never read Simmu's own Vault/secure UI via Accessibility
        if (pkg == "com.kirxt.simmu") return "Simmu app is currently open."
        val items = mutableListOf<String>()
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        while (queue.isNotEmpty() && items.size < 45) {
            val node = queue.removeFirst()
            if (!node.isPassword) {
                val label = (node.text?.toString() ?: node.contentDescription?.toString()).orEmpty().trim()
                if (label.isNotBlank() && (node.isClickable || node.isEditable || label.length in 2..60)) {
                    val tag = when {
                        node.isEditable -> "[input]"
                        node.isClickable -> "[btn]"
                        else -> ""
                    }
                    val entry = "$tag ${label.take(60)}".trim()
                    if (items.none { it == entry }) items.add(entry)
                }
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return "App: $pkg | Elements: " + items.joinToString(" ; ")
    }

    private fun tapTextInternal(target: String): String {
        val root = rootInActiveWindow ?: return "No active screen to tap."
        val clean = target.trim()
        if (clean.isBlank()) return "Tell me what button or text to tap."
        // 1. Exact text match
        val exact = findClickableByText(root, listOf(clean))
        if (exact != null && exact.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
            return "Tapped \"$clean\"."
        }
        // 2. Substring / contentDescription match
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        while (queue.isNotEmpty()) {
            val node = queue.removeFirst()
            if (!node.isPassword) {
                val t = node.text?.toString().orEmpty()
                val d = node.contentDescription?.toString().orEmpty()
                if (t.contains(clean, true) || d.contains(clean, true)) {
                    val clickable = clickableAncestor(node)
                    if (clickable != null && clickable.performAction(AccessibilityNodeInfo.ACTION_CLICK)) {
                        return "Tapped \"$clean\"."
                    }
                }
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return "Couldn't find \"$clean\" on the current screen."
    }

    private fun typeTextInternal(text: String): String {
        val root = rootInActiveWindow ?: return "No active screen to type into."
        val target = findEditableNode(root) ?: return "No text input box found on screen."
        target.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        target.performAction(AccessibilityNodeInfo.ACTION_CLICK)
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        return if (target.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)) {
            "Typed \"$text\"."
        } else {
            "Couldn't type into that input box."
        }
    }

    private fun scrollInternal(forward: Boolean): String {
        val root = rootInActiveWindow ?: return "No active screen to scroll."
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        while (queue.isNotEmpty()) {
            val node = queue.removeFirst()
            if (node.isScrollable) {
                val act = if (forward) AccessibilityNodeInfo.ACTION_SCROLL_FORWARD else AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD
                if (node.performAction(act)) return if (forward) "Scrolled down." else "Scrolled up."
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return "Nothing scrollable on this screen."
    }

    private fun findEditableNode(root: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        var fallback: AccessibilityNodeInfo? = null
        while (queue.isNotEmpty()) {
            val node = queue.removeFirst()
            if (node.isEditable && !node.isPassword) {
                if (node.isFocused) return node
                if (fallback == null) fallback = node
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return fallback
    }

    private fun findClickableByText(root: AccessibilityNodeInfo, labels: List<String>): AccessibilityNodeInfo? {
        for (label in labels) {
            val nodes = root.findAccessibilityNodeInfosByText(label) ?: continue
            for (n in nodes) {
                val t = n.text?.toString()?.trim().orEmpty()
                if (t.equals(label, ignoreCase = true)) {
                    clickableAncestor(n)?.let { return it }
                }
            }
        }
        return null
    }

    private fun findClickableContaining(root: AccessibilityNodeInfo, query: String): AccessibilityNodeInfo? {
        val keyword = query.split(Regex("\\s+")).firstOrNull { it.length >= 3 } ?: query
        val nodes = root.findAccessibilityNodeInfosByText(keyword) ?: return null
        for (n in nodes) {
            if (n.className?.toString()?.contains("EditText", true) == true) continue
            clickableAncestor(n)?.let { return it }
        }
        return null
    }

    private fun findYouTubeVideoNode(root: AccessibilityNodeInfo, query: String): AccessibilityNodeInfo? {
        val keywords = query.lowercase().split(Regex("\\s+")).filter { it.length >= 3 }.take(3)
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        while (queue.isNotEmpty()) {
            val node = queue.removeFirst()
            val desc = (node.contentDescription?.toString() ?: node.text?.toString()).orEmpty().lowercase()
            if (desc.isNotBlank() && node.className?.toString()?.contains("EditText", true) != true) {
                val matchesQuery = keywords.any { desc.contains(it) }
                val looksLikeVideo = desc.contains("minute") || desc.contains("second") || desc.contains("views") || desc.contains("play video")
                if (matchesQuery && looksLikeVideo) {
                    clickableAncestor(node)?.let { return it }
                }
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return null
    }

    private fun findNodeByViewIdOrDesc(
        root: AccessibilityNodeInfo,
        viewIds: List<String>,
        descriptions: List<String>
    ): AccessibilityNodeInfo? {
        for (id in viewIds) {
            val found = root.findAccessibilityNodeInfosByViewId(id)
            if (!found.isNullOrEmpty()) {
                clickableAncestor(found.first())?.let { return it }
            }
        }
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        while (queue.isNotEmpty()) {
            val node = queue.removeFirst()
            val desc = node.contentDescription?.toString()?.trim().orEmpty()
            if (descriptions.any { desc.equals(it, ignoreCase = true) }) {
                clickableAncestor(node)?.let { return it }
            }
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return null
    }

    private fun clickableAncestor(node: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var cur: AccessibilityNodeInfo? = node
        var depth = 0
        while (cur != null && depth < 6) {
            if (cur.isClickable && cur.isEnabled) return cur
            cur = cur.parent
            depth++
        }
        return null
    }

    companion object {
        @Volatile var isConnected: Boolean = false
            private set

        @Volatile private var instance: SimmuUiAgentService? = null
        @Volatile private var activeTask: QueuedUiTask? = null

        fun queue(type: UiAutomationTaskType, query: String = "") {
            activeTask = QueuedUiTask(
                type = type,
                query = query.trim(),
                expiresAtMs = System.currentTimeMillis() + 14_000L
            )
        }

        fun lockScreen(): Boolean {
            val svc = instance ?: return false
            return if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.P) {
                svc.performGlobalAction(GLOBAL_ACTION_LOCK_SCREEN)
            } else {
                false
            }
        }

        fun readCurrentScreen(): String =
            instance?.readScreenInternal()
                ?: "Simmu Action Agent is not enabled yet. Enable it in Settings -> Simmu Action Agent."

        fun performScreenAction(action: String, target: String = "", text: String = ""): String {
            val svc = instance ?: return "Simmu Action Agent is not enabled yet. Enable it in Settings -> Simmu Action Agent."
            return when (action.lowercase().trim()) {
                "tap", "click" -> svc.tapTextInternal(target)
                "type", "input" -> svc.typeTextInternal(text.ifBlank { target })
                "scroll_down", "down" -> svc.scrollInternal(true)
                "scroll_up", "up" -> svc.scrollInternal(false)
                "back" -> if (svc.performGlobalAction(GLOBAL_ACTION_BACK)) "Went back." else "Couldn't go back."
                "home" -> if (svc.performGlobalAction(GLOBAL_ACTION_HOME)) "Went home." else "Couldn't go home."
                "recents" -> if (svc.performGlobalAction(GLOBAL_ACTION_RECENTS)) "Opened recent apps." else "Couldn't open recents."
                "notifications" -> if (svc.performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS)) "Opened notifications." else "Couldn't open notifications."
                "quick_settings" -> if (svc.performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS)) "Opened quick settings." else "Couldn't open quick settings."
                else -> "Unsupported screen action: $action"
            }
        }
    }
}
