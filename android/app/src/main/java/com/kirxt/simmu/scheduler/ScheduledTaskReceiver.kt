package com.kirxt.simmu.scheduler

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import kotlin.concurrent.thread

class ScheduledTaskReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val taskId = intent.getStringExtra(SimmuTaskScheduler.EXTRA_TASK_ID)?.trim().orEmpty()
        if (taskId.isBlank()) return
        val pendingResult = goAsync()
        thread(name = "SimmuScheduledTaskExec", isDaemon = true) {
            try {
                val task = ScheduledTaskStore.getById(context, taskId)
                if (task != null && task.status == ScheduledTask.STATUS_SCHEDULED) {
                    SimmuTaskScheduler.executeTaskNow(context.applicationContext, task)
                }
            } finally {
                pendingResult.finish()
            }
        }
    }
}
