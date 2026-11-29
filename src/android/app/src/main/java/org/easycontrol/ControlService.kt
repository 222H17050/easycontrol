package org.easycontrol

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder

/** Servicio en primer plano: mantiene el TLS vivo aunque se cierre la app. */
class ControlService : Service() {
    companion object {
        const val ACTION_CONNECT = "org.easycontrol.CONNECT"
        const val ACTION_STOP = "org.easycontrol.STOP"
        const val EXTRA_HOST = "host"
        const val EXTRA_PIN = "pin"
        const val EXTRA_SECRET = "secret"
        const val EXTRA_FINGERPRINT = "fingerprint"
        private const val CHANNEL_ID = "easycontrol-connection"
        private const val NOTIFICATION_ID = 7

        fun start(context: Context) = launch(context, Intent(context, ControlService::class.java))

        fun connect(
            context: Context,
            host: String,
            pin: String = "",
            secret: String = "",
            fingerprint: String = "",
        ) = launch(
            context,
            Intent(context, ControlService::class.java).apply {
                action = ACTION_CONNECT
                putExtra(EXTRA_HOST, host)
                putExtra(EXTRA_PIN, pin)
                putExtra(EXTRA_SECRET, secret)
                putExtra(EXTRA_FINGERPRINT, fingerprint)
            },
        )

        fun disconnect(context: Context) =
            launch(context, Intent(context, ControlService::class.java).setAction(ACTION_STOP))

        private fun launch(context: Context, intent: Intent) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }
    }

    @Volatile
    private var active = true

    override fun onCreate() {
        super.onCreate()
        ControlSession.init(this)
        createChannel()
        val notification = notification(getString(R.string.notification_waiting))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE,
            )
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
        ControlSession.register(::onStatus)
        val host = ControlSession.savedHost()
        if (host.isNotEmpty()) {
            ControlSession.setHost(host)
            connectTo(host)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_CONNECT -> {
                val host = intent.getStringExtra(EXTRA_HOST)?.trim().orEmpty()
                if (host.isNotEmpty()) {
                    connectTo(
                        host,
                        intent.getStringExtra(EXTRA_PIN) ?: "",
                        intent.getStringExtra(EXTRA_SECRET) ?: "",
                        intent.getStringExtra(EXTRA_FINGERPRINT) ?: "",
                    )
                }
            }
            ACTION_STOP -> {
                ControlSession.clearHost()
                ControlSession.client.disconnect()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return START_NOT_STICKY
            }
        }
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        active = false
        ControlSession.unregister(::onStatus)
        super.onDestroy()
    }

    private fun connectTo(host: String, pin: String = "", secret: String = "", fingerprint: String = "") {
        ControlSession.setHost(host)
        Thread {
            try {
                ControlSession.client.connect(host, pin, secret, fingerprint)
            } catch (exc: Exception) {
                ControlSession.publishStatus("No se pudo conectar: ${exc.message}")
                ControlSession.scheduleReconnect()
            }
        }.start()
    }

    private fun onStatus(message: String) {
        if (!active) return
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(message))
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID,
                getString(R.string.notification_channel),
                NotificationManager.IMPORTANCE_LOW,
            )
            getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
        }
    }

    private fun notification(message: String): Notification {
        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        val pending = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            flags,
        )
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(message)
            .setContentIntent(pending)
            .setOngoing(true)
            .setCategory(Notification.CATEGORY_SERVICE)
            .build()
    }
}
