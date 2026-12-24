package com.orangeview.app

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Formata um timestamp Unix (segundos) em data/hora brasileira. */
fun formatTs(ts: Double?): String = SimpleDateFormat(
    "dd/MM/yyyy HH:mm:ss", Locale("pt", "BR")
).format(Date((ts ?: 0.0).toLong() * 1000))

/** Formata bytes em KB/MB/GB legíveis. */
fun formatBytes(n: Long): String = when {
    n >= 1_073_741_824 -> String.format(Locale.US, "%.2f GB", n / 1_073_741_824.0)
    n >= 1_048_576 -> String.format(Locale.US, "%.1f MB", n / 1_048_576.0)
    n > 0 -> "${n / 1024} KB"
    else -> "-"
}

/** Converte caminhos relativos da API em URLs absolutas. */
fun absoluteUrl(ctx: android.content.Context, path: String?): String? {
    if (path.isNullOrBlank()) return null
    if (path.startsWith("http")) return path
    val base = Api.serverUrl(ctx)
    if (base.isEmpty()) return null
    return "$base${if (path.startsWith("/")) path else "/$path"}"
}
