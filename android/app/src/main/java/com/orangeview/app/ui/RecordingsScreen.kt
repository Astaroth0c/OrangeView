package com.orangeview.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.orangeview.app.Api
import com.orangeview.app.RecordingItem
import com.orangeview.app.formatBytes
import com.orangeview.app.formatTs

/** Lista de gravações contínuas (segmentos MP4) por câmera. */
@Composable
fun RecordingsScreen() {
    val ctx = LocalContext.current
    var recordings by remember { mutableStateOf<List<RecordingItem>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var playing by remember { mutableStateOf<RecordingItem?>(null) }

    LaunchedEffect(Unit) {
        try {
            recordings = Api.get(ctx).recordings()
            error = null
        } catch (e: Exception) {
            error = e.message
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(
            "Gravações",
            fontSize = 20.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(bottom = 10.dp),
        )
        if (error != null) {
            Text("Erro: $error", color = ErrRed, fontSize = 13.sp)
        } else if (recordings.isEmpty()) {
            Text(
                "Nenhuma gravação ainda. Ative a gravação contínua de uma câmera no servidor.",
                color = Muted, fontSize = 13.sp,
            )
        } else {
            LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(recordings.take(200), key = { it.path }) { rec ->
                    RecordingRow(rec) { playing = rec }
                }
            }
        }
    }

    playing?.let { rec ->
        VideoOverlay(
            url = Api.mediaUrl(ctx, rec.url) ?: "",
            title = "${rec.camera_name ?: ""} - ${rec.path.substringAfterLast('/')}",
        ) { playing = null }
    }
}

@Composable
private fun RecordingRow(rec: RecordingItem, onClick: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(containerColor = Surface1),
        shape = RoundedCornerShape(12.dp),
        modifier = Modifier.fillMaxWidth(),
        onClick = onClick,
    ) {
        Column(Modifier.padding(14.dp)) {
            Row(Modifier.fillMaxWidth()) {
                Text(
                    rec.camera_name ?: "Câmera",
                    fontWeight = FontWeight.SemiBold, fontSize = 14.sp,
                    modifier = Modifier.weight(1f),
                )
                Text(formatBytes(rec.size), color = Muted, fontSize = 12.sp)
            }
            Text(
                rec.path.substringAfterLast('/'),
                color = Muted, fontSize = 12.sp,
                modifier = Modifier.padding(top = 3.dp),
            )
            Text(
                formatTs(rec.ts),
                color = Muted, fontSize = 11.sp,
                modifier = Modifier.padding(top = 2.dp),
            )
        }
    }
}
