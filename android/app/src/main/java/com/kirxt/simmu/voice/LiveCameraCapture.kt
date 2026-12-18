package com.kirxt.simmu.voice

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.ImageFormat
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import androidx.core.content.ContextCompat
import java.io.ByteArrayOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.min

/**
 * Ephemeral, RAM-only Camera2 capture for Simmu Live vision.
 * - Captures compact JPEG frames strictly in memory (never writes to disk, gallery, or cloud storage)
 * - Immediately closes the camera after a single look so hardware & Android indicator turn off cleanly
 */
object LiveCameraCapture {

    fun captureSingleFrameJpeg(context: Context, useFrontCamera: Boolean = false): ByteArray? {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            return null
        }
        val manager = context.getSystemService(Context.CAMERA_SERVICE) as? CameraManager ?: return null
        val targetFacing = if (useFrontCamera) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK
        val cameraId = manager.cameraIdList.firstOrNull { id ->
            manager.getCameraCharacteristics(id).get(CameraCharacteristics.LENS_FACING) == targetFacing
        } ?: manager.cameraIdList.firstOrNull() ?: return null

        val thread = HandlerThread("SimmuEphemeralCam").apply { start() }
        val handler = Handler(thread.looper)
        val latch = CountDownLatch(1)
        var resultBytes: ByteArray? = null
        var cameraDevice: CameraDevice? = null
        var captureSession: CameraCaptureSession? = null
        val reader = ImageReader.newInstance(640, 480, ImageFormat.JPEG, 2)

        try {
            reader.setOnImageAvailableListener({ r ->
                val image = r.acquireLatestImage() ?: return@setOnImageAvailableListener
                try {
                    val buf = image.planes[0].buffer
                    val raw = ByteArray(buf.remaining())
                    buf.get(raw)
                    resultBytes = compressToCompactJpeg(raw)
                } catch (_: Exception) {
                } finally {
                    image.close()
                    latch.countDown()
                }
            }, handler)

            val openLatch = CountDownLatch(1)
            manager.openCamera(cameraId, object : CameraDevice.StateCallback() {
                override fun onOpened(camera: CameraDevice) {
                    cameraDevice = camera
                    openLatch.countDown()
                }
                override fun onDisconnected(camera: CameraDevice) {
                    camera.close()
                    openLatch.countDown()
                    latch.countDown()
                }
                override fun onError(camera: CameraDevice, error: Int) {
                    camera.close()
                    openLatch.countDown()
                    latch.countDown()
                }
            }, handler)

            if (!openLatch.await(3, TimeUnit.SECONDS)) return null
            val cam = cameraDevice ?: return null

            val sessionLatch = CountDownLatch(1)
            @Suppress("DEPRECATION")
            cam.createCaptureSession(listOf(reader.surface), object : CameraCaptureSession.StateCallback() {
                override fun onConfigured(session: CameraCaptureSession) {
                    captureSession = session
                    sessionLatch.countDown()
                }
                override fun onConfigureFailed(session: CameraCaptureSession) {
                    sessionLatch.countDown()
                    latch.countDown()
                }
            }, handler)

            if (!sessionLatch.await(3, TimeUnit.SECONDS)) return null
            val session = captureSession ?: return null

            val req = cam.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE).apply {
                addTarget(reader.surface)
                set(CaptureRequest.CONTROL_AF_MODE, CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)
                set(CaptureRequest.CONTROL_AE_MODE, CaptureRequest.CONTROL_AE_MODE_ON)
                set(CaptureRequest.JPEG_QUALITY, 72.toByte())
            }
            session.capture(req.build(), null, handler)
            latch.await(4, TimeUnit.SECONDS)
            return resultBytes
        } catch (_: Exception) {
            return null
        } finally {
            runCatching { captureSession?.close() }
            runCatching { cameraDevice?.close() }
            runCatching { reader.close() }
            runCatching { thread.quitSafely() }
        }
    }

    private fun compressToCompactJpeg(rawJpeg: ByteArray): ByteArray {
        val bmp = BitmapFactory.decodeByteArray(rawJpeg, 0, rawJpeg.size) ?: return rawJpeg
        return try {
            val maxDim = 640
            val scale = min(1f, maxDim.toFloat() / maxOf(bmp.width, bmp.height).toFloat())
            val outBmp = if (scale < 0.99f) {
                Bitmap.createScaledBitmap(bmp, (bmp.width * scale).toInt(), (bmp.height * scale).toInt(), true)
            } else bmp
            val baos = ByteArrayOutputStream()
            outBmp.compress(Bitmap.CompressFormat.JPEG, 70, baos)
            if (outBmp !== bmp) outBmp.recycle()
            baos.toByteArray()
        } finally {
            bmp.recycle()
        }
    }
}
