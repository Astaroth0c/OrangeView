package com.orangeview.app.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.orangeview.app.Api
import kotlinx.coroutines.launch

/** Configuração do servidor + informações de saúde. */
@Composable
fun ConfigScreen() {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()

    var url by rememberSaveable { mutableStateOf(Api.serverUrl(ctx)) }
    var token by rememberSaveable { mutableStateOf(Api.token(ctx)) }
    var info by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        url = Api.serverUrl(ctx)
        if (Api.isConfigured(ctx)) {
            try {
                val h = Api.get(ctx).health()
                info = "Servidor: ${h.name ?: "OrangeView"} v${h.version ?: "?"}\n" +
                    "Câmeras: ${h.cameras_online ?: 0}/${h.cameras ?: 0} online\n" +
                    "Modo demo: ${if (h.demo == true) "ativo" else "não"}"
                error = null
            } catch (e: Exception) {
                error = e.message
                info = null
            }
        }
    }

    Column(Modifier.fillMaxSize().padding(12.dp)) {
        Text(
            "Ajustes",
            fontSize = 20.sp, fontWeight = FontWeight.Bold,
            modifier = Modifier.padding(bottom = 10.dp),
        )

        OutlinedTextField(
            value = url,
            onValueChange = { url = it },
            label = { Text("Endereço do servidor") },
            placeholder = { Text("http://192.168.1.10:8000") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(12.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = Orange,
                focusedLabelColor = Orange,
            ),
        )
        OutlinedTextField(
            value = token,
            onValueChange = { token = it },
            label = { Text("Token de acesso (opcional)") },
            placeholder = { Text("deixe vazio se o servidor não usa token") },
            singleLine = true,
            visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
            modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
            shape = RoundedCornerShape(12.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = Orange,
                focusedLabelColor = Orange,
            ),
        )
        Button(
            onClick = {
                scope.launch {
                    Api.setServerUrl(ctx, url)
                    Api.setToken(ctx, token)
                    try {
                        val h = Api.get(ctx).health()
                        info = "Servidor: ${h.name ?: "OrangeView"} v${h.version ?: "?"}\n" +
                            "Câmeras: ${h.cameras_online ?: 0}/${h.cameras ?: 0} online\n" +
                            "Modo demo: ${if (h.demo == true) "ativo" else "não"}"
                        error = null
                    } catch (e: Exception) {
                        error = e.message
                        info = null
                    }
                }
            },
            modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
            shape = RoundedCornerShape(12.dp),
        ) {
            Text("Salvar e testar conexão")
        }

        if (info != null) {
            Card(
                colors = CardDefaults.cardColors(containerColor = Surface1),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(top = 14.dp),
            ) {
                Text(info ?: "", fontSize = 13.sp, modifier = Modifier.padding(14.dp))
            }
        }
        if (error != null) {
            Card(
                colors = CardDefaults.cardColors(containerColor = Surface1),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth().padding(top = 14.dp),
            ) {
                Text(
                    "Falha na conexão: $error\n\n" +
                        "Dicas: use o IP da máquina onde o OrangeView roda " +
                        "(mesma rede Wi-Fi) e verifique o firewall.",
                    fontSize = 13.sp,
                    modifier = Modifier.padding(14.dp),
                )
            }
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = Surface1),
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth().padding(top = 14.dp),
        ) {
            Text(
                "OrangeView v1.1.0\n\n" +
                    "Compatível com câmeras Yoosee/YCC365 (RTSP 8554 + ONVIF 8899), " +
                    "ONVIF genérico e RTSP manual.\n\n" +
                    "Se o servidor foi iniciado com --token, informe o mesmo valor " +
                    "no campo Token de acesso.\n\n" +
                    "Para acesso de fora de casa, use VPN (ex.: WireGuard) apontando " +
                    "para o servidor.",
                fontSize = 12.sp, color = Muted,
                modifier = Modifier.padding(14.dp),
            )
        }
    }
}
