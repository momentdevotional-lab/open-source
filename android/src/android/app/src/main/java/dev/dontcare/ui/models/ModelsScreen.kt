package dev.dontcare.ui.models

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.CloudQueue
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Movie
import androidx.compose.material.icons.outlined.TouchApp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.openminis.app.MinisApp
import com.openminis.app.R
import com.openminis.app.ui.settings.SettingsRow
import com.openminis.app.ui.settings.SettingsScaffold
import com.openminis.app.ui.settings.SettingsSection
import com.openminis.app.ui.settings.SettingsSwitchRow
import dev.dontcare.cloud.Capabilities
import dev.dontcare.cloud.NanoMuseCloud
import dev.dontcare.models.ModelSlots
import dev.dontcare.models.ModelSlots.Slot
import dev.dontcare.ui.home.MuseTones
import io.github.nanomuse.fire.FireWakeScheduler

const val ROUTE_MODELS = "dontcare/models"
const val ROUTE_MODEL_PICK = "dontcare/models/pick/{slot}"
fun modelPickRoute(slot: Slot): String = "dontcare/models/pick/${slot.defaultsKey}"

/** The slot's title (`Chat`, `Operating the screen`, `Making pictures`, `Making clips`). */
fun slotTitle(slot: Slot): Int = when (slot) {
    Slot.CHAT -> R.string.nm_models_chat_title
    Slot.HANDS -> R.string.nm_models_hands_title
    Slot.IMAGE -> R.string.nm_models_image_title
    Slot.VIDEO -> R.string.nm_models_video_title
}

/** The slot's one-line subtitle, what the feature does. */
fun slotSubtitle(slot: Slot): Int = when (slot) {
    Slot.CHAT -> R.string.nm_models_chat_sub
    Slot.HANDS -> R.string.nm_models_hands_sub
    Slot.IMAGE -> R.string.nm_models_image_sub
    Slot.VIDEO -> R.string.nm_models_video_sub
}

private fun slotBadge(slot: Slot): String = when (slot) {
    Slot.CHAT -> "Speed"
    Slot.HANDS -> "Vision"
    Slot.IMAGE -> "Image"
    Slot.VIDEO -> "Video"
}

private fun slotIcon(slot: Slot): ImageVector = when (slot) {
    Slot.CHAT -> Icons.Outlined.ChatBubbleOutline
    Slot.HANDS -> Icons.Outlined.TouchApp
    Slot.IMAGE -> Icons.Outlined.Image
    Slot.VIDEO -> Icons.Outlined.Movie
}

/**
 * Redesigned Settings → Models & Fire (DON'T CARE light blue theme).
 * Uses `dev.dontcare.*` package imports to match this repository.
 */
@Composable
fun ModelsScreen(
    onBack: () -> Unit,
    onPick: (Slot) -> Unit,
    onAddProvider: () -> Unit,
    onOpenMedia: () -> Unit,
) {
    val context = LocalContext.current
    val repo = (context.applicationContext as? MinisApp)?.providerRepositoryOrNull
    val config = repo?.config?.collectAsState()?.value
    val changed by ModelSlots.lastChanged.collectAsState()
    var tick by remember { mutableIntStateOf(0) }
    var fireEnabled by remember { mutableStateOf(FireWakeScheduler.isEnabled(context)) }
    var localModelsEnabled by remember { mutableStateOf(FireWakeScheduler.isLocalModelsEnabled(context)) }

    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val obs = LifecycleEventObserver { _, e -> if (e == Lifecycle.Event.ON_RESUME) tick++ }
        owner.lifecycle.addObserver(obs)
        onDispose { owner.lifecycle.removeObserver(obs) }
    }

    val skyPrimary = Color(0xFF0EA5E9)
    val iceTint = Color(0xFFE0F2FE)
    val paleCard = Color(0xFFEAF4FF)
    val deepSky = Color(0xFF0C4A6E)

    SettingsScaffold(title = "Models & Fire", onBack = onBack) {
        Text(
            text = "MODEL CONFIGURATION",
            fontSize = 11.sp,
            fontWeight = FontWeight.SemiBold,
            letterSpacing = 0.8.sp,
            color = skyPrimary,
            modifier = Modifier.padding(horizontal = 20.dp).padding(top = 14.dp, bottom = 4.dp),
        )
        Text(
            text = stringResource(R.string.nm_models_intro),
            fontSize = 13.sp,
            lineHeight = 19.sp,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.padding(horizontal = 20.dp).padding(bottom = 8.dp),
        )

        val cloudId = remember(config) { NanoMuseCloud.instance(context)?.id }
        val cloudInstance = config?.instances?.firstOrNull { it.id == cloudId }
        if (cloudInstance != null && remember(config) { NanoMuseCloud.isSignedIn(context) }) {
            val cloudOn = cloudInstance.isEnabled
            var refused by remember { mutableStateOf(false) }
            SettingsSection(footer = stringResource(if (cloudOn) R.string.nm_models_cloud_on_sub else R.string.nm_models_cloud_off_sub)) {
                SettingsSwitchRow(
                    title = stringResource(R.string.nm_models_cloud_switch),
                    checked = cloudOn,
                    onCheckedChange = { refused = !NanoMuseCloud.setModelsOn(context, it) },
                    icon = Icons.Outlined.CloudQueue,
                    iconColor = if (cloudOn) skyPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                    showDivider = false,
                )
                if (refused) {
                    Text(
                        text = stringResource(R.string.nm_models_cloud_off_refused),
                        fontSize = 13.sp,
                        lineHeight = 18.sp,
                        color = MaterialTheme.colorScheme.error,
                        modifier = Modifier.padding(horizontal = 16.dp).padding(bottom = 12.dp),
                    )
                }
            }
        }

        Slot.values().forEach { slot ->
            val value = remember(config, tick, changed) { ModelSlots.current(context, slot) }
            val hasOptions = remember(config, tick) { ModelSlots.groups(context, slot).isNotEmpty() }
            val videoOff = remember(tick, changed) { slot == Slot.VIDEO && ModelSlots.videoOff(context) }
            val footer = buildString {
                append(stringResource(slotSubtitle(slot)))
                if (slot == Slot.CHAT && changed == Slot.CHAT) append(" ").append(stringResource(R.string.nm_models_chat_applies))
            }
            SettingsSection(footer = footer) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 16.dp, end = 16.dp, top = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text(
                        text = stringResource(slotTitle(slot)),
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = deepSky,
                    )
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(iceTint)
                            .padding(horizontal = 8.dp, vertical = 2.dp),
                    ) {
                        Text(
                            text = slotBadge(slot),
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Medium,
                            color = skyPrimary,
                        )
                    }
                }
                SettingsRow(
                    title = when {
                        value != null -> value.label(context)
                        videoOff -> stringResource(R.string.nm_media_video_off_option)
                        hasOptions -> stringResource(R.string.nm_media_not_set)
                        else -> Capabilities.unavailableLine(context, slot.capability)
                    },
                    subtitle = if (value != null) "Tap to change model for this task" else null,
                    icon = slotIcon(slot),
                    iconColor = if (value != null) skyPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                    onClick = if (hasOptions || videoOff) ({ onPick(slot) }) else null,
                    showDivider = !hasOptions,
                    minHeight = 64.dp,
                )
                if (!hasOptions) {
                    SettingsRow(
                        title = stringResource(R.string.nm_media_add_provider),
                        titleColor = skyPrimary,
                        onClick = onAddProvider,
                        showChevron = false,
                        showDivider = false,
                    )
                }
            }
        }

        SettingsSection(footer = "Keep Qwen & DeepSeek local/offline endpoints visible in task pickers.") {
            SettingsSwitchRow(
                title = "Local Models (Qwen & DeepSeek)",
                checked = localModelsEnabled,
                onCheckedChange = {
                    localModelsEnabled = it
                    FireWakeScheduler.setLocalModelsEnabled(context, it)
                },
                icon = Icons.Outlined.Memory,
                iconColor = if (localModelsEnabled) skyPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                showDivider = false,
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 8.dp)
                .clip(RoundedCornerShape(20.dp))
                .background(paleCard)
                .border(1.dp, Color(0xFFBAE6FD), RoundedCornerShape(20.dp))
                .padding(16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Outlined.Bolt,
                        contentDescription = null,
                        tint = skyPrimary,
                    )
                    Spacer(Modifier.width(8.dp))
                    Text(
                        text = "Fire — Auto-Wake Tasks",
                        fontSize = 16.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = deepSky,
                    )
                }
                Switch(
                    checked = fireEnabled,
                    onCheckedChange = {
                        fireEnabled = it
                        FireWakeScheduler.setEnabled(context, it)
                    },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = Color.White,
                        checkedTrackColor = skyPrimary,
                    ),
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = if (fireEnabled) FireWakeScheduler.nextLabel(context)
                else "Schedule a task so your agent wakes up automatically using AlarmManager (even when the app is suspended).",
                fontSize = 13.sp,
                lineHeight = 18.sp,
                color = if (fireEnabled) deepSky else MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }

        SettingsSection(footer = stringResource(R.string.nm_models_media_more_sub)) {
            SettingsRow(
                title = stringResource(R.string.nm_media_add_provider),
                onClick = onAddProvider,
                showChevron = true,
            )
            SettingsRow(
                title = stringResource(R.string.nm_models_media_more),
                onClick = onOpenMedia,
                showDivider = false,
            )
        }
        Spacer(Modifier.height(32.dp))
    }
}

/** The small `Recommended` mark before a picker row. */
@Composable
fun RecommendedMark() {
    Text(
        text = stringResource(R.string.nm_media_recommended),
        fontSize = 11.sp,
        fontWeight = FontWeight.Medium,
        color = MuseTones.action,
        modifier = Modifier.padding(end = 8.dp),
    )
}
