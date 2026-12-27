package com.openminis.app.ui.settings

import android.content.Context
import android.content.Intent
import android.net.Uri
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
import androidx.compose.material.icons.outlined.Cloud
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.Public
import androidx.compose.material.icons.outlined.Terminal
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val ElectricCobalt = Color(0xFF2563EB)
private val ElectricCobaltBright = Color(0xFF3B82F6)
private val CobaltSoft = Color(0x262563EB)

private const val GDRIVE_PREFS = "dontcare_gdrive_prefs"
private const val GDRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
private const val GDRIVE_REDIRECT = "http://localhost"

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
 * Settings:
 * - Quick account sign-in (ChatGPT, Claude, Gemini) launching AddProvider with OAuth FIRST
 * - Built-in Google Drive Cloud Storage dialog (Client ID/Secret, OAuth http://localhost, >24h auto-clean)
 * - 5-slot workflow role assignment
 */
@Composable
fun DontCareWorkflowCard(
    onProvidersClick: () -> Unit,
    onModelsClick: () -> Unit,
    onHandsClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences(GDRIVE_PREFS, Context.MODE_PRIVATE) }

    var showDriveDialog by remember { mutableStateOf(false) }
    var driveClientId by remember { mutableStateOf(prefs.getString("client_id", "") ?: "") }
    var driveClientSecret by remember { mutableStateOf(prefs.getString("client_secret", "") ?: "") }
    var driveAuthCode by remember { mutableStateOf("") }
    var driveConnected by remember { mutableStateOf(!prefs.getString("auth_code", "").isNullOrBlank()) }
    var autoCleanLocal by remember { mutableStateOf(prefs.getBoolean("auto_clean_local", false)) }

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
                    text = "Don't Care AI · Accounts & Router",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = fg,
                )
                Text(
                    text = "Sign in with AI account or use API key",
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
                        text = "Sign In",
                        color = Color.White,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
            }
        }

        Spacer(Modifier.height(10.dp))

        // Quick direct sign-in chips: ChatGPT, Claude, Gemini, Google Drive
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf("ChatGPT", "Claude", "Gemini").forEach { label ->
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(CobaltSoft)
                        .clickable(onClick = onProvidersClick)
                        .padding(vertical = 8.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = label,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = ElectricCobaltBright,
                    )
                }
            }
        }

        Spacer(Modifier.height(8.dp))

        // Native Google Drive Cloud Storage row
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(CobaltSoft)
                .border(1.dp, ElectricCobalt.copy(alpha = 0.4f), RoundedCornerShape(14.dp))
                .clickable { showDriveDialog = true }
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Outlined.Cloud,
                contentDescription = "Google Drive",
                tint = ElectricCobaltBright,
                modifier = Modifier.size(20.dp),
            )
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Google Drive Cloud Storage",
                    fontSize = 13.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = fg,
                )
                Text(
                    text = if (driveConnected) {
                        "Connected · DontCareAI_Cloud_Storage/Models/"
                    } else {
                        "Tap to connect OAuth 2.0 (logs, screenshots, .gguf)"
                    },
                    fontSize = 11.5.sp,
                    color = muted,
                )
            }
            Text(
                text = if (driveConnected) "ON" else "Setup",
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                color = if (driveConnected) Color(0xFF34D399) else ElectricCobaltBright,
            )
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

    if (showDriveDialog) {
        AlertDialog(
            onDismissRequest = { showDriveDialog = false },
            title = { Text("Google Drive Cloud Storage") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "Folder: DontCareAI_Cloud_Storage/Models/\nScope: drive.file · Redirect: http://localhost",
                        fontSize = 12.sp,
                        color = muted,
                    )
                    OutlinedTextField(
                        value = driveClientId,
                        onValueChange = { driveClientId = it },
                        label = { Text("Google OAuth Client ID") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = driveClientSecret,
                        onValueChange = { driveClientSecret = it },
                        label = { Text("Google OAuth Client Secret") },
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Button(
                        onClick = {
                            if (driveClientId.isNotBlank()) {
                                prefs.edit()
                                    .putString("client_id", driveClientId.trim())
                                    .putString("client_secret", driveClientSecret.trim())
                                    .apply()
                                val authUri = Uri.parse("https://accounts.google.com/o/oauth2/v2/auth")
                                    .buildUpon()
                                    .appendQueryParameter("client_id", driveClientId.trim())
                                    .appendQueryParameter("redirect_uri", GDRIVE_REDIRECT)
                                    .appendQueryParameter("response_type", "code")
                                    .appendQueryParameter("scope", GDRIVE_SCOPE)
                                    .appendQueryParameter("access_type", "offline")
                                    .appendQueryParameter("prompt", "consent")
                                    .build()
                                context.startActivity(Intent(Intent.ACTION_VIEW, authUri))
                            }
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = ElectricCobalt),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text("Connect Google Drive")
                    }
                    OutlinedTextField(
                        value = driveAuthCode,
                        onValueChange = { driveAuthCode = it },
                        label = { Text("Paste authorization code") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(
                            checked = autoCleanLocal,
                            onCheckedChange = {
                                autoCleanLocal = it
                                prefs.edit().putBoolean("auto_clean_local", it).apply()
                            },
                        )
                        Text("Auto-Clean local files >24h after upload", fontSize = 12.sp)
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        prefs.edit()
                            .putString("client_id", driveClientId.trim())
                            .putString("client_secret", driveClientSecret.trim())
                            .apply()
                        if (driveAuthCode.isNotBlank()) {
                            prefs.edit().putString("auth_code", driveAuthCode.trim()).apply()
                            driveConnected = true
                        }
                        showDriveDialog = false
                    },
                ) {
                    Text("Save")
                }
            },
            dismissButton = {
                TextButton(onClick = { showDriveDialog = false }) {
                    Text("Close")
                }
            },
        )
    }
}
