package com.orangeview.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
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
import coil.compose.AsyncImage
import com.orangeview.app.Api
import com.orangeview.app.Camera
import kotlinx.coroutines.delay

/**
 * Painel: grade de câmeras ao vivo (HLS via ExoPlayer).
 * Tocar em uma câmera abre o player em tela cheia com PTZ.
 */
@Composable
fun DashboardScreen() {
    val ctx = LocalContext.current
    var cameras by remember { mutableStateOf<List<Camera>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var refresh by remember { mutableIntStateOf(0) }
    var selected by remember { mutableStateOf<Camera?>(null) }

    LaunchedEffect(refresh) {
        try {
            cameras = Api.get(ctx).cameras()
            error = null
        } catch (e: Exception) {
            error = e.message
        }
    }
    // atualiza status periodicamente
    LaunchedEffect(Unit) {
        while (true) {
            delay(10_000)
            try { cameras = Api.get(ctx).cameras() } catch (e: Exception) { /* ignora */ }
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(
            "Câmeras ao vivo",
            fontSize = 20.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(bottom = 10.dp),
        )
        if (!Api.isConfigured(ctx)) {
            InfoCard("Configure o endereço do servidor na aba Ajustes para começar.")
        } else if (error != null) {
            InfoCard("Não foi possível falar com o servidor:\n${error}")
        } else if (cameras.isEmpty()) {
            InfoCard("Nenhuma câmera cadastrada no servidor ainda.")
        } else {
            LazyVerticalGrid(
                columns = GridCells.Fixed(2),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                items(cameras, key = { it.id }) { cam ->
                    CameraTile(cam) { selected = cam }
                }
            }
        }
    }

    selected?.let { cam ->
        PlayerOverlay(cam) { selected = null }
    }
}

@Composable
private fun InfoCard(text: String) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Surface1),
        shape = RoundedCornerShape(14.dp),
    ) {
        Text(
            text,
            color = Muted,
            fontSize = 14.sp,
            modifier = Modifier.padding(16.dp),
        )
    }
}

@Composable
private fun CameraTile(cam: Camera, onClick: () -> Unit) {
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
    DisposableEffect(cam.id) {
        onDispose { player.release() }
    }

    Column {
        Box(
            Modifier
                .fillMaxWidth()
                .aspectRatio(16f / 9f)
                .clip(RoundedCornerShape(12.dp))
                .background(Color.Black)
                .clickable(onClick = onClick),
        ) {
            // snapshot fica atrás do vídeo enquanto o HLS carrega
            AsyncImage(
                model = Api.mediaUrl(ctx, cam.snapshot_url),
                contentDescription = null,
                modifier = Modifier.fillMaxSize(),
            )
            AndroidView(
                factory = { c ->
                    PlayerView(c).apply {
                        this.player = player
                        useController = false
                        resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                        setShutterBackgroundColor(android.graphics.Color.BLACK)
                    }
                },
                modifier = Modifier.fillMaxSize(),
            )
            Text(
                text = statusLabel(cam.status),
                color = Color.White,
                fontSize = 10.sp,
                fontWeight = FontWeight.Bold,
                modifier = Modifier
                    .align(Alignment.TopStart)
                    .padding(6.dp)
                    .clip(RoundedCornerShape(20.dp))
                    .background(statusColor(cam.status).copy(alpha = 0.85f))
                    .padding(horizontal = 8.dp, vertical = 3.dp),
            )
        }
        Text(
            text = cam.name,
            fontWeight = FontWeight.SemiBold,
            fontSize = 13.sp,
            modifier = Modifier.padding(top = 6.dp, start = 2.dp),
        )
        Text(
            text = cam.location ?: "",
            color = Muted,
            fontSize = 11.sp,
            modifier = Modifier.padding(start = 2.dp),
        )
    }
}
