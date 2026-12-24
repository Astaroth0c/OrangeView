package com.orangeview.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val Orange = Color(0xFFFF7A1A)
val OrangeSoft = Color(0xFFFF9D4D)
val Bg = Color(0xFF0B0D12)
val Surface1 = Color(0xFF161A23)
val Surface2 = Color(0xFF1D2230)
val OkGreen = Color(0xFF34D17B)
val ErrRed = Color(0xFFFF5F56)
val Muted = Color(0xFF8B93A7)

private val DarkColors = darkColorScheme(
    primary = Orange,
    onPrimary = Color.White,
    secondary = OrangeSoft,
    onSecondary = Color.Black,
    background = Bg,
    onBackground = Color(0xFFE9ECF3),
    surface = Surface1,
    onSurface = Color(0xFFE9ECF3),
    surfaceVariant = Surface2,
    onSurfaceVariant = Muted,
    outline = Color(0xFF262D3D),
)

@Composable
fun OrangeViewTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DarkColors, content = content)
}

/** Cor do chip de status da câmera. */
fun statusColor(status: String?): Color = when (status) {
    "online" -> OkGreen
    "starting" -> OrangeSoft
    else -> ErrRed
}

fun statusLabel(status: String?): String = when (status) {
    "online" -> "ONLINE"
    "starting" -> "INICIANDO"
    "error" -> "SEM SINAL"
    else -> "OFFLINE"
}
