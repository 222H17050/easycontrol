package org.easycontrol

import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** Los mismos vectores que valida tests/test_protocol.py en Python. */
class ProtocolTest {
    private val vectors: List<String>
        get() = File(System.getProperty("protocol.vectors") ?: error("falta protocol.vectors"))
            .readLines()
            .filter { it.isNotBlank() }

    @Test
    fun buildersMatchSharedVectors() {
        val built = listOf(
            Protocol.move(3.5, -2.0).toJson(),
            Protocol.button("left", "click").toJson(),
            Protocol.scroll(0.0, -1.5).toJson(),
            Protocol.text("hola ñ").toJson(),
            Protocol.key("c", listOf("ctrl")).toJson(),
            Protocol.gesture("zoom_in").toJson(),
            Protocol.pair("123456").toJson(),
            Protocol.pairQr("abc123").toJson(),
            Protocol.token("abc123").toJson(),
            Protocol.auth(true, "OK", "abc123", "aa:bb:cc:dd:ee:ff").toJson(),
            Protocol.status("Teléfono conectado").toJson(),
        )
        assertEquals(vectors, built)
    }

    @Test
    fun invalidValuesAreRejected() {
        assertFails { Protocol.button("x", "click") }
        assertFails { Protocol.gesture("nope") }
        assertFails { Protocol.key("a", listOf("ctrl", "ctrl")) }
        assertFails { Protocol.move(5000.0, 0.0) }
        assertFails { Protocol.scroll(0.0, 100.0) }
    }

    private fun assertFails(block: () -> Unit) {
        try {
            block()
            throw AssertionError("se esperaba IllegalArgumentException")
        } catch (_: IllegalArgumentException) {
            // correcto
        }
    }
}
