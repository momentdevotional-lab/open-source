package com.openminis.app.ui.settings

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Public
import androidx.compose.material.icons.outlined.Terminal
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val ElectricCobalt = Color(0xFF2563EB)
private val ElectricCobaltBright = Color(0xFF3B82F6)
private val CobaltSoft = Color(0x262563EB)

private data class WorkflowRoleItem(
    val id: String,
    val title: String,
    val subtitle: String,
    val icon: ImageVector,
    val guarded: Boolean = false,
)

private val FIVE_WORKFLOW_ROLES = listOf(
    WorkflowRoleItem("chat", "Chat & General Assistant", "Memory, routing & replies", Icons.Outlined.ChatBubbleOutline),
    WorkflowRoleItem("coding", "Coding & Terminal", "Code edits, tests & shell", Icons.Outlined.Terminal, guarded = true),
    WorkflowRoleItem("web_search", "Web Search & Research", "Live web docs & checks", Icons.Outlined.Public),
    WorkflowRoleItem("computer_use", "Screen & Linux Control", "Live cursor & GUI actions", Icons.Outlined.Computer, guarded = true),
    WorkflowRoleItem("automation", "Automation & Orchestrator", "Multi-step workflows", Icons.Outlined.AutoAwesome, guarded = true),
)

/**
 * Native Android Don't Care AI 60/30/10 Electric Cobalt Blue hub card shown at the top of
 * Settings: strict API-key-gated providers + 5-slot workflow role assignment.
 */
@Composable
fun DontCareWorkflowCard(
    onProvidersClick: () -> Unit,
    onModelsClick: () -> Unit,
    onHandsClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val surface = MaterialTheme.colorScheme.surfaceContainer
    val outline = MaterialTheme.colorScheme.outline
    val fg = MaterialTheme.colorScheme.onSurface
    val muted = MaterialTheme.colorScheme.onSurfaceVariant

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(surface)
            .border(1.dp, outline.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
            .padding(16.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Don't Care AI · 5-Role Router",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = fg,
                )
                Text(
                    text = "Strict API-key gating · Electric Cobalt Blue",
                    fontSize = 12.sp,
                    color = muted,
                )
            }
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(ElectricCobalt)
                    .clickable(onClick = onProvidersClick)
                    .padding(horizontal = 10.dp, vertical = 6.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Outlined.Key,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(13.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        text = "API Keys",
                        color = Color.White,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        FIVE_WORKFLOW_ROLES.forEach { role ->
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 4.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.65f))
                    .clickable {
                        if (role.id == "computer_use") onHandsClick() else onModelsClick()
                    }
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .size(34.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(CobaltSoft),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = role.icon,
                        contentDescription = role.title,
                        tint = ElectricCobaltBright,
                        modifier = Modifier.size(18.dp),
                    )
                }
                Spacer(Modifier.width(10.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = role.title,
                        fontSize = 13.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = fg,
                    )
                    Text(
                        text = role.subtitle,
                        fontSize = 11.5.sp,
                        color = muted,
                    )
                }
                if (role.guarded) {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(999.dp))
                            .background(Color(0x26F59E0B))
                            .padding(horizontal = 7.dp, vertical = 2.dp),
                    ) {
                        Text(
                            text = "Guarded",
                            fontSize = 10.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = Color(0xFFFBBF24),
                        )
                    }
                }
            }
        }
    }
}
