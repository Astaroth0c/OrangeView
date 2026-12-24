package com.orangeview.app

import android.content.Context
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/** Câmera retornada pela API do servidor. */
data class Camera(
    val id: Int,
    val name: String,
    val source_url: String? = null,
    val brand: String? = null,
    val ip: String? = null,
    val location: String? = null,
    val enabled: Boolean = false,
    val audio: Boolean = false,
    val ptz: Boolean = false,
    val record: Boolean = false,
    val status: String? = null,
    val hls_url: String? = null,
    val snapshot_url: String? = null,
)

/** Evento (movimento, online, offline). */
data class EventItem(
    val id: Int,
    val camera_id: Int? = null,
    val camera_name: String? = null,
    val type: String? = null,
    val ts: Double? = null,
    val snapshot_url: String? = null,
    val message: String? = null,
)

/** Segmento de gravação MP4. */
data class RecordingItem(
    val camera_id: Int? = null,
    val camera_name: String? = null,
    val path: String = "",
    val url: String = "",
    val size: Long = 0,
    val ts: Double? = null,
)

/** Resumo do servidor. */
data class Health(
    val name: String? = null,
    val version: String? = null,
    val demo: Boolean? = null,
    val uptime: Double? = null,
    val cameras: Int? = null,
    val cameras_online: Int? = null,
)

/** Corpo de um comando PTZ. */
data class PtzRequest(
    val action: String,
    val speed: Double = 0.6,
    val duration: Double = 0.8,
)

interface OrangeViewApi {
    @GET("api/cameras")
    suspend fun cameras(): List<Camera>

    @GET("api/events")
    suspend fun events(@Query("limit") limit: Int = 100): List<EventItem>

    @GET("api/recordings")
    suspend fun recordings(): List<RecordingItem>

    @GET("api/health")
    suspend fun health(): Health

    @POST("api/cameras/{id}/ptz")
    suspend fun ptz(@Path("id") id: Int, @Body body: PtzRequest)
}

/** Cliente HTTP configurado com a URL e o token salvos no dispositivo. */
object Api {
    private const val PREF = "orangeview"
    private const val KEY_URL = "server_url"
    private const val KEY_TOKEN = "server_token"

    @Volatile
    private var service: OrangeViewApi? = null

    fun serverUrl(ctx: Context): String =
        (ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)
            .getString(KEY_URL, "") ?: "").trim().trimEnd('/')

    fun setServerUrl(ctx: Context, url: String) {
        ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)
            .edit().putString(KEY_URL, url.trim().trimEnd('/')).apply()
        service = null
    }

    fun token(ctx: Context): String =
        (ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)
            .getString(KEY_TOKEN, "") ?: "").trim()

    fun setToken(ctx: Context, value: String) {
        ctx.getSharedPreferences(PREF, Context.MODE_PRIVATE)
            .edit().putString(KEY_TOKEN, value.trim()).apply()
        service = null
    }

    fun isConfigured(ctx: Context): Boolean = serverUrl(ctx).isNotEmpty()

    /** URL de mídia (HLS/foto/vídeo) com o token embutido como query. */
    fun mediaUrl(ctx: Context, path: String?): String? {
        val abs = absoluteUrl(ctx, path) ?: return null
        val token = token(ctx)
        if (token.isEmpty()) return abs
        val sep = if (abs.contains("?")) "&" else "?"
        return "$abs${sep}token=${android.net.Uri.encode(token)}"
    }

    fun get(ctx: Context): OrangeViewApi {
        service?.let { return it }
        synchronized(this) {
            service?.let { return it }
            val base = serverUrl(ctx)
            val tok = token(ctx)
            val client = okhttp3.OkHttpClient.Builder()
                .addInterceptor { chain ->
                    val req = if (tok.isEmpty()) chain.request()
                    else chain.request().newBuilder()
                        .header("X-OrangeView-Token", tok).build()
                    chain.proceed(req)
                }
                .connectTimeout(10, java.util.concurrent.TimeUnit.SECONDS)
                .readTimeout(20, java.util.concurrent.TimeUnit.SECONDS)
                .build()
            val s = Retrofit.Builder()
                .baseUrl(if (base.isEmpty()) "http://192.168.0.1/" else "$base/")
                .client(client)
                .addConverterFactory(GsonConverterFactory.create())
                .build()
                .create(OrangeViewApi::class.java)
            service = s
            return s
        }
    }
}
