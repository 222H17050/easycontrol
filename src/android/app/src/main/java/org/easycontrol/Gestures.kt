package org.easycontrol

import kotlin.math.abs
import kotlin.math.hypot

/**
 * Port de src/phone/gestures.py: el mismo conjunto de gestos de NectarLink.
 * Sin clases de Android para poder probarlo con `gradlew test`.
 */
class Gestures(
    private val send: (Protocol.Msg) -> Unit,
    private val onTouch: ((Pair<Double, Double>?) -> Unit)? = null,
    private val onDrag: ((Boolean) -> Unit)? = null,
    density: Double = 1.0,
) {
    companion object {
        const val REFERENCE_DENSITY = 2.625
        const val SLOP = 12.0
        const val SWIPE_PX = 60.0
        const val SWITCHER_STEP_PX = 90.0
        const val ZOOM_STEP_PX = 40.0
        const val TAP_TIMEOUT = 0.24
        const val DOUBLE_TAP_WINDOW = 0.26
    }

    private val toReference = REFERENCE_DENSITY / density

    var sensitivity = 1.0

    private val touches = mutableMapOf<Int, Pair<Double, Double>>()
    private var previous = mutableMapOf<Int, Pair<Double, Double>>()
    private var downTime = 0.0
    private var maxPointers = 0
    private var totalMoved = 0.0
    private var scrollX = 0.0
    private var scrollY = 0.0
    private var drag = false
    private var dragHold = false
    private var pinching = false
    private var twoDecided = false
    private var spreadStart = -1.0
    private var lastSpread = -1.0
    private var zoomAcc = 0.0
    private var twoMoved = 0.0
    private var multiDx = 0.0
    private var multiDy = 0.0
    private var swiped = false
    private var switcherOpen = false
    private var switcherAcc = 0.0
    private var lastTapTime = 0.0

    private fun now(): Double = System.nanoTime() / 1_000_000_000.0

    private fun fire(message: Protocol.Msg) = send(message)

    private fun reset() {
        downTime = 0.0
        maxPointers = 0
        totalMoved = 0.0
        scrollX = 0.0
        scrollY = 0.0
        drag = false
        dragHold = false
        pinching = false
        twoDecided = false
        spreadStart = -1.0
        lastSpread = -1.0
        zoomAcc = 0.0
        twoMoved = 0.0
        multiDx = 0.0
        multiDy = 0.0
        swiped = false
        switcherOpen = false
        switcherAcc = 0.0
        lastTapTime = 0.0
    }

    fun down(uid: Int, x: Double, y: Double) {
        if (touches.isEmpty()) {
            val previousTap = lastTapTime
            reset()
            downTime = now()
            dragHold = (downTime - previousTap) <= DOUBLE_TAP_WINDOW
        }
        touches[uid] = x to y
        maxPointers = maxOf(maxPointers, touches.size)
        if (maxPointers > 1) {
            if (drag) {
                fire(Protocol.button("left", "up"))
                drag = false
                onDrag?.invoke(false)
            }
            dragHold = false
        }
        onTouch?.invoke(x to y)
    }

    fun move(uid: Int, x: Double, y: Double) {
        val old = touches[uid] ?: return
        val dx = x - old.first
        val dy = y - old.second
        touches[uid] = x to y
        val count = touches.size
        if (count > maxPointers) {
            maxPointers = count
            if (drag) {
                fire(Protocol.button("left", "up"))
                drag = false
                onDrag?.invoke(false)
            }
            dragHold = false
        }

        if (count == 1 && maxPointers == 1) {
            val dist = hypot(dx, dy)
            totalMoved += dist
            if (dragHold && !drag && totalMoved > SLOP * 0.6) {
                drag = true
                onDrag?.invoke(true)
                fire(Protocol.button("left", "down"))
            }
            if (dist > 0.0) {
                val gain = 1.0 + minOf(dist / 40.0, 2.0)
                fire(Protocol.move(dx * toReference * gain * sensitivity, dy * toReference * gain * sensitivity))
            }
            onTouch?.invoke(x to y)
            return
        }

        if (count < 2) return

        var avgDx = 0.0
        var avgDy = 0.0
        var cx = 0.0
        var cy = 0.0
        for ((id, point) in touches) {
            val origin = previous[id] ?: point
            avgDx += point.first - origin.first
            avgDy += point.second - origin.second
            cx += point.first
            cy += point.second
        }
        previous = touches.toMutableMap()
        avgDx /= count
        avgDy /= count
        cx /= count
        cy /= count
        totalMoved += hypot(avgDx, avgDy)

        if (maxPointers >= 3) {
            multiDx += avgDx * toReference
            multiDy += avgDy * toReference
            if (switcherOpen) {
                switcherAcc += avgDx * toReference
                while (switcherAcc >= SWITCHER_STEP_PX) {
                    fire(Protocol.gesture("switcher_next"))
                    switcherAcc -= SWITCHER_STEP_PX
                }
                while (switcherAcc <= -SWITCHER_STEP_PX) {
                    fire(Protocol.gesture("switcher_previous"))
                    switcherAcc += SWITCHER_STEP_PX
                }
            } else if (!swiped) {
                if (abs(multiDy) >= SWIPE_PX && abs(multiDy) > abs(multiDx)) {
                    fire(Protocol.gesture(if (multiDy < 0) "task_view" else "show_desktop"))
                    swiped = true
                } else if (abs(multiDx) >= SWIPE_PX) {
                    if (maxPointers >= 4) {
                        fire(Protocol.gesture(if (multiDx < 0) "desktop_next" else "desktop_previous"))
                        swiped = true
                    } else {
                        fire(Protocol.gesture(if (multiDx > 0) "switcher_next" else "switcher_previous"))
                        switcherOpen = true
                        switcherAcc = 0.0
                    }
                }
            }
            onTouch?.invoke(cx to cy)
            return
        }

        if (count == 2) {
            val spread = touches.values.sumOf { hypot(it.first - cx, it.second - cy) } / 2 * toReference
            if (spreadStart < 0) {
                spreadStart = spread
                lastSpread = spread
            }
            twoMoved += hypot(avgDx, avgDy) * toReference
            if (!twoDecided) {
                if (abs(spread - spreadStart) > SLOP * toReference * 1.5) {
                    pinching = true
                    twoDecided = true
                } else if (twoMoved > SLOP * toReference) {
                    twoDecided = true
                }
            }
            if (pinching) {
                zoomAcc += spread - lastSpread
                lastSpread = spread
                while (zoomAcc >= ZOOM_STEP_PX) {
                    fire(Protocol.gesture("zoom_in"))
                    zoomAcc -= ZOOM_STEP_PX
                }
                while (zoomAcc <= -ZOOM_STEP_PX) {
                    fire(Protocol.gesture("zoom_out"))
                    zoomAcc += ZOOM_STEP_PX
                }
                onTouch?.invoke(cx to cy)
                return
            }
            lastSpread = spread
            if (!twoDecided) {
                onTouch?.invoke(cx to cy)
                return
            }
        }

        scrollX += avgDx * toReference
        scrollY += avgDy * toReference
        if (abs(scrollX) >= 18 || abs(scrollY) >= 18) {
            fire(Protocol.scroll(-(scrollX / 48.0), -(scrollY / 36.0)))
            scrollX = 0.0
            scrollY = 0.0
        }
        onTouch?.invoke(cx to cy)
    }

    fun up(uid: Int, @Suppress("UNUSED_PARAMETER") x: Double, @Suppress("UNUSED_PARAMETER") y: Double) {
        touches.remove(uid)
        previous.remove(uid)
        onTouch?.invoke(if (touches.isEmpty()) null else touches.values.first())
        if (touches.isNotEmpty()) return

        if (switcherOpen) fire(Protocol.gesture("switcher_done"))
        val elapsed = now() - downTime
        if (drag) {
            fire(Protocol.button("left", "up"))
            drag = false
            onDrag?.invoke(false)
            lastTapTime = 0.0
        } else if (elapsed <= TAP_TIMEOUT && totalMoved <= SLOP * 1.5) {
            when {
                maxPointers == 1 -> {
                    lastTapTime = now()
                    fire(Protocol.button("left", "click"))
                }
                maxPointers == 2 -> {
                    lastTapTime = 0.0
                    fire(Protocol.button("right", "click"))
                }
                maxPointers == 3 -> {
                    lastTapTime = 0.0
                    fire(Protocol.gesture("search"))
                }
                maxPointers >= 4 -> {
                    lastTapTime = 0.0
                    fire(Protocol.gesture("notifications"))
                }
            }
        } else {
            lastTapTime = 0.0
        }
    }
}
