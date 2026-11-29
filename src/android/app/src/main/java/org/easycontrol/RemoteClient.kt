package org.easycontrol

import android.content.SharedPreferences
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.security.KeyStore
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.X509Certificate
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.locks.ReentrantLock
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import javax.net.ssl.X509TrustManager
import kotlin.concurrent.withLock

/** Cliente TLS: emparejamiento por PIN/token, eventos y Wake-on-LAN. */
class RemoteClient(
    private val prefs: SharedPreferences,
    private val onStatus: (String) -> Unit,
    private val onDisconnected: (() -> Unit)? = null,
) {
    private val lock = ReentrantLock()
    private var socket: SSLSocket? = null
    private var output: OutputStreamWriter? = null
    private var readerThread: Thread? = null
    private var writerThread: Thread? = null
    private var outgoing = LinkedBlockingQueue<Any>()
    @Volatile private var stopped = true
    @Volatile private var generation = 0

    @Volatile var connected = false
        private set

    var token: String = readToken()
        private set
    var mac: String = prefs.getString("mac", "") ?: ""
        private set

    private companion object {
        const val KEY_ALIAS = "easycontrol_token"
        const val TOKEN_ENC = "token_enc"
        const val IV_LENGTH = 12
    }

    private object Stop

    private val trustAll = object : X509TrustManager {
        override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit
        override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) = Unit
        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    private fun factory(): SSLSocketFactory {
        val context = SSLContext.getInstance("TLS")
        context.init(null, arrayOf(trustAll), SecureRandom())
        return context.socketFactory
    }

    /** Clave AES de 256 bits guardada en AndroidKeyStore (nunca exportable). */
    private fun tokenKey(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (!store.containsAlias(KEY_ALIAS)) {
            val spec = KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
            KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
                init(spec)
                generateKey()
            }
        }
        return store.getKey(KEY_ALIAS, null) as SecretKey
    }

    private fun encryptToken(value: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, tokenKey())
        val payload = cipher.iv + cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(payload, Base64.NO_WRAP)
    }

    private fun decryptToken(stored: String): String {
        val payload = Base64.decode(stored, Base64.DEFAULT)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(
            Cipher.DECRYPT_MODE,
            tokenKey(),
            GCMParameterSpec(128, payload.copyOfRange(0, IV_LENGTH)),
        )
        return String(cipher.doFinal(payload, IV_LENGTH, payload.size - IV_LENGTH), Charsets.UTF_8)
    }

    /** Lee el token cifrado, migrando el texto plano de versiones anteriores. */
    private fun readToken(): String {
        val encrypted = prefs.getString(TOKEN_ENC, "")
        if (!encrypted.isNullOrEmpty()) {
            try {
                return decryptToken(encrypted)
            } catch (_: Exception) {
                // La clave se perdió (reinstalación): el token ya no sirve.
                prefs.edit().remove(TOKEN_ENC).apply()
            }
        }
        val plain = prefs.getString("token", "")
        if (!plain.isNullOrEmpty()) {
            prefs.edit().putString(TOKEN_ENC, encryptToken(plain)).remove("token").apply()
            return plain
        }
        return ""
    }

    private fun saveToken(value: String) {
        token = value
        prefs.edit().putString(TOKEN_ENC, encryptToken(value)).remove("token").apply()
    }

    private fun clearToken() {
        token = ""
        prefs.edit().remove("token").remove(TOKEN_ENC).apply()
        try {
            KeyStore.getInstance("AndroidKeyStore").apply { load(null) }.deleteEntry(KEY_ALIAS)
        } catch (_: Exception) {
            Unit
        }
    }

    /** SHA-256 del certificado del PC: huella para detectar impostores en la LAN. */
    private fun certificateFingerprint(ssl: SSLSocket): String {
        val certificate = ssl.session.peerCertificates.firstOrNull() as? X509Certificate
            ?: throw SecurityException("El PC no presentó certificado")
        val hash = MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
        return hash.joinToString("") { (it.toInt() and 0xff).toString(16).padStart(2, '0') }
    }

    private fun fingerprintKey(host: String) = "certfp:$host"

    fun connect(host: String, pin: String = "", qrSecret: String = "", expectedFingerprint: String = "") {
        disconnect()
        val generation = this.generation
        stopped = false
        var ssl: SSLSocket? = null
        try {
            val address = host.trim()
            ssl = factory().createSocket(address, Protocol.PORT) as SSLSocket
            ssl.soTimeout = 10_000
            ssl.startHandshake()

            // Trust on first use: la primera vez se empareja con PIN y se
            // recuerda la huella; un cambio posterior se rechaza.
            val fingerprint = certificateFingerprint(ssl)
            // El QR del servidor también trae la huella: la comparamos con el certificado real.
            val trusted = if (expectedFingerprint.isNotEmpty()) {
                expectedFingerprint
            } else {
                prefs.getString(fingerprintKey(address), "") ?: ""
            }
            if (trusted.isNotEmpty() && !MessageDigest.isEqual(
                    trusted.toByteArray(Charsets.UTF_8),
                    fingerprint.toByteArray(Charsets.UTF_8),
                )
            ) {
                throw SecurityException(
                    "El certificado del PC cambió; borra el dispositivo y vuelve a emparejar con el PIN",
                )
            }

            val input = BufferedReader(InputStreamReader(ssl.inputStream, Charsets.UTF_8))
            val stream = OutputStreamWriter(ssl.outputStream, Charsets.UTF_8)

            fun readAnswer(): JSONObject {
                val line = input.readLine() ?: throw java.io.EOFException("El PC cerró la conexión")
                return JSONObject(line)
            }

            // Sin huella conocida no enviamos el token: exigimos PIN o QR.
            val usedQr = qrSecret.isNotEmpty()
            val usedToken = !usedQr && trusted.isNotEmpty() && token.isNotEmpty()
            sendRaw(
                stream,
                when {
                    usedQr -> Protocol.pairQr(qrSecret)
                    usedToken -> Protocol.token(token)
                    else -> Protocol.pair(pin)
                },
            )
            var answer = readAnswer()
            if (!answer.optBoolean("ok") && usedToken && pin.isNotEmpty()) {
                sendRaw(stream, Protocol.pair(pin))
                answer = readAnswer()
            }
            if (!answer.optBoolean("ok")) {
                throw IllegalArgumentException(answer.optString("message", "No se pudo emparejar"))
            }
            if (answer.has("token")) {
                saveToken(answer.getString("token"))
            }
            if (answer.has("mac")) {
                mac = answer.getString("mac")
                prefs.edit().putString("mac", mac).apply()
            }
            prefs.edit().putString(fingerprintKey(address), fingerprint).apply()

            // El servidor no envía nada tras emparejar: sin timeout de lectura.
            ssl.soTimeout = 0
            socket = ssl
            output = stream
            connected = true
            onStatus("Conectado")

            val queue = LinkedBlockingQueue<Any>()
            outgoing = queue
            readerThread = Thread({ listen(input, generation) }, "easycontrol-reader").apply {
                isDaemon = true
                start()
            }
            writerThread = Thread({ writeLoop(queue, stream, generation) }, "easycontrol-writer").apply {
                isDaemon = true
                start()
            }
        } catch (exc: Exception) {
            stopped = true
            connected = false
            socket = null
            output = null
            readerThread = null
            writerThread = null
            try {
                ssl?.close()
            } catch (_: Exception) {
                Unit
            }
            throw exc
        }
    }

    private fun sendRaw(stream: OutputStreamWriter, message: Protocol.Msg) {
        stream.write(message.toJson() + "\n")
        stream.flush()
    }

    /** Encola el evento: nunca se hace red en el hilo de la interfaz. */
    fun send(message: Protocol.Msg) {
        if (!connected || stopped || generation != this.generation) return
        outgoing.offer(message)
    }

    private fun writeLoop(queue: LinkedBlockingQueue<Any>, stream: OutputStreamWriter, generation: Int) {
        try {
            while (!stopped && generation == this.generation) {
                val item = queue.take()
                if (item === Stop) break
                sendRaw(stream, item as Protocol.Msg)
            }
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
        } catch (_: Exception) {
            fail(generation)
        }
    }

    private fun listen(input: BufferedReader, generation: Int) {
        try {
            while (!stopped && generation == this.generation) {
                val line = input.readLine() ?: break
                val message = JSONObject(line)
                if (message.optString("t") == "status") onStatus(message.optString("message"))
            }
        } catch (_: Exception) {
            Unit
        } finally {
            fail(generation)
        }
    }

    /** Sólo la generación activa puede marcar la conexión como perdida. */
    private fun fail(generation: Int) {
        if (generation != this.generation || !connected) return
        this.generation++
        stopped = true
        connected = false
        output = null
        outgoing.clear()
        outgoing.offer(Stop)
        try {
            socket?.close()
        } catch (_: Exception) {
            Unit
        }
        socket = null
        readerThread = null
        writerThread = null
        onStatus("Desconectado del PC")
        onDisconnected?.invoke()
    }

    fun wake(): Boolean {
        val clean = mac.replace(":", "").replace("-", "")
        val payload = try {
            clean.chunked(2).map { it.toInt(16).toByte() }.toByteArray()
        } catch (_: NumberFormatException) {
            return false
        }
        if (payload.size != 6) return false
        return try {
            val magic = ByteArray(6) { 0xff.toByte() } + (1..16).flatMap { payload.toList() }.toByteArray()
            DatagramSocket().use { datagram ->
                datagram.broadcast = true
                datagram.send(DatagramPacket(magic, magic.size, InetAddress.getByName("255.255.255.255"), 9))
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    fun forget(host: String? = null) {
        disconnect()
        clearToken()
        mac = ""
        val editor = prefs.edit().remove("mac")
        if (host != null) editor.remove(fingerprintKey(host))
        editor.apply()
    }

    fun disconnect() {
        val wasConnected = connected
        generation++
        stopped = true
        connected = false
        output = null
        outgoing.clear()
        outgoing.offer(Stop)
        try {
            socket?.close()
        } catch (_: Exception) {
            Unit
        }
        socket = null
        readerThread = null
        writerThread = null
        if (wasConnected) onStatus("Desconectado del PC")
    }
}
