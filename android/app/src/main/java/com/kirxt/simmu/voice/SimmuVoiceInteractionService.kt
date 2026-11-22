package com.kirxt.simmu.voice

import android.os.Bundle
import android.service.voice.VoiceInteractionService

class SimmuVoiceInteractionService : VoiceInteractionService() {
    override fun onReady() {
        super.onReady()
    }

    override fun onLaunchVoiceAssistFromKeyguard() {
        super.onLaunchVoiceAssistFromKeyguard()
        showSession(Bundle(), 0)
    }
}
