package com.orangeview.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.MediaItem
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import com.orangeview.app.Api
import com.orangeview.app.Camera
import com.orangeview.app.PtzRequest
import kotlinx.coroutines.launch

/**
 * Player em tela cheia com PTZ (quando a câmera suporta).
 * Também usado para reproduzir gravações MP4 (com controles).
 */
@Composable
fun PlayerOverlay(cam: Camera, onClose: () -> Unit) {
    val ctx = LocalContext.current
    val player = remember(cam.id) {
        ExoPlayer.Builder(ctx).build().apply {
            setMediaItem(
                MediaItem.fromUri(
                    Api.mediaUrl(ctx, cam.hls_url) ?: "http://invalido/live.m3u8"
                )
            )
            volume = 0f
            playWhenReady = true
            prepare()
        }
    }
    DisposableEffect(cam.id) { onDispose { player.release() } }

    var audioOn by remember { mutableStateOf(false) }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(
            factory = { c ->
                PlayerView(c).apply {
                    this.player = player
                    useController = false
                    resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                }
            },
            modifier = Modifier.fillMaxSize(),
        )

        // barra superior
        Row(
            Modifier
                .fillMaxWidth()
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(
                onClick = onClose,
                colors = IconButtonDefaults.iconButtonColors(
                    containerColor = Color(0x66000000), contentColor = Color.White,
                ),
            ) {
                Text("✕", fontSize = 15.sp)
            }
            Text(
                cam.name,
                color = Color.White,
                fontWeight = FontWeight.Bold,
                fontSize = 17.sp,
                modifier = Modifier.padding(start = 10.dp),
            )
        }

        // controles inferiores
        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .padding(bottom = 16.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            if (cam.audio) {
                Button(
                    onClick = {
                        audioOn = !audioOn
                        player.volume = if (audioOn) 1f else 0f
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Surface2, contentColor = Color.White,
                    ),
                ) {
                    Text(if (audioOn) "Silenciar áudio" else "Ativar áudio")
                }
                Text(
                    " ", fontSize = 6.sp,
                    modifier = Modifier.padding(2.dp),
                )
            }
            if (cam.ptz) {
                PtzPad(cam.id)
            }
        }
    }
}

/** Player simples para gravações MP4 com controles nativos. */
@Composable
fun VideoOverlay(url: String, title: String, onClose: () -> Unit) {
    val ctx = LocalContext.current
    val player = remember(url) {
        ExoPlayer.Builder(ctx).build().apply {
            setMediaItem(MediaItem.fromUri(url))
            playWhenReady = true
            prepare()
        }
    }
    DisposableEffect(url) { onDispose { player.release() } }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(
            factory = { c ->
                PlayerView(c).apply {
                    this.player = player
                    useController = true
                    resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
        Row(
            Modifier
                .fillMaxWidth()
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(
                onClick = onClose,
                colors = IconButtonDefaults.iconButtonColors(
                    containerColor = Color(0x66000000), contentColor = Color.White,
                ),
            ) {
                Text("✕", fontSize = 15.sp)
            }
            Text(
                title,
                color = Color.White,
                fontWeight = FontWeight.Bold,
                fontSize = 15.sp,
                modifier = Modifier.padding(start = 10.dp),
            )
        }
    }
}

/** Teclado direcional PTZ (ONVIF) enviado ao servidor. */
@Composable
fun PtzPad(camId: Int) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val send: (String) -> Unit = { action ->
        scope.launch {
            try { Api.get(ctx).ptz(camId, PtzRequest(action)) } catch (e: Exception) { /* ignora */ }
        }
    }

    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PadButton("−", Modifier.size(52.dp)) { send("zoom_out") }
            PadButton("▲", Modifier.size(52.dp)) { send("up") }
            PadButton("+", Modifier.size(52.dp)) { send("zoom_in") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PadButton("◀", Modifier.size(52.dp)) { send("left") }
            PadButton("◉", Modifier.size(52.dp), accent = true) { send("home") }
            PadButton("▶", Modifier.size(52.dp)) { send("right") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PadButton("▼", Modifier.size(52.dp)) { send("down") }
            PadButton("", Modifier.size(52.dp)) { }
            PadButton("■", Modifier.size(52.dp)) { send("stop") }
        }
        Text(
            "Toque para mover a câmera",
            color = Muted, fontSize = 11.sp,
            modifier = Modifier.padding(top = 8.dp),
        )
    }
}

@Composable
private fun PadButton(label: String, modifier: Modifier = Modifier,
                      accent: Boolean = false, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        shape = CircleShape,
        colors = ButtonDefaults.buttonColors(
            containerColor = if (accent) Orange else Surface2,
            contentColor = Color.White,
        ),
        modifier = modifier,
        enabled = label.isNotEmpty(),
    ) {
        Text(label, fontSize = 16.sp, fontWeight = FontWeight.Bold)
    }
}
