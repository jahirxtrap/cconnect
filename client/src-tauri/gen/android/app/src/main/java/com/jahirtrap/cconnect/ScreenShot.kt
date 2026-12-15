package com.jahirtrap.cconnect

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.Base64
import android.util.DisplayMetrics
import android.view.Display
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.activity.ComponentActivity
import androidx.activity.result.ActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import java.io.ByteArrayOutputStream
import org.json.JSONObject

class ScreenShot(
  private val activity: ComponentActivity,
  private val bubble: Boolean,
  private val content: () -> WebView?,
) {
  companion object {
    @Volatile var asking: ScreenShot? = null
  }

  private var label = ""

  @JavascriptInterface
  fun capture(label: String) = activity.runOnUiThread {
    this.label = label
    asking = this
    val veil = Intent(activity, ScreenShotActivity::class.java)
      .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION)
    runCatching { activity.startActivity(veil) }.onFailure { failed() }
  }

  fun answered(veil: Activity, result: ActivityResult) {
    val data = result.data
    if (result.resultCode != Activity.RESULT_OK || data == null) {
      comeBack(veil)
      deliver("null")
      return
    }
    ScreenShotService.request = ScreenShotService.Request(label, result.resultCode, data, ::stepAside) { png ->
      comeBack(veil)
      if (png == null) failed() else deliver(JSONObject().put("data", Base64.encodeToString(png, Base64.NO_WRAP)).toString())
    }
    runCatching { veil.startForegroundService(Intent(veil, ScreenShotService::class.java)) }.onFailure {
      comeBack(veil)
      failed()
    }
  }

  private fun comeBack(veil: Activity) {
    if (bubble) Bubble.expand(activity)
    else veil.startActivity(Intent(activity, activity.javaClass).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    veil.finish()
  }

  fun failed() = deliver(JSONObject().toString())

  private fun stepAside(aside: () -> Unit) {
    if (!activity.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) {
      aside()
      return
    }
    activity.lifecycle.addObserver(object : DefaultLifecycleObserver {
      override fun onStop(owner: LifecycleOwner) {
        owner.lifecycle.removeObserver(this)
        aside()
      }
    })
    activity.moveTaskToBack(true)
  }

  private fun deliver(shot: String) {
    activity.runOnUiThread {
      content()?.evaluateJavascript("window.__cconnectScreen && window.__cconnectScreen($shot)", null)
    }
  }
}

class ScreenShotActivity : ComponentActivity() {
  private val consent = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
    ScreenShot.asking?.answered(this, result) ?: finish()
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    if (savedInstanceState != null) return
    val manager = getSystemService(MediaProjectionManager::class.java)
    val request = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
      manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
    } else {
      manager.createScreenCaptureIntent()
    }
    runCatching { consent.launch(request) }.onFailure {
      ScreenShot.asking?.failed()
      finish()
    }
  }
}

class ScreenShotService : Service() {
  class Request(
    val label: String,
    val code: Int,
    val data: Intent,
    val stepAside: (() -> Unit) -> Unit,
    val done: (ByteArray?) -> Unit,
  )

  companion object {
    private const val CHANNEL_ID = "screenshot"
    private const val NOTIFICATION_ID = 0x0C5C
    private const val SETTLE_MS = 300L
    private const val STILL_MS = 200L
    private const val MOVING_LIMIT_MS = 1500L
    private const val LIMIT_MS = 5000L
    private const val FRAMES = 3
    private const val ALPHA_BYTE = 3
    private const val PNG_QUALITY = 100

    @Volatile var request: Request? = null
  }

  private val handler = Handler(Looper.getMainLooper())
  private var current: Request? = null
  private var projection: MediaProjection? = null

  override fun onBind(intent: Intent?): IBinder? = null

  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    val asked = request
    request = null
    if (asked == null) {
      stopSelf()
      return START_NOT_STICKY
    }
    current = asked
    runCatching {
      foreground(asked.label)
      val granted = checkNotNull(getSystemService(MediaProjectionManager::class.java).getMediaProjection(asked.code, asked.data))
      projection = granted
      granted.registerCallback(object : MediaProjection.Callback() {
        override fun onStop() = end(null)
      }, handler)
      handler.postDelayed({ end(null) }, LIMIT_MS)
      asked.stepAside { handler.postDelayed({ runCatching { shoot(granted) }.onFailure { end(null) } }, SETTLE_MS) }
    }.onFailure { end(null) }
    return START_NOT_STICKY
  }

  private fun foreground(label: String) {
    val manager = getSystemService(NotificationManager::class.java)
    manager.createNotificationChannel(NotificationChannel(CHANNEL_ID, label, NotificationManager.IMPORTANCE_LOW))
    val notification = Notification.Builder(this, CHANNEL_ID).setContentTitle(label).setSmallIcon(R.drawable.ic_notification).build()
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
      startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
    } else {
      startForeground(NOTIFICATION_ID, notification)
    }
  }

  private fun shoot(projection: MediaProjection) {
    val screen = DisplayMetrics()
    @Suppress("DEPRECATION")
    getSystemService(DisplayManager::class.java).getDisplay(Display.DEFAULT_DISPLAY).getRealMetrics(screen)
    val (width, height) = screen.widthPixels to screen.heightPixels
    val reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, FRAMES)
    val mirror = projection.createVirtualDisplay(
      CHANNEL_ID, width, height, screen.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.surface, null, handler,
    )
    var latest: Image? = null
    val take = Runnable {
      val png = latest?.use { image -> runCatching { encode(image, width, height) }.getOrNull() }
      mirror?.release()
      reader.close()
      end(png)
    }
    reader.setOnImageAvailableListener({ source ->
      val image = source.acquireLatestImage() ?: return@setOnImageAvailableListener
      if (blank(image)) {
        image.close()
        mirror?.surface = null
        mirror?.surface = source.surface
        return@setOnImageAvailableListener
      }
      latest?.close()
      latest = image
      handler.removeCallbacks(take)
      handler.postDelayed(take, STILL_MS)
    }, handler)
    handler.postDelayed({
      handler.removeCallbacks(take)
      take.run()
    }, MOVING_LIMIT_MS)
  }

  private fun blank(image: Image): Boolean = image.planes[0].buffer.get(ALPHA_BYTE) == 0.toByte()

  private fun encode(image: Image, width: Int, height: Int): ByteArray {
    val plane = image.planes[0]
    val padded = Bitmap.createBitmap(plane.rowStride / plane.pixelStride, height, Bitmap.Config.ARGB_8888)
    padded.copyPixelsFromBuffer(plane.buffer)
    val out = ByteArrayOutputStream()
    Bitmap.createBitmap(padded, 0, 0, width, height).compress(Bitmap.CompressFormat.PNG, PNG_QUALITY, out)
    return out.toByteArray()
  }

  private fun end(png: ByteArray?) {
    val asked = current ?: return
    current = null
    handler.removeCallbacksAndMessages(null)
    asked.done(png)
    projection?.stop()
    projection = null
    stopForeground(STOP_FOREGROUND_REMOVE)
    stopSelf()
  }
}
