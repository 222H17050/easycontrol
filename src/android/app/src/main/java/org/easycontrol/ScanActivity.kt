package org.easycontrol

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.Camera
import android.os.Bundle
import android.view.Gravity
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import com.google.zxing.BinaryBitmap
import com.google.zxing.NotFoundException
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader

/** Cámara + ZXing: devuelve el contenido del QR al Activity que lo abrió. */
class ScanActivity : Activity(), SurfaceHolder.Callback, Camera.PreviewCallback {
    private var camera: Camera? = null
    private var surfaceHolder: SurfaceHolder? = null
    private var permissionGranted = false
    @Volatile private var decoding = false
    private val reader = QRCodeReader()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val frame = FrameLayout(this)
        val preview = SurfaceView(this)
        preview.holder.addCallback(this)
        frame.addView(preview, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        TextView(this).apply {
            text = "Apunta la cámara al QR del PC"
            gravity = Gravity.CENTER
            textSize = 18f
            setBackgroundColor(0x99000000.toInt())
            setTextColor(0xFFFFFFFF.toInt())
            setPadding(16, 16, 16, 16)
        }.also { label ->
            frame.addView(
                label,
                FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.TOP,
                ),
            )
        }
        setContentView(frame)

        if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            permissionGranted = true
        } else {
            requestPermissions(arrayOf(Manifest.permission.CAMERA), 1)
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 1 && grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
            permissionGranted = true
            startCamera()
        } else {
            Toast.makeText(this, "Se necesita permiso de cámara", Toast.LENGTH_LONG).show()
            finish()
        }
    }

    override fun surfaceCreated(holder: SurfaceHolder) {
        surfaceHolder = holder
        startCamera()
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) = Unit

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        releaseCamera()
        surfaceHolder = null
    }

    private fun startCamera() {
        if (!permissionGranted || camera != null || surfaceHolder == null) return
        try {
            val cam = Camera.open()
            cam.setDisplayOrientation(90)
            val params = cam.parameters
            val sizes = params.supportedPreviewSizes
            val size = sizes.firstOrNull { it.width <= 1280 && it.height <= 720 } ?: sizes.firstOrNull()
            if (size != null) params.setPreviewSize(size.width, size.height)
            if (Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE in params.supportedFocusModes) {
                params.focusMode = Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE
            }
            cam.parameters = params
            cam.setPreviewDisplay(surfaceHolder)
            cam.setPreviewCallback(this)
            cam.startPreview()
            camera = cam
        } catch (exc: Exception) {
            Toast.makeText(this, "No se pudo abrir la cámara: ${exc.message}", Toast.LENGTH_LONG).show()
            finish()
        }
    }

    override fun onPreviewFrame(data: ByteArray?, camera: Camera?) {
        if (decoding || data == null || camera == null) return
        val size = try {
            camera.parameters.previewSize
        } catch (_: Exception) {
            return
        }
        decoding = true
        val width = size.width
        val height = size.height
        Thread {
            try {
                val source = PlanarYUVLuminanceSource(data, width, height, 0, 0, width, height, false)
                val result = reader.decode(BinaryBitmap(HybridBinarizer(source)))
                val text = result.text
                runOnUiThread {
                    setResult(RESULT_OK, Intent().putExtra("qr", text))
                    finish()
                }
            } catch (_: NotFoundException) {
                Unit // seguir buscando en el siguiente fotograma
            } catch (_: Exception) {
                Unit
            } finally {
                decoding = false
            }
        }.start()
    }

    private fun releaseCamera() {
        camera?.setPreviewCallback(null)
        try {
            camera?.stopPreview()
        } catch (_: Exception) {
            Unit
        }
        try {
            camera?.release()
        } catch (_: Exception) {
            Unit
        }
        camera = null
    }

    override fun onResume() {
        super.onResume()
        startCamera()
    }

    override fun onPause() {
        releaseCamera()
        super.onPause()
    }
}
