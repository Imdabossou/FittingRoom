package uk.jimtec.fittingroom.ui

import android.os.Build
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext

/** Android 10 and 11 have no dynamic colour, so they get plain monochrome. */
private val FallbackLight = lightColorScheme(
    primary = Color(0xFF1F1F1F), onPrimary = Color.White,
    primaryContainer = Color(0xFFE3E3E3), onPrimaryContainer = Color(0xFF1F1F1F),
    secondary = Color(0xFF474747), onSecondary = Color.White,
    secondaryContainer = Color(0xFFE3E3E3), onSecondaryContainer = Color(0xFF1F1F1F),
    tertiary = Color(0xFF474747), onTertiary = Color.White,
    background = Color(0xFFF9F9F9), onBackground = Color(0xFF1B1B1B),
    surface = Color(0xFFF9F9F9), onSurface = Color(0xFF1B1B1B),
    surfaceVariant = Color(0xFFE2E2E2), onSurfaceVariant = Color(0xFF474747),
    surfaceContainer = Color(0xFFEEEEEE), surfaceContainerHigh = Color(0xFFE8E8E8),
    outline = Color(0xFF777777), outlineVariant = Color(0xFFC6C6C6),
)
private val FallbackDark = darkColorScheme(
    primary = Color(0xFFF2F2F2), onPrimary = Color(0xFF1B1B1B),
    primaryContainer = Color(0xFF474747), onPrimaryContainer = Color(0xFFF2F2F2),
    secondary = Color(0xFFC6C6C6), onSecondary = Color(0xFF1B1B1B),
    secondaryContainer = Color(0xFF474747), onSecondaryContainer = Color(0xFFF2F2F2),
    tertiary = Color(0xFFC6C6C6), onTertiary = Color(0xFF1B1B1B),
    background = Color(0xFF131313), onBackground = Color(0xFFE5E5E5),
    surface = Color(0xFF131313), onSurface = Color(0xFFE5E5E5),
    surfaceVariant = Color(0xFF474747), onSurfaceVariant = Color(0xFFC6C6C6),
    surfaceContainer = Color(0xFF1F1F1F), surfaceContainerHigh = Color(0xFF2A2A2A),
    outline = Color(0xFF919191), outlineVariant = Color(0xFF474747),
)

/** Follows the phone's wallpaper colours and system font, so the app matches everything around it. */
@Composable
fun FittingRoomTheme(dark: Boolean, content: @Composable () -> Unit) {
    val context = LocalContext.current
    val colors = when {
        Build.VERSION.SDK_INT >= 31 -> if (dark) dynamicDarkColorScheme(context) else dynamicLightColorScheme(context)
        dark -> FallbackDark
        else -> FallbackLight
    }
    MaterialTheme(colorScheme = colors, content = content)
}
