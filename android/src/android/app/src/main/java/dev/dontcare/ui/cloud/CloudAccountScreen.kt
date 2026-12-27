package dev.dontcare.ui.cloud

import android.content.Context
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.Code
import androidx.compose.material.icons.outlined.Hub
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Terminal
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.dontcare.ui.home.MuseTones
import dev.dontcare.ui.muse.MuseTopAppBar

const val NOTICE_URL = ""

/** Format a currency amount cleanly (kept for compatibility with existing callers). */
internal fun money(v: Double): String = String.format(java.util.Locale.US, "%.2f", v)

private data class AgentRoleSpec(
    val id: String,
    val title: String,
    val description: String,
    val tools: String,
    val icon: ImageVector,
)

private val FIVE_AGENT_ROLES = listOf(
    AgentRoleSpec(
        id = "chat_control",
        title = "Chat Control Agent",
        description = "Primary conversation, reasoning, planning, and routing to other agents.",
        tools = "Tools: chat · memory",
        icon = Icons.Outlined.Hub,
    ),
    AgentRoleSpec(
        id = "terminal_control",
        title = "Terminal Control Agent",
        description = "Runs Alpine Linux PRoot shell commands with security confirmation.",
        tools = "Tools: shell · filesystem",
        icon = Icons.Outlined.Terminal,
    ),
    AgentRoleSpec(
        id = "coding",
        title = "Coding Agent",
        description = "Writes, debugs, edits, and refactors code inside your workspace.",
        tools = "Tools: code · filesystem · git",
        icon = Icons.Outlined.Code,
    ),
    AgentRoleSpec(
        id = "research",
        title = "Research Agent",
        description = "Searches the web, reads pages, and synthesizes cited answers.",
        tools = "Tools: web · browser · memory",
        icon = Icons.Outlined.Search,
    ),
    AgentRoleSpec(
        id = "automation",
        title = "Automation Agent",
        description = "Runs scheduled workflows, MCP servers, and connected app actions.",
        tools = "Tools: scheduler · mcp · apps",
        icon = Icons.Outlined.AutoAwesome,
    ),
)

private const val ROLE_PREFS = "dontcare_agent_roles"

private fun isRoleEnabled(context: Context, id: String): Boolean =
    context.getSharedPreferences(ROLE_PREFS, Context.MODE_PRIVATE).getBoolean(id, true)

private fun setRoleEnabled(context: Context, id: String, enabled: Boolean) {
    context.getSharedPreferences(ROLE_PREFS, Context.MODE_PRIVATE).edit().putBoolean(id, enabled).apply()
}

/**
 * DON'T CARE Local Account, Providers & 5-Agent Workflow hub.
 * Replaces the original creator's cloud account, credit balance, and invite UI.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CloudAccountScreen(
    onBack: () -> Unit,
    onSignIn: () -> Unit,
    onOpenProvider: (instanceId: String) -> Unit,
    onOpenModelGroups: () -> Unit,
    onOpenDataControls: () -> Unit = {},
    onAskDevice: ((name: String) -> Unit)? = null,
) {
    val context = LocalContext.current
    var hasAccount by remember { mutableStateOf(DontCareLocalAuth.hasAccount(context)) }
    var loggedIn by remember { mutableStateOf(DontCareLocalAuth.isLoggedIn(context)) }
    val email = remember(hasAccount, loggedIn) { DontCareLocalAuth.email(context) }
    var showDeleteDialog by remember { mutableStateOf(false) }

    val roleStates = remember {
        mutableStateMapOf<String, Boolean>().apply {
            FIVE_AGENT_ROLES.forEach { put(it.id, isRoleEnabled(context, it.id)) }
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        MuseTopAppBar(
            title = { Text("Local Account & Agents", fontWeight = FontWeight.SemiBold) },
            navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Back")
                }
            },
        )
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            // Local account card
            Surface(
                shape = RoundedCornerShape(22.dp),
                color = MuseTones.surface,
                border = BorderStroke(1.dp, MuseTones.hairline),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Icon(Icons.Outlined.Person, contentDescription = null, tint = MuseTones.action)
                        Column {
                            Text(
                                text = if (hasAccount && loggedIn) email else "Local Mode (No Account Required)",
                                fontSize = 15.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = "Stored only on this device · Email is a local identifier, not verified online.",
                                fontSize = 12.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(
                            onClick = onSignIn,
                            shape = RoundedCornerShape(14.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = MuseTones.action,
                                contentColor = Color.White,
                            ),
                        ) {
                            Text(if (hasAccount && loggedIn) "Lock / Switch" else "Set Local Account")
                        }
                        if (hasAccount && loggedIn) {
                            OutlinedButton(
                                onClick = {
                                    DontCareLocalAuth.signOut(context)
                                    loggedIn = false
                                },
                                shape = RoundedCornerShape(14.dp),
                            ) {
                                Text("Sign Out")
                            }
                        }
                        if (hasAccount) {
                            TextButton(onClick = { showDeleteDialog = true }) {
                                Text("Delete", color = MaterialTheme.colorScheme.error)
                            }
                        }
                    }
                }
            }

            // No credits / models notice
            Surface(
                shape = RoundedCornerShape(22.dp),
                color = MuseTones.fill,
                border = BorderStroke(1.dp, MuseTones.hairline),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "No Credits · Direct Models & NVIDIA NIM",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface,
                    )
                    Text(
                        text = "DON'T CARE has no internal token allowance, credits, or billing wall. Use your own API keys (NVIDIA NIM, Qwen, OpenRouter, OpenAI, Anthropic, Gemini) or local models (Ollama).",
                        fontSize = 13.sp,
                        lineHeight = 18.sp,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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
                            Text("Manage Providers")
                        }
                        OutlinedButton(
                            onClick = onOpenModelGroups,
                            shape = RoundedCornerShape(14.dp),
                        ) {
                            Text("Model Groups")
                        }
                    }
                }
            }

            // 5 Specialized Agent Roles
            Text(
                text = "5 Specialized Workflow Agents",
                fontSize = 16.sp,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.padding(top = 4.dp, start = 4.dp),
            )
            FIVE_AGENT_ROLES.forEach { role ->
                val enabled = roleStates[role.id] ?: true
                Surface(
                    shape = RoundedCornerShape(20.dp),
                    color = MuseTones.surface,
                    border = BorderStroke(1.dp, MuseTones.hairline),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier = Modifier.padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Icon(
                            role.icon,
                            contentDescription = null,
                            tint = if (enabled) MuseTones.action else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(24.dp),
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = role.title,
                                fontSize = 14.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurface,
                            )
                            Text(
                                text = role.description,
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            Text(
                                text = role.tools,
                                fontSize = 11.sp,
                                color = MuseTones.action,
                                modifier = Modifier.padding(top = 2.dp),
                            )
                        }
                        Switch(
                            checked = enabled,
                            onCheckedChange = { checked ->
                                roleStates[role.id] = checked
                                setRoleEnabled(context, role.id, checked)
                            },
                        )
                    }
                }
            }

            Spacer(Modifier.height(16.dp))
        }
    }

    if (showDeleteDialog) {
        AlertDialog(
            onDismissRequest = { showDeleteDialog = false },
            title = { Text("Delete local account?") },
            text = { Text("This removes your local email and password from this device. Your chats and providers stay local.") },
            confirmButton = {
                TextButton(onClick = {
                    DontCareLocalAuth.deleteAccount(context)
                    hasAccount = false
                    loggedIn = false
                    showDeleteDialog = false
                }) {
                    Text("Delete", color = MaterialTheme.colorScheme.error)
                }
            },
            dismissButton = {
                TextButton(onClick = { showDeleteDialog = false }) { Text("Cancel") }
            },
        )
    }
}
