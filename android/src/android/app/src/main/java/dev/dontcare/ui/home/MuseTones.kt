package dev.dontcare.ui.home

import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.ui.graphics.Color
import com.openminis.app.ui.theme.ChatColors

/**
 * DON'T CARE smooth modern light blue surface and accent tokens.
 */
object MuseTones {
    private val dark: Boolean
        @Composable @ReadOnlyComposable get() = ChatColors.background.luminance() < 0.5f

    /** True in the dark theme (follows the in-app override). */
    val isDark: Boolean
        @Composable @ReadOnlyComposable get() = dark

    /** Cards, pills, round buttons, sheets, the drawer. */
    val surface: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF0F1E33) else Color.White

    /** Soft ice-blue highlight pill, selected row, active segment. */
    val fill: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF16324F) else Color(0xFFE0F2FE)

    /** Assistant bubble and composer surface. */
    val bubble: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF162A45) else Color(0xFFF0F9FF)

    /** Soft sky-blue backdrop disc behind the dragon mascot avatar. */
    val disc: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF16324F) else Color(0xFFE0F2FE)

    /** Crisp ice-blue hairlines and row separators. */
    val hairline: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF1E334D) else Color(0xFFDBEAFE)

    /** Airy white-blue canvas behind white cards. */
    val canvas: Color
        @Composable @ReadOnlyComposable get() = if (dark) Color(0xFF07111F) else Color(0xFFF8FBFF)

    /** DON'T CARE primary sky-blue action color. */
    val action: Color = Color(0xFF0284C7)

    private fun Color.luminance(): Float = 0.2126f * red + 0.7152f * green + 0.0722f * blue
}
