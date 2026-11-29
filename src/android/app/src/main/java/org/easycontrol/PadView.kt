package org.easycontrol

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.os.SystemClock
import android.util.AttributeSet
import android.view.MotionEvent
import android.view.View

/** Superficie multitouch: traduce MotionEvent a la máquina de gestos pura. */
class PadView @JvmOverloads constructor(context: Context, attrs: AttributeSet? = null) : View(context, attrs) {
    var engine: Gestures? = null

    /** Evita que el toque que muestra el panel se cuele en el pad. */
    var ignoreUntil = 0L

    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    private var dotX = 0f
    private var dotY = 0f
    private var showDot = false

    fun onPoint(point: Pair<Double, Double>?) {
        if (point == null) {
            showDot = false
        } else {
            dotX = point.first.toFloat()
            dotY = point.second.toFloat()
            showDot = true
        }
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        if (!showDot) return
        paint.color = Color.argb(115, 64, 140, 242)
        canvas.drawCircle(dotX, dotY, 16f, paint)
        paint.color = Color.argb(230, 64, 140, 242)
        canvas.drawCircle(dotX, dotY, 5f, paint)
    }

    override fun onTouchEvent(event: MotionEvent): Boolean {
        if (SystemClock.uptimeMillis() < ignoreUntil) return false
        val engine = engine ?: return false
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> engine.down(event.getPointerId(0), event.getX(0).toDouble(), event.getY(0).toDouble())
            MotionEvent.ACTION_POINTER_DOWN -> {
                val index = event.actionIndex
                engine.down(event.getPointerId(index), event.getX(index).toDouble(), event.getY(index).toDouble())
            }
            MotionEvent.ACTION_MOVE -> {
                for (index in 0 until event.pointerCount) {
                    engine.move(event.getPointerId(index), event.getX(index).toDouble(), event.getY(index).toDouble())
                }
            }
            MotionEvent.ACTION_POINTER_UP -> {
                val lifted = event.actionIndex
                engine.up(event.getPointerId(lifted), event.getX(lifted).toDouble(), event.getY(lifted).toDouble())
                for (index in 0 until event.pointerCount) {
                    if (index == lifted) continue
                    engine.move(event.getPointerId(index), event.getX(index).toDouble(), event.getY(index).toDouble())
                }
            }
            MotionEvent.ACTION_UP -> engine.up(event.getPointerId(0), event.getX(0).toDouble(), event.getY(0).toDouble())
            MotionEvent.ACTION_CANCEL -> {
                for (index in 0 until event.pointerCount) {
                    engine.up(event.getPointerId(index), event.getX(index).toDouble(), event.getY(index).toDouble())
                }
            }
        }
        invalidate()
        return true
    }
}
