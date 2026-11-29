package org.easycontrol

import android.content.Context
import android.content.Intent
import android.content.SharedPreferences
import android.os.Handler
import android.os.Looper

/**
 * Sesión compartida por el Activity y el servicio: el cliente TLS vive en el
 * servicio, así que sobrevive a que la pantalla se cierre o se gire.
 */
object ControlSession {
    const val STATUS_ACTION = "org.easycontrol.STATUS"
    const val STATUS_EXTRA = "message"
    private const val RECONNECT_DELAY_MS = 3000L

    private lateinit var appContext: Context
    private val handler = Handler(Looper.getMainLooper())
    private val listeners = mutableSetOf<(String) -> Unit>()
    private var retryScheduled = false

    val prefs: SharedPreferences
        get() = appContext.getSharedPreferences("easycontrol", Context.MODE_PRIVATE)

    val client: RemoteClient by lazy {
        RemoteClient(prefs, ::publishStatus, ::onConnectionLost)
    }

    /** Host al que queremos estar conectados mientras el servicio esté activo. */
    @Volatile
    var desiredHost: String = ""
        private set

    fun init(context: Context) {
        appContext = context.applicationContext
    }

    fun register(listener: (String) -> Unit) {
        synchronized(listeners) { listeners.add(listener) }
    }

    fun unregister(listener: (String) -> Unit) {
        synchronized(listeners) { listeners.remove(listener) }
    }

    fun publishStatus(message: String) {
        synchronized(listeners) { listeners.toList() }.forEach { it(message) }
        val intent = Intent(STATUS_ACTION).setPackage(appContext.packageName).putExtra(STATUS_EXTRA, message)
        appContext.sendBroadcast(intent)
    }

    fun setHost(host: String) {
        desiredHost = host.trim()
        prefs.edit().putString("background_host", desiredHost).apply()
    }

    fun clearHost() {
        desiredHost = ""
        prefs.edit().remove("background_host").apply()
    }

    fun savedHost(): String = prefs.getString("background_host", "") ?: ""

    private fun onConnectionLost() {
        scheduleReconnect()
    }

    /** Reintenta con el token guardado; nunca se hace red en el hilo de la UI. */
    fun scheduleReconnect() {
        val host = desiredHost
        if (host.isEmpty() || retryScheduled) return
        retryScheduled = true
        handler.postDelayed({
            retryScheduled = false
            if (desiredHost.isEmpty() || client.connected) return@postDelayed
            Thread {
                try {
                    client.connect(host)
                } catch (_: Exception) {
                    scheduleReconnect()
                }
            }.start()
        }, RECONNECT_DELAY_MS)
    }
}
