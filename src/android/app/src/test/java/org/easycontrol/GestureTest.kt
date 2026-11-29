package org.easycontrol

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Port de tests/test_gestures.py: misma máquina de gestos, ejecutada en JVM. */
class GestureTest {
    private fun collect(actions: (Gestures) -> Unit = {}): Pair<List<Protocol.Msg>, Gestures> {
        val sent = mutableListOf<Protocol.Msg>()
        val engine = Gestures(sent::add)
        actions(engine)
        return sent to engine
    }

    private fun assertHas(sent: List<Protocol.Msg>, message: Protocol.Msg) {
        assertTrue("falta ${message.toJson()} en ${sent.map { it.toJson() }}", message.toJson() in sent.map { it.toJson() })
    }

    @Test
    fun singleFingerClick() {
        val (sent, engine) = collect()
        engine.down(1, 10.0, 10.0)
        engine.up(1, 10.0, 10.0)
        assertEquals(listOf(Protocol.button("left", "click").toJson()), sent.map { it.toJson() })
    }

    @Test
    fun oneFingerMovesPointer() {
        val (sent, engine) = collect()
        engine.down(1, 10.0, 10.0)
        engine.move(1, 30.0, 20.0)
        engine.up(1, 30.0, 20.0)
        assertTrue(sent.any { it is Protocol.Msg.Move && it.dx > 0 && it.dy > 0 })
    }

    @Test
    fun twoFingerTapIsRightClick() {
        val (sent, _) = collect { engine ->
            engine.down(1, 10.0, 10.0)
            engine.down(2, 20.0, 20.0)
            engine.up(1, 10.0, 10.0)
            engine.up(2, 20.0, 20.0)
        }
        assertEquals(listOf(Protocol.button("right", "click").toJson()), sent.map { it.toJson() })
    }

    @Test
    fun twoFingerScroll() {
        val (sent, _) = collect { engine ->
            engine.down(1, 10.0, 10.0)
            engine.down(2, 20.0, 20.0)
            engine.move(1, 10.0, 60.0)
            engine.move(2, 20.0, 70.0)
            engine.up(1, 10.0, 60.0)
            engine.up(2, 20.0, 70.0)
        }
        assertTrue(sent.any { it is Protocol.Msg.Scroll && it.dy < 0 })
    }

    @Test
    fun threeFingerTapIsSearch() {
        val (sent, _) = collect { engine ->
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.down(index + 1, x, 10.0) }
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.up(index + 1, x, 10.0) }
        }
        assertHas(sent, Protocol.gesture("search"))
    }

    @Test
    fun fourFingerTapIsNotifications() {
        val (sent, _) = collect { engine ->
            listOf(10.0, 20.0, 30.0, 40.0).forEachIndexed { index, x -> engine.down(index + 1, x, 10.0) }
            listOf(10.0, 20.0, 30.0, 40.0).forEachIndexed { index, x -> engine.up(index + 1, x, 10.0) }
        }
        assertHas(sent, Protocol.gesture("notifications"))
    }

    @Test
    fun threeFingerSwipeUpIsTaskView() {
        val (sent, _) = collect { engine ->
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.down(index + 1, x, 100.0) }
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.move(index + 1, x, 20.0) }
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.up(index + 1, x, 20.0) }
        }
        assertHas(sent, Protocol.gesture("task_view"))
    }

    @Test
    fun threeFingerSwipeDownIsShowDesktop() {
        val (sent, _) = collect { engine ->
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.down(index + 1, x, 20.0) }
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.move(index + 1, x, 100.0) }
            listOf(10.0, 20.0, 30.0).forEachIndexed { index, x -> engine.up(index + 1, x, 100.0) }
        }
        assertHas(sent, Protocol.gesture("show_desktop"))
    }

    @Test
    fun twoFingerPinchZoomsIn() {
        val (sent, _) = collect { engine ->
            engine.down(1, 20.0, 100.0)
            engine.down(2, 40.0, 100.0)
            engine.move(1, 0.0, 100.0)
            engine.move(2, 100.0, 100.0)
            engine.up(1, 0.0, 100.0)
            engine.up(2, 100.0, 100.0)
        }
        assertHas(sent, Protocol.gesture("zoom_in"))
    }

    @Test
    fun threeFingerHorizontalOpensAppSwitcher() {
        val (sent, _) = collect { engine ->
            listOf(100.0, 110.0, 120.0).forEachIndexed { index, x -> engine.down(index + 1, x, 10.0) }
            listOf(100.0, 110.0, 120.0).forEachIndexed { index, x -> engine.move(index + 1, x + 40.0, 10.0) }
            listOf(100.0, 110.0, 120.0).forEachIndexed { index, x -> engine.up(index + 1, x + 40.0, 10.0) }
        }
        assertHas(sent, Protocol.gesture("switcher_next"))
        assertHas(sent, Protocol.gesture("switcher_done"))
    }

    @Test
    fun fourFingerHorizontalChangesVirtualDesktop() {
        val (sent, _) = collect { engine ->
            listOf(100.0, 110.0, 120.0, 130.0).forEachIndexed { index, x -> engine.down(index + 1, x, 10.0) }
            listOf(100.0, 110.0, 120.0, 130.0).forEachIndexed { index, x -> engine.move(index + 1, x - 40.0, 10.0) }
            listOf(100.0, 110.0, 120.0, 130.0).forEachIndexed { index, x -> engine.up(index + 1, x - 40.0, 10.0) }
        }
        assertHas(sent, Protocol.gesture("desktop_next"))
    }

    @Test
    fun doubleTapAndHoldDrags() {
        val (sent, engine) = collect()
        engine.down(1, 10.0, 10.0)
        engine.up(1, 10.0, 10.0)
        engine.down(1, 10.0, 10.0)
        engine.move(1, 40.0, 10.0)
        assertHas(sent, Protocol.button("left", "down"))
        engine.up(1, 40.0, 10.0)
        assertHas(sent, Protocol.button("left", "up"))
    }
}
