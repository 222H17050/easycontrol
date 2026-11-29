package org.easycontrol

import java.math.BigDecimal
import kotlin.math.abs

/**
 * Espejo de src/common/protocol.py: un objeto JSON por línea sobre TLS.
 * Las claves y su orden son los que validan los vectores compartidos.
 */
object Protocol {
    const val PORT = 8765

    val GESTURES = listOf(
        "search", "notifications", "task_view", "show_desktop",
        "switcher_next", "switcher_previous", "switcher_done",
        "desktop_next", "desktop_previous", "zoom_in", "zoom_out",
    )
    val BUTTONS = listOf("left", "middle", "right")
    val ACTIONS = listOf("down", "up", "click")
    val MODS = listOf("ctrl", "alt", "shift", "win")

    fun move(dx: Double, dy: Double): Msg.Move {
        number(dx, 4096.0)
        number(dy, 4096.0)
        return Msg.Move(dx, dy)
    }

    fun button(which: String, action: String): Msg.Button {
        require(which in BUTTONS && action in ACTIONS) { "boton o accion invalidos" }
        return Msg.Button(which, action)
    }

    fun scroll(dx: Double, dy: Double): Msg.Scroll {
        number(dx, 64.0)
        number(dy, 64.0)
        return Msg.Scroll(dx, dy)
    }

    fun text(value: String): Msg.Text {
        require(value.isNotEmpty() && value.length <= 4096) { "texto invalido" }
        return Msg.Text(value)
    }

    fun key(name: String, mods: List<String> = emptyList()): Msg.Key {
        require(name.isNotEmpty() && name.length <= 64) { "tecla invalida" }
        require(mods.all { it in MODS } && mods.toSet().size == mods.size) { "modificadores invalidos" }
        return Msg.Key(name, mods)
    }

    fun gesture(name: String): Msg.Gesture {
        require(name in GESTURES) { "gesto invalido" }
        return Msg.Gesture(name)
    }

    fun pair(pin: String) = Msg.Pair(pin)
    fun pairQr(secret: String) = Msg.PairQr(secret)
    fun token(value: String) = Msg.Token(value)
    fun auth(ok: Boolean, message: String = "", tokenValue: String = "", mac: String = "") =
        Msg.Auth(ok, message, tokenValue, mac)
    fun status(message: String) = Msg.Status(message)

    sealed class Msg {
        abstract fun toJson(): String

        data class Move(val dx: Double, val dy: Double) : Msg() {
            override fun toJson() = """{"t":"move","dx":${number(dx, 4096.0)},"dy":${number(dy, 4096.0)}}"""
        }

        data class Button(val button: String, val action: String) : Msg() {
            override fun toJson() = """{"t":"button","button":${jsonText(button)},"action":${jsonText(action)}}"""
        }

        data class Scroll(val dx: Double, val dy: Double) : Msg() {
            override fun toJson() = """{"t":"scroll","dx":${number(dx, 64.0)},"dy":${number(dy, 64.0)}}"""
        }

        data class Text(val text: String) : Msg() {
            override fun toJson() = """{"t":"text","text":${jsonText(text)}}"""
        }

        data class Key(val key: String, val mods: List<String>) : Msg() {
            override fun toJson() =
                """{"t":"key","key":${jsonText(key)},"mods":[${mods.joinToString(",") { jsonText(it) }}]}"""
        }

        data class Gesture(val gesture: String) : Msg() {
            override fun toJson() = """{"t":"gesture","gesture":${jsonText(gesture)}}"""
        }

        data class Pair(val pin: String) : Msg() {
            override fun toJson() = """{"t":"pair","pin":${jsonText(pin)}}"""
        }

        data class PairQr(val secret: String) : Msg() {
            override fun toJson() = """{"t":"pair_qr","secret":${jsonText(secret)}}"""
        }

        data class Token(val token: String) : Msg() {
            override fun toJson() = """{"t":"token","token":${jsonText(token)}}"""
        }

        data class Auth(val ok: Boolean, val message: String, val tokenValue: String, val mac: String) : Msg() {
            override fun toJson() = buildString {
                append("{\"t\":\"auth\",\"ok\":").append(ok)
                append(',').append(field("message", message))
                if (tokenValue.isNotEmpty()) append(',').append(field("token", tokenValue))
                if (mac.isNotEmpty()) append(',').append(field("mac", mac))
                append('}')
            }
        }

        data class Status(val message: String) : Msg() {
            override fun toJson() = """{"t":"status","message":${jsonText(message)}}"""
        }
    }
}

private fun number(value: Double, limit: Double): String {
    require(value.isFinite() && abs(value) <= limit) { "numero fuera de rango" }
    return BigDecimal.valueOf(value).toPlainString()
}

private fun jsonText(value: String): String = buildString {
    append('"')
    for (char in value) {
        when (char) {
            '"' -> append("\\\"")
            '\\' -> append("\\\\")
            '\b' -> append("\\b")
            '\u000C' -> append("\\f")
            '\n' -> append("\\n")
            '\r' -> append("\\r")
            '\t' -> append("\\t")
            else -> if (char.code < 0x20) {
                append("\\u")
                append(char.code.toString(16).padStart(4, '0'))
            } else {
                append(char)
            }
        }
    }
    append('"')
}

private fun field(name: String, value: String) = "\"$name\":${jsonText(value)}"
