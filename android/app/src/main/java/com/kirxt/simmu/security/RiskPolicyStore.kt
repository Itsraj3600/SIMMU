package com.kirxt.simmu.security

import android.content.Context

data class SmartRiskPolicy(
    val tier1AutoExecute: Boolean = true,
    val tier2ImpactApproval: Boolean = true,
    val tier3HardGuard: Boolean = true
)

/**
 * Stores Simmu's 3-tier Smart Risk Engine settings locally so every
 * phone/voice action respects the user's autonomy rules immediately.
 */
object RiskPolicyStore {
    private const val PREFS = "simmu_risk_policy"
    private const val KEY_T1 = "tier1_auto_execute"
    private const val KEY_T2 = "tier2_impact_approval"
    private const val KEY_T3 = "tier3_hard_guard"

    fun load(context: Context): SmartRiskPolicy {
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return SmartRiskPolicy(
            tier1AutoExecute = p.getBoolean(KEY_T1, true),
            tier2ImpactApproval = p.getBoolean(KEY_T2, true),
            tier3HardGuard = p.getBoolean(KEY_T3, true)
        )
    }

    fun save(context: Context, policy: SmartRiskPolicy) {
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean(KEY_T1, policy.tier1AutoExecute)
            .putBoolean(KEY_T2, policy.tier2ImpactApproval)
            .putBoolean(KEY_T3, policy.tier3HardGuard)
            .apply()
    }
}
