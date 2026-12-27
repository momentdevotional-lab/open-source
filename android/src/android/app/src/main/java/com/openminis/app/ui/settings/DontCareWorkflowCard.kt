package com.openminis.app.ui.settings

import android.annotation.SuppressLint
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.CookieManager
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Cloud
import androidx.compose.material.icons.outlined.Computer
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.Key
import androidx.compose.material.icons.outlined.OpenInBrowser
import androidx.compose.material.icons.outlined.Public
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Terminal
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.random.Random

private val ElectricCobalt = Color(0xFF2563EB)
private val ElectricCobaltBright = Color(0xFF3B82F6)
private val CobaltSoft = Color(0x262563EB)
private val ConnectedGreen = Color(0xFF10B981)
private val DangerRed = Color(0xFFEF4444)

private const val GDRIVE_PREFS = "dontcare_gdrive_prefs"
private const val AI_APP_PREFS = "dontcare_ai_apps_prefs"
private const val MODEL_PREFS = "dontcare_custom_models_prefs"
private const val SCHEDULE_PREFS = "dontcare_scheduled_tasks_prefs"
private const val GDRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
private const val GDRIVE_REDIRECT = "http://localhost"

private data class ConsumerAiApp(
    val id: String,
    val label: String,
    val webUrl: String,
    val packageName: String,
)

private val CONSUMER_AI_APPS = listOf(
    ConsumerAiApp("chatgpt", "ChatGPT", "https://chatgpt.com", "com.openai.chatgpt"),
    ConsumerAiApp("claude", "Claude", "https://claude.ai", "com.anthropic.claude"),
    ConsumerAiApp("gemini", "Gemini", "https://gemini.google.com", "com.google.android.apps.bard"),
    ConsumerAiApp("deepseek", "DeepSeek", "https://chat.deepseek.com", "com.deepseek.chat"),
)

private data class ConfiguredApiModel(
    val modelId: String,
    val provider: String,
    val baseUrl: String,
    val apiKey: String,
)

private data class ScheduledAgentTask(
    val id: String,
    val roleId: String,
    val task: String,
    val triggerAtMillis: Long,
    val autoRun: Boolean,
)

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

private fun autoDetectProvider(apiKey: String, customBaseUrl: String): Pair<String, String> {
    val cleanUrl = customBaseUrl.trim()
    val k = apiKey.trim()
    if (cleanUrl.isNotEmpty()) {
        return "Custom" to cleanUrl.trimEnd('/')
    }
    return when {
        k.startsWith("nvapi-") -> "NVIDIA NIM" to "https://integrate.api.nvidia.com/v1"
        k.startsWith("sk-or-") -> "OpenRouter" to "https://openrouter.ai/api/v1"
        k.startsWith("gsk_") -> "Groq" to "https://api.groq.com/openai/v1"
        k.startsWith("AIza") -> "Google Gemini" to "https://generativelanguage.googleapis.com/v1beta/openai"
        k.startsWith("sk-ant-") -> "Anthropic" to "https://api.anthropic.com/v1"
        k.startsWith("sk-") -> "OpenAI / Compatible" to "https://api.openai.com/v1"
        else -> "Custom" to "https://integrate.api.nvidia.com/v1"
    }
}

private fun loadModels(prefs: android.content.SharedPreferences): List<ConfiguredApiModel> {
    val raw = prefs.getString("models_json", "[]") ?: "[]"
    return try {
        val arr = JSONArray(raw)
        (0 until arr.length()).mapNotNull { i ->
            val obj = arr.optJSONObject(i) ?: return@mapNotNull null
            val id = obj.optString("modelId").trim()
            val key = obj.optString("apiKey").trim()
            if (id.isEmpty() || key.isEmpty()) null
            else ConfiguredApiModel(
                modelId = id,
                provider = obj.optString("provider", "Custom"),
                baseUrl = obj.optString("baseUrl", "https://integrate.api.nvidia.com/v1"),
                apiKey = key,
            )
        }
    } catch (_: Exception) {
        emptyList()
    }
}

private fun saveModels(prefs: android.content.SharedPreferences, models: List<ConfiguredApiModel>) {
    val arr = JSONArray()
    models.forEach { m ->
        arr.put(
            JSONObject()
                .put("modelId", m.modelId)
                .put("provider", m.provider)
                .put("baseUrl", m.baseUrl)
                .put("apiKey", m.apiKey),
        )
    }
    prefs.edit().putString("models_json", arr.toString()).apply()
}

private fun loadScheduledTasks(prefs: android.content.SharedPreferences): List<ScheduledAgentTask> {
    val raw = prefs.getString("tasks_json", "[]") ?: "[]"
    return try {
        val arr = JSONArray(raw)
        (0 until arr.length()).mapNotNull { i ->
            val obj = arr.optJSONObject(i) ?: return@mapNotNull null
            val task = obj.optString("task").trim()
            if (task.isEmpty()) null
            else ScheduledAgentTask(
                id = obj.optString("id", "$i"),
                roleId = obj.optString("roleId", "automation"),
                task = task,
                triggerAtMillis = obj.optLong("triggerAtMillis", System.currentTimeMillis()),
                autoRun = obj.optBoolean("autoRun", true),
            )
        }
    } catch (_: Exception) {
        emptyList()
    }
}

private fun saveScheduledTasks(prefs: android.content.SharedPreferences, tasks: List<ScheduledAgentTask>) {
    val arr = JSONArray()
    tasks.forEach { t ->
        arr.put(
            JSONObject()
                .put("id", t.id)
                .put("roleId", t.roleId)
                .put("task", t.task)
                .put("triggerAtMillis", t.triggerAtMillis)
                .put("autoRun", t.autoRun),
        )
    }
    prefs.edit().putString("tasks_json", arr.toString()).apply()
}

private fun maskKey(key: String): String {
    val k = key.trim()
    return if (k.length <= 8) "••••" else "${k.take(4)}…${k.takeLast(4)}"
}

/**
 * Native Android Don't Care AI 60/30/10 Electric Cobalt Blue hub card shown at the top of Settings:
 * 1. Quick-login Consumer AI App WebViews (separate from workflow routing).
 * 2. Strict API-Key-Gated Custom Model Manager (Model ID + API Key → auto-authorized, deletable).
 * 3. 5-Slot Workflow Router assigned ONLY to configured API models (auto-identifies assigned agents).
 * 4. Built-in Paste & Run Terminal dialog.
 * 5. Random-Time / Scheduled Autonomous Task runner (stored & managed directly).
 * 6. Google Drive Cloud Storage dialog (OAuth 2.0, DontCareAI_Cloud_Storage/Models/).
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun DontCareWorkflowCard(
    onProvidersClick: () -> Unit,
    onModelsClick: () -> Unit,
    onHandsClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val drivePrefs = remember { context.getSharedPreferences(GDRIVE_PREFS, Context.MODE_PRIVATE) }
    val appPrefs = remember { context.getSharedPreferences(AI_APP_PREFS, Context.MODE_PRIVATE) }
    val modelPrefs = remember { context.getSharedPreferences(MODEL_PREFS, Context.MODE_PRIVATE) }
    val schedPrefs = remember { context.getSharedPreferences(SCHEDULE_PREFS, Context.MODE_PRIVATE) }

    var activeWebApp by remember { mutableStateOf<ConsumerAiApp?>(null) }
    var linkedVersion by remember { mutableStateOf(0) }

    var configuredModels by remember { mutableStateOf(loadModels(modelPrefs)) }
    var roleVersion by remember { mutableStateOf(0) }
    var showAddModelDialog by remember { mutableStateOf(false) }
    var newModelId by remember { mutableStateOf("") }
    var newModelApiKey by remember { mutableStateOf("") }
    var newModelBaseUrl by remember { mutableStateOf("") }

    var showTerminalDialog by remember { mutableStateOf(false) }
    var termCommand by remember { mutableStateOf("") }
    var termOutput by remember { mutableStateOf("Ready. Paste a shell command and tap Run.") }
    var termRunning by remember { mutableStateOf(false) }

    var showScheduleDialog by remember { mutableStateOf(false) }
    var scheduledTasks by remember { mutableStateOf(loadScheduledTasks(schedPrefs)) }
    var schedTaskText by remember { mutableStateOf("") }
    var schedDelayMinutes by remember { mutableStateOf(Random.nextInt(15, 240)) }
    var schedAutoRun by remember { mutableStateOf(true) }

    var showDriveDialog by remember { mutableStateOf(false) }
    var driveClientId by remember { mutableStateOf(drivePrefs.getString("client_id", "") ?: "") }
    var driveClientSecret by remember { mutableStateOf(drivePrefs.getString("client_secret", "") ?: "") }
    var driveAuthCode by remember { mutableStateOf("") }
    var driveConnected by remember { mutableStateOf(!drivePrefs.getString("auth_code", "").isNullOrBlank()) }
    var autoCleanLocal by remember { mutableStateOf(drivePrefs.getBoolean("auto_clean_local", false)) }

    val surface = MaterialTheme.colorScheme.surfaceContainer
    val outline = MaterialTheme.colorScheme.outline
    val fg = MaterialTheme.colorScheme.onSurface
    val muted = MaterialTheme.colorScheme.onSurfaceVariant

    fun assignedModelFor(roleId: String): String {
        val saved = modelPrefs.getString("role_model_$roleId", "") ?: ""
        return if (saved.isNotEmpty() && configuredModels.any { it.modelId == saved }) saved else ""
    }

    fun removeModel(target: ConfiguredApiModel) {
        val updated = configuredModels.filterNot { it.modelId == target.modelId && it.apiKey == target.apiKey }
        configuredModels = updated
        saveModels(modelPrefs, updated)
        val ed = modelPrefs.edit()
        FIVE_WORKFLOW_ROLES.forEach { role ->
            if (modelPrefs.getString("role_model_${role.id}", "") == target.modelId) {
                ed.remove("role_model_${role.id}")
            }
        }
        ed.apply()
        roleVersion += 1
        Toast.makeText(context, "Deleted ${target.modelId}", Toast.LENGTH_SHORT).show()
    }

    fun runTermCommand(cmd: String) {
        val cleaned = cmd.trim()
        if (cleaned.isEmpty() || termRunning) return
        termRunning = true
        scope.launch {
            val result = withContext(Dispatchers.IO) {
                try {
                    val proc = ProcessBuilder("sh", "-c", cleaned)
                        .redirectErrorStream(true)
                        .start()
                    val finished = proc.waitFor(15, TimeUnit.SECONDS)
                    if (!finished) {
                        proc.destroyForcibly()
                        "Timed out after 15s"
                    } else {
                        val out = proc.inputStream.bufferedReader().readText().take(8000)
                        "$ $cleaned\n$out\n[exit ${proc.exitValue()}]"
                    }
                } catch (e: Exception) {
                    "$ $cleaned\nError: ${e.message}"
                }
            }
            termOutput = result
            termRunning = false
        }
    }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 8.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(surface)
            .border(1.dp, outline.copy(alpha = 0.7f), RoundedCornerShape(20.dp))
            .padding(16.dp),
    ) {
        // Header
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "Don't Care AI · Models & Router",
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = fg,
                )
                Text(
                    text = "Only added API models appear in your 5 agents",
                    fontSize = 11.5.sp,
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
                    Icon(Icons.Outlined.Key, null, tint = Color.White, modifier = Modifier.size(13.dp))
                    Spacer(Modifier.width(4.dp))
                    Text("Providers", color = Color.White, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }

        Spacer(Modifier.height(10.dp))

        // Quick action row: Add Model ID+Key, Terminal, Schedule Task
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(12.dp))
                    .background(ElectricCobalt)
                    .clickable { showAddModelDialog = true }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Outlined.Add, null, tint = Color.White, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(3.dp))
                    Text("Add Model", color = Color.White, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                }
            }
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(12.dp))
                    .background(CobaltSoft)
                    .border(1.dp, ElectricCobalt.copy(alpha = 0.35f), RoundedCornerShape(12.dp))
                    .clickable { showTerminalDialog = true }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Outlined.Terminal, null, tint = ElectricCobaltBright, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(3.dp))
                    Text("Terminal", color = ElectricCobaltBright, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                }
            }
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(12.dp))
                    .background(CobaltSoft)
                    .border(1.dp, ElectricCobalt.copy(alpha = 0.35f), RoundedCornerShape(12.dp))
                    .clickable { showScheduleDialog = true }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Outlined.Schedule, null, tint = ElectricCobaltBright, modifier = Modifier.size(15.dp))
                    Spacer(Modifier.width(3.dp))
                    Text(
                        text = if (scheduledTasks.isNotEmpty()) "Auto (${scheduledTasks.size})" else "Schedule",
                        color = ElectricCobaltBright,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.SemiBold,
                    )
                }
            }
        }

        // Strict API-key-gated models list (only added models shown, each deletable)
        if (configuredModels.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text("Unlocked API Models (tap trash to delete)", fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = muted)
            Spacer(Modifier.height(4.dp))
            configuredModels.forEach { m ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 2.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(CobaltSoft)
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(m.modelId, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = fg)
                        Text("${m.provider} · ${maskKey(m.apiKey)}", fontSize = 10.5.sp, color = muted)
                    }
                    IconButton(
                        onClick = { removeModel(m) },
                        modifier = Modifier.size(28.dp),
                    ) {
                        Icon(
                            Icons.Outlined.DeleteOutline,
                            contentDescription = "Delete ${m.modelId}",
                            tint = DangerRed,
                            modifier = Modifier.size(17.dp),
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(10.dp))

        // 5-Slot Workflow Roles assigned strictly to API MODELS (NOT consumer login apps)
        Text("5 Agent Roles · Auto-Routed to Assigned Models", fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = muted)
        Spacer(Modifier.height(4.dp))

        FIVE_WORKFLOW_ROLES.forEach { role ->
            val currentModelId = remember(roleVersion, configuredModels) { assignedModelFor(role.id) }
            val shortLabel = when {
                currentModelId.isNotEmpty() -> currentModelId.substringAfterLast('/').take(18)
                configuredModels.isEmpty() -> "Add Model"
                else -> "Assign ↻"
            }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 3.5.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(MaterialTheme.colorScheme.surfaceContainerHigh.copy(alpha = 0.65f))
                    .clickable {
                        if (role.id == "computer_use") onHandsClick() else onModelsClick()
                    }
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .size(32.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(CobaltSoft),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(role.icon, contentDescription = role.title, tint = ElectricCobaltBright, modifier = Modifier.size(17.dp))
                }
                Spacer(Modifier.width(10.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(role.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = fg)
                    Text(role.subtitle, fontSize = 11.sp, color = muted)
                }
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(if (currentModelId.isNotEmpty()) CobaltSoft else MaterialTheme.colorScheme.surfaceContainer)
                        .border(
                            1.dp,
                            if (currentModelId.isNotEmpty()) ConnectedGreen.copy(alpha = 0.65f)
                            else ElectricCobalt.copy(alpha = 0.35f),
                            RoundedCornerShape(999.dp),
                        )
                        .clickable {
                            if (configuredModels.isEmpty()) {
                                showAddModelDialog = true
                            } else {
                                val idx = configuredModels.indexOfFirst { it.modelId == currentModelId }
                                val next = configuredModels[(idx + 1) % configuredModels.size]
                                modelPrefs.edit().putString("role_model_${role.id}", next.modelId).apply()
                                roleVersion += 1
                                Toast.makeText(context, "${role.title} → ${next.modelId}", Toast.LENGTH_SHORT).show()
                            }
                        }
                        .padding(horizontal = 9.dp, vertical = 4.dp),
                ) {
                    Text(
                        text = shortLabel,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (currentModelId.isNotEmpty()) ConnectedGreen else ElectricCobaltBright,
                    )
                }
            }
        }

        Spacer(Modifier.height(10.dp))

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
            Icon(Icons.Outlined.Cloud, contentDescription = "Google Drive", tint = ElectricCobaltBright, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text("Google Drive Cloud Storage", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = fg)
                Text(
                    text = if (driveConnected) "Connected · DontCareAI_Cloud_Storage/Models/" else "Tap to connect OAuth 2.0",
                    fontSize = 11.sp,
                    color = muted,
                )
            }
            Text(
                text = if (driveConnected) "ON" else "Setup",
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                color = if (driveConnected) ConnectedGreen else ElectricCobaltBright,
            )
        }

        Spacer(Modifier.height(10.dp))

        // Separate quick-login buttons for consumer AI apps (NOT assigned to workflow roles)
        Text("Standalone App Web Logins (not used for routing)", fontSize = 10.5.sp, color = muted)
        Spacer(Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            CONSUMER_AI_APPS.forEach { app ->
                val linked = remember(linkedVersion) { appPrefs.getBoolean("linked_${app.id}", false) }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(CobaltSoft)
                        .border(
                            1.dp,
                            if (linked) ConnectedGreen.copy(alpha = 0.55f) else ElectricCobalt.copy(alpha = 0.2f),
                            RoundedCornerShape(10.dp),
                        )
                        .clickable { activeWebApp = app }
                        .padding(vertical = 7.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = app.label,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = if (linked) ConnectedGreen else ElectricCobaltBright,
                    )
                }
            }
        }
    }

    // Add Custom Model ID + API Key (Auto-Auth) dialog
    if (showAddModelDialog) {
        AlertDialog(
            onDismissRequest = { showAddModelDialog = false },
            title = { Text("Add Model ID & API Key") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "Paste your Model ID and API key. Provider endpoint is auto-detected from the key prefix (nvapi-, sk-or-, gsk_, AIza, sk-ant-, sk-).",
                        fontSize = 11.5.sp,
                        color = muted,
                    )
                    OutlinedTextField(
                        value = newModelId,
                        onValueChange = { newModelId = it },
                        label = { Text("Model ID") },
                        placeholder = { Text("e.g. meta/llama-3.1-8b-instruct") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = newModelApiKey,
                        onValueChange = { newModelApiKey = it },
                        label = { Text("API Key") },
                        placeholder = { Text("nvapi-... / sk-or-... / gsk_...") },
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    OutlinedTextField(
                        value = newModelBaseUrl,
                        onValueChange = { newModelBaseUrl = it },
                        label = { Text("Custom Base URL (Optional)") },
                        placeholder = { Text("Leave blank to auto-detect") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        val id = newModelId.trim()
                        val key = newModelApiKey.trim()
                        if (id.isNotEmpty() && key.length >= 6) {
                            val (provider, baseUrl) = autoDetectProvider(key, newModelBaseUrl)
                            val updated = configuredModels.filterNot { it.modelId == id } +
                                ConfiguredApiModel(id, provider, baseUrl, key)
                            configuredModels = updated
                            saveModels(modelPrefs, updated)
                            newModelId = ""
                            newModelApiKey = ""
                            newModelBaseUrl = ""
                            showAddModelDialog = false
                            Toast.makeText(context, "Authorized $id ($provider)", Toast.LENGTH_SHORT).show()
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ElectricCobalt),
                ) {
                    Text("Authorize & Save")
                }
            },
            dismissButton = {
                TextButton(onClick = { showAddModelDialog = false }) { Text("Cancel") }
            },
        )
    }

    // Built-in Paste & Run Terminal dialog
    if (showTerminalDialog) {
        AlertDialog(
            onDismissRequest = { showTerminalDialog = false },
            title = { Text("Paste & Run Terminal") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("pwd", "ls -la", "df -h", "id").forEach { q ->
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(8.dp))
                                    .background(CobaltSoft)
                                    .clickable {
                                        termCommand = q
                                        runTermCommand(q)
                                    }
                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                            ) {
                                Text(q, fontSize = 10.5.sp, fontFamily = FontFamily.Monospace, color = ElectricCobaltBright)
                            }
                        }
                    }
                    OutlinedTextField(
                        value = termCommand,
                        onValueChange = { termCommand = it },
                        label = { Text("Command") },
                        placeholder = { Text("Paste command to run…") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 120.dp, max = 220.dp)
                            .clip(RoundedCornerShape(10.dp))
                            .background(Color(0xFF0B1120))
                            .padding(10.dp)
                            .verticalScroll(rememberScrollState()),
                    ) {
                        Text(
                            text = if (termRunning) "Running…" else termOutput,
                            fontSize = 11.sp,
                            fontFamily = FontFamily.Monospace,
                            color = Color(0xFFE2E8F0),
                        )
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = { runTermCommand(termCommand) },
                    enabled = !termRunning,
                    colors = ButtonDefaults.buttonColors(containerColor = ElectricCobalt),
                ) {
                    Text("Run")
                }
            },
            dismissButton = {
                Row {
                    TextButton(onClick = {
                        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        val pasted = cm.primaryClip?.getItemAt(0)?.text?.toString().orEmpty()
                        if (pasted.isNotBlank()) termCommand = pasted
                    }) { Text("Paste") }
                    TextButton(onClick = { showTerminalDialog = false }) { Text("Close") }
                }
            },
        )
    }

    // Random-Time / Scheduled Autonomous Task dialog
    if (showScheduleDialog) {
        val fmt = remember { SimpleDateFormat("MMM d, HH:mm", Locale.getDefault()) }
        AlertDialog(
            onDismissRequest = { showScheduleDialog = false },
            title = { Text("Auto-Wake Task Scheduler") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "Assign a task to run automatically at a chosen or random time using your assigned agent models.",
                        fontSize = 11.5.sp,
                        color = muted,
                    )
                    OutlinedTextField(
                        value = schedTaskText,
                        onValueChange = { schedTaskText = it },
                        label = { Text("Task description") },
                        placeholder = { Text("e.g. Check updates & summarize status") },
                        minLines = 2,
                        maxLines = 3,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Delay: ~$schedDelayMinutes min from now", fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
                        TextButton(onClick = { schedDelayMinutes = Random.nextInt(5, 360) }) {
                            Text("Random Time", color = ElectricCobaltBright)
                        }
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = schedAutoRun, onCheckedChange = { schedAutoRun = it })
                        Text("Run without asking confirmation", fontSize = 12.sp)
                    }
                    if (scheduledTasks.isNotEmpty()) {
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            scheduledTasks.forEach { st ->
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clip(RoundedCornerShape(8.dp))
                                        .background(CobaltSoft)
                                        .padding(horizontal = 8.dp, vertical = 5.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Column(modifier = Modifier.weight(1f)) {
                                        Text(st.task, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
                                        Text(
                                            "${fmt.format(Date(st.triggerAtMillis))} · ${if (st.autoRun) "Auto" else "Ask"}",
                                            fontSize = 10.sp,
                                            color = muted,
                                        )
                                    }
                                    IconButton(
                                        onClick = {
                                            val updated = scheduledTasks.filterNot { it.id == st.id }
                                            scheduledTasks = updated
                                            saveScheduledTasks(schedPrefs, updated)
                                        },
                                        modifier = Modifier.size(26.dp),
                                    ) {
                                        Icon(Icons.Outlined.DeleteOutline, null, tint = DangerRed, modifier = Modifier.size(16.dp))
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (schedTaskText.isNotBlank()) {
                            val triggerAt = System.currentTimeMillis() + schedDelayMinutes * 60_000L
                            val entry = ScheduledAgentTask(
                                id = System.currentTimeMillis().toString(),
                                roleId = "automation",
                                task = schedTaskText.trim(),
                                triggerAtMillis = triggerAt,
                                autoRun = schedAutoRun,
                            )
                            val updated = scheduledTasks + entry
                            scheduledTasks = updated
                            saveScheduledTasks(schedPrefs, updated)
                            schedTaskText = ""
                            Toast.makeText(context, "Scheduled for ${fmt.format(Date(triggerAt))}", Toast.LENGTH_SHORT).show()
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ElectricCobalt),
                ) {
                    Text("Save Task")
                }
            },
            dismissButton = {
                TextButton(onClick = { showScheduleDialog = false }) { Text("Close") }
            },
        )
    }

    // Standalone consumer app WebView dialog
    activeWebApp?.let { app ->
        Dialog(
            onDismissRequest = { activeWebApp = null },
            properties = DialogProperties(usePlatformDefaultWidth = false),
        ) {
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(modifier = Modifier.fillMaxSize()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(MaterialTheme.colorScheme.surfaceContainer)
                            .padding(horizontal = 8.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconButton(onClick = { activeWebApp = null }) {
                            Icon(Icons.Outlined.Close, contentDescription = "Close")
                        }
                        Column(modifier = Modifier.weight(1f)) {
                            Text("${app.label} Account", fontSize = 15.sp, fontWeight = FontWeight.Bold)
                            Text(app.webUrl, fontSize = 11.sp, color = muted)
                        }
                        IconButton(
                            onClick = {
                                val launch = context.packageManager.getLaunchIntentForPackage(app.packageName)
                                    ?: Intent(Intent.ACTION_VIEW, Uri.parse(app.webUrl))
                                context.startActivity(launch)
                            },
                        ) {
                            Icon(Icons.Outlined.OpenInBrowser, null, tint = ElectricCobaltBright)
                        }
                        TextButton(
                            onClick = {
                                appPrefs.edit().putBoolean("linked_${app.id}", true).apply()
                                linkedVersion += 1
                                activeWebApp = null
                            },
                        ) {
                            Text("Done", color = ElectricCobaltBright, fontWeight = FontWeight.Bold)
                        }
                    }
                    AndroidView(
                        modifier = Modifier.weight(1f).fillMaxWidth(),
                        factory = { ctx ->
                            WebView(ctx).apply {
                                val cm = CookieManager.getInstance()
                                cm.setAcceptCookie(true)
                                cm.setAcceptThirdPartyCookies(this, true)
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                webViewClient = object : WebViewClient() {
                                    override fun onPageFinished(view: WebView?, url: String?) {
                                        cm.flush()
                                    }
                                }
                                loadUrl(app.webUrl)
                            }
                        },
                    )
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
                                drivePrefs.edit()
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
                                drivePrefs.edit().putBoolean("auto_clean_local", it).apply()
                            },
                        )
                        Text("Auto-Clean local files >24h after upload", fontSize = 12.sp)
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        drivePrefs.edit()
                            .putString("client_id", driveClientId.trim())
                            .putString("client_secret", driveClientSecret.trim())
                            .apply()
                        if (driveAuthCode.isNotBlank()) {
                            drivePrefs.edit().putString("auth_code", driveAuthCode.trim()).apply()
                            driveConnected = true
                        }
                        showDriveDialog = false
                    },
                ) { Text("Save") }
            },
            dismissButton = {
                TextButton(onClick = { showDriveDialog = false }) { Text("Close") }
            },
        )
    }
}
