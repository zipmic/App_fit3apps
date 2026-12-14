package dev.fit3.toolkit

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * The colours come from the banner in the README, which follows the watch's own look: a deep indigo background (#0C0A20), indigo cards (#261E54), mint for the accent (#80D3B2) and a pale lavender white
 * for text. The light scheme is the same family on a lavender white, with the mint darkened until text on it is readable. Every text pair has a contrast of at least 4.5:1 (WCAG AA) and
 * outlines at least 3:1; checked with a script. Light or dark follows the system.
 */
private val light = lightColorScheme(
    primary = Color(0xFF0B6B52), onPrimary = Color(0xFFFFFFFF), primaryContainer = Color(0xFFC4F1DE), onPrimaryContainer = Color(0xFF00251A),
    secondary = Color(0xFF4B4684), onSecondary = Color(0xFFFFFFFF), secondaryContainer = Color(0xFFE3DFF7), onSecondaryContainer = Color(0xFF1C1840),
    background = Color(0xFFF8F6FF), onBackground = Color(0xFF1A1830), surface = Color(0xFFF8F6FF), onSurface = Color(0xFF1A1830),
    surfaceVariant = Color(0xFFE6E2F4), onSurfaceVariant = Color(0xFF45415E), outline = Color(0xFF7A7692), outlineVariant = Color(0xFFCBC7E0),
    surfaceContainerLow = Color(0xFFF2EFFC), surfaceContainer = Color(0xFFEDEAF8), surfaceContainerHigh = Color(0xFFE9E5F6), surfaceContainerHighest = Color(0xFFE3DFF2),
    error = Color(0xFFBA1A1A), onError = Color(0xFFFFFFFF), errorContainer = Color(0xFFFFDAD6), onErrorContainer = Color(0xFF410002))
private val dark = darkColorScheme(
    primary = Color(0xFF80D3B2), onPrimary = Color(0xFF00382A), primaryContainer = Color(0xFF0F513E), onPrimaryContainer = Color(0xFFA6F2D2),
    secondary = Color(0xFFB8B2E6), onSecondary = Color(0xFF2B2459), secondaryContainer = Color(0xFF261E54), onSecondaryContainer = Color(0xFFE0DCF0),
    background = Color(0xFF0C0A20), onBackground = Color(0xFFF6F4FF), surface = Color(0xFF0C0A20), onSurface = Color(0xFFF6F4FF),
    surfaceVariant = Color(0xFF261E54), onSurfaceVariant = Color(0xFFD2CDEE), outline = Color(0xFF8E87BA), outlineVariant = Color(0xFF3A3170),
    surfaceContainerLow = Color(0xFF110F29), surfaceContainer = Color(0xFF16133A), surfaceContainerHigh = Color(0xFF1C1844), surfaceContainerHighest = Color(0xFF241F52),
    error = Color(0xFFFFB4AB), onError = Color(0xFF690005), errorContainer = Color(0xFF93000A), onErrorContainer = Color(0xFFFFDAD6))

// the Material 3 scale, with a little more air in the body text; sizes are in sp, so they follow the system's font size
private val type = Typography(
    headlineSmall = TextStyle(fontSize = 24.sp, lineHeight = 32.sp, fontWeight = FontWeight.SemiBold),
    titleMedium = TextStyle(fontSize = 18.sp, lineHeight = 24.sp, fontWeight = FontWeight.SemiBold),
    titleSmall = TextStyle(fontSize = 15.sp, lineHeight = 22.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 24.sp), bodyMedium = TextStyle(fontSize = 15.sp, lineHeight = 22.sp), bodySmall = TextStyle(fontSize = 13.sp, lineHeight = 19.sp),
    labelLarge = TextStyle(fontSize = 15.sp, lineHeight = 20.sp, fontWeight = FontWeight.Medium), labelSmall = TextStyle(fontSize = 12.sp, lineHeight = 16.sp))

@Composable
fun Fit3Theme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) dark else light, typography = type,
        shapes = Shapes(small = RoundedCornerShape(8.dp), medium = RoundedCornerShape(16.dp), large = RoundedCornerShape(24.dp)), content = content)
}
