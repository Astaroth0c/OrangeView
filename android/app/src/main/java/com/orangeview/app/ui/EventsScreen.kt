package com.orangeview.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import coil.compose.AsyncImage
import com.orangeview.app.Api
import com.orangeview.app.EventItem
import com.orangeview.app.formatTs
import kotlinx.coroutines.delay

private fun chipColor(type: String?): Color = when (type) {
    "motion" -> Orange
    "online" -> OkGreen
    else -> ErrRed
}

private fun chipLabel(type: String?): String = when (type) {
    "motion" -> "MOVIMENTO"
    "online" -> "ONLINE"
    "offline" -> "OFFLINE"
    else -> (type ?: "EVENTO").uppercase()
}

/** Lista de eventos (movimento, conexões) com miniaturas. */
@Composable
fun EventsScreen() {
    val ctx = LocalContext.current
    var events by remember { mutableStateOf<List<EventItem>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var refresh by remember { mutableIntStateOf(0) }

    LaunchedEffect(refresh) {
        try {
            events = Api.get(ctx).events()
            error = null
        } catch (e: Exception) {
            error = e.message
        }
    }
    LaunchedEffect(Unit) {
        while (true) {
            delay(8_000)
            try { events = Api.get(ctx).events() } catch (e: Exception) { /* ignora */ }
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(
            "Eventos",
            fontSize = 20.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(bottom = 10.dp),
        )
        if (error != null) {
            Text("Erro: $error", color = ErrRed, fontSize = 13.sp)
        } else if (events.isEmpty()) {
            Text("Nenhum evento registrado ainda.", color = Muted, fontSize = 13.sp)
        } else {
            LazyColumn(verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
                items(events, key = { it.id }) { ev ->
                    EventRow(ev)
                }
            }
        }
    }
}

@Composable
private fun EventRow(ev: EventItem) {
    val ctx = LocalContext.current
    Card(
        colors = CardDefaults.cardColors(containerColor = Surface1),
        shape = RoundedCornerShape(12.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(120.dp, 68.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(Color.Black),
            ) {
                AsyncImage(
                    model = Api.mediaUrl(ctx, ev.snapshot_url),
                    contentDescription = null,
                    modifier = Modifier.fillMaxSize(),
                )
            }
            Column(Modifier.padding(start = 12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        chipLabel(ev.type),
                        color = Color.White,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier
                            .clip(RoundedCornerShape(20.dp))
                            .background(chipColor(ev.type))
                            .padding(horizontal = 8.dp, vertical = 3.dp),
                    )
                    Text(
                        ev.camera_name ?: "",
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.sp,
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
                Text(
                    ev.message ?: "",
                    color = Muted, fontSize = 12.sp,
                    modifier = Modifier.padding(top = 4.dp),
                )
                Text(
                    formatTs(ev.ts),
                    color = Muted, fontSize = 11.sp,
                    modifier = Modifier.padding(top = 2.dp),
                )
            }
        }
    }
}
