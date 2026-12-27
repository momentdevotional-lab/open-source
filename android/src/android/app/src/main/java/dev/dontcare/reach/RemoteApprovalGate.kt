package dev.dontcare.reach

import dev.dontcare.guard.GateOutcome
import dev.dontcare.guard.GuardKind
import dev.dontcare.guard.RiskAssessment
import dev.dontcare.guard.RiskClass
import dev.dontcare.guard.RiskGate
import org.json.JSONObject

/** The same scoped grants for a direct mention and a model-delegated task. */
object RemoteApprovalGate {
    fun assessment(event: JSONObject, name: String): RiskAssessment {
        val target = RemoteApprovalKey.target(event)
        return RiskAssessment(
            when (event.optString("risk").lowercase()) {
                "destructive", "delete" -> RiskClass.DESTRUCTIVE
                "outbound", "send", "network" -> RiskClass.OUTBOUND
                "money", "payment" -> RiskClass.MONEY
                "install" -> RiskClass.INSTALL
                else -> RiskClass.DESTRUCTIVE
            },
            event.optString("reason").ifBlank { "asked by $name" },
            target,
            rememberable = target != null,
            wireRisk = event.optString("risk").lowercase(),
        )
    }

    suspend fun check(
        sessionId: String?,
        deviceId: String,
        name: String,
        assessment: RiskAssessment,
        preview: String,
    ): GateOutcome =
        RiskGate.check(
            sessionId ?: "pc",
            GuardKind.COMPUTER,
            assessment.copy(
                target = assessment.target?.let {
                    RemoteApprovalKey.scoped(
                        deviceId,
                        assessment.wireRisk.orEmpty(),
                        it,
                    )
                },
            ),
            preview,
            pageUrl = name,
        )
}
