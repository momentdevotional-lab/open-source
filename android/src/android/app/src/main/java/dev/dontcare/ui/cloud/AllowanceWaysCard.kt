package dev.dontcare.ui.cloud

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.dontcare.cloud.AllowanceSignal
import dev.dontcare.cloud.OwnKeyPresets
import dev.dontcare.ui.home.MuseTones

/** Empty fallback — DON'T CARE does not point to upstream creator docs. */
const val OWN_KEY_DOCS = ""

/** In-app deep link opening the provider setup pre-filled for Alibaba Cloud Bailian (Qwen). */
val OWN_KEY_DEEP_LINK: String = OwnKeyPresets.deepLink(OwnKeyPresets.BAILIAN)

/** In-app deep link opening the provider setup for OpenRouter sign-in. */
val OWN_KEY_OPENROUTER_DEEP_LINK: String = OwnKeyPresets.deepLink(OwnKeyPresets.OPENROUTER, signIn = true)

/**
 * DON'T CARE has no internal token allowance, invite bonuses, or billing restrictions.
 * This card simply points users to configure their own provider API keys.
 */
@Composable
fun AllowanceWaysCard(
    info: AllowanceSignal.Exhausted,
    exhausted: Boolean,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    Surface(
        shape = RoundedCornerShape(22.dp),
        color = MuseTones.surface,
        border = BorderStroke(1.dp, MuseTones.hairline),
        modifier = modifier.fillMaxWidth().widthIn(max = 400.dp),
    ) {
        Column(Modifier.padding(16.dp)) {
            Text(
                text = "Use your own provider API key",
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                text = "DON'T CARE has no internal token allowance, subscriptions, or billing limits. Add your own API key (NVIDIA NIM, Qwen, OpenRouter, OpenAI, or local models). External provider quotas and charges are managed by each provider.",
                fontSize = 13.sp,
                lineHeight = 18.sp,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.height(12.dp))
            Button(
                onClick = {
                    com.openminis.app.ui.chat.ChatLinkResolver.dispatchDeepLink(
                        context,
                        "minis://settings/providers",
                    )
                },
                shape = RoundedCornerShape(14.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MuseTones.action,
                    contentColor = Color.White,
                ),
            ) {
                Text("Configure providers", fontSize = 13.sp, fontWeight = FontWeight.Medium)
            }
        }
    }
}
