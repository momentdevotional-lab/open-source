package dev.dontcare.ui.home

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import dev.chrisbanes.haze.HazeState
import dev.chrisbanes.haze.HazeStyle
import dev.chrisbanes.haze.hazeEffect
import dev.dontcare.ui.chat.NM_CHAT_COMPOSER_BOTTOM_GAP

/**
 * DON'T CARE floating frosted-glass bottom bar with a smooth sky-blue active pill.
 */
@Composable
fun MuseBottomBar(
    selected: HomeTab,
    onSelect: (HomeTab) -> Unit,
    hazeState: HazeState,
    modifier: Modifier = Modifier,
) {
    val barBackground = MaterialTheme.colorScheme.surfaceContainer.copy(alpha = 0.78f)
    val nmDark = MaterialTheme.colorScheme.background.luminance() < 0.5f
    val chatBackground by dev.dontcare.ui.chat.rememberChatBackground()
    val chatCanvas = chatBackground.color(com.openminis.app.ui.theme.ChatColors)
    val nmSelectedBg = if (nmDark) Color(0xFF38BDF8) else Color(0xFF0284C7)
    val nmSelectedFg = if (nmDark) Color(0xFF062032) else Color.White
    val window = LocalConfiguration.current
    val surroundExtent = maxOf(window.screenWidthDp, window.screenHeightDp).dp
    Box(
        modifier = modifier
            .fillMaxWidth()
            .windowInsetsPadding(WindowInsets.navigationBars)
            .padding(bottom = 12.dp)
            .padding(horizontal = PILL_INSET),
        contentAlignment = Alignment.Center,
    ) {
        Row(
            modifier = Modifier
                .widthIn(max = PILL_MAX_WIDTH)
                .fillMaxWidth()
                .then(
                    if (selected == HomeTab.CHAT && (nmDark || chatBackground != dev.dontcare.ui.chat.ChatBackground.DEFAULT)) {
                        Modifier.chatNavPillSurround(
                            color = chatCanvas,
                            extent = surroundExtent,
                            topGap = NM_CHAT_COMPOSER_BOTTOM_GAP,
                        )
                    } else Modifier,
                )
                .clip(CircleShape)
                .hazeEffect(state = hazeState) {
                    style = HazeStyle(
                        backgroundColor = barBackground,
                        blurRadius = 28.dp,
                        noiseFactor = 0.05f,
                        tints = emptyList(),
                    )
                }
                .border(
                    width = 1.dp,
                    color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.9f),
                    shape = CircleShape,
                )
                .padding(horizontal = 14.dp, vertical = PILL_PADDING_V),
            horizontalArrangement = Arrangement.spacedBy(2.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            HomeTab.entries.forEach { tab ->
                val isSelected = tab == selected
                val indicator by animateColorAsState(
                    targetValue = if (isSelected) nmSelectedBg else Color.Transparent,
                    animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                    label = "nmTabIndicator",
                )
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(TAB_HEIGHT)
                        .semantics { role = Role.Tab; this.selected = isSelected }
                        .clickable(
                            interactionSource = remember { MutableInteractionSource() },
                            indication = null,
                            onClick = { onSelect(tab) },
                        ),
                    contentAlignment = Alignment.Center,
                ) {
                    Box(
                        modifier = Modifier
                            .widthIn(max = TAB_WIDTH)
                            .fillMaxWidth()
                            .height(TAB_HEIGHT)
                            .clip(CircleShape)
                            .background(indicator),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = if (isSelected) tab.selectedIcon else tab.icon,
                            contentDescription = stringResource(tab.label),
                            tint = if (isSelected) nmSelectedFg
                            else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(25.dp),
                        )
                    }
                }
            }
        }
    }
}

private val PILL_INSET = 16.dp
private val PILL_MAX_WIDTH = 420.dp
private val PILL_PADDING_V = 6.dp
private val TAB_WIDTH = 60.dp
private val TAB_HEIGHT = 46.dp
