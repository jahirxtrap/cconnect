package com.jahirtrap.cconnect

import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Message
import android.provider.Settings
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.view.Window
import android.view.WindowManager
import android.webkit.ConsoleMessage
import android.webkit.GeolocationPermissions
import android.webkit.JavascriptInterface
import android.webkit.JsPromptResult
import android.webkit.JsResult
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.activity.ComponentDialog
import androidx.activity.OnBackPressedCallback
import androidx.activity.addCallback
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.core.view.doOnAttach

private const val READY_LIMIT_MS = 4000L
private const val FREE_TURN_WIDTH_DP = 600
private const val WHOLE = ViewGroup.LayoutParams.MATCH_PARENT

class FullscreenBridge {
  @Volatile internal var upright = false

  @Volatile internal var turned = false

  @Volatile internal var covered = false

  @Volatile internal var settled: ((Boolean, Boolean) -> Unit)? = null

  @JavascriptInterface
  fun shape(upright: Boolean) {
    this.upright = upright
  }

  @JavascriptInterface
  fun turned(): Boolean = turned

  @JavascriptInterface
  fun settled(full: Boolean, wide: Boolean) {
    settled?.invoke(full, wide)
  }
}

class Fullscreen(
  private val activity: ComponentActivity,
  private val page: WebView,
  private val inner: WebChromeClient,
  private val bridge: FullscreenBridge,
) : WebChromeClient() {
  private val decor get() = activity.window.decorView as ViewGroup
  private var shown: View? = null
  private var stage: ComponentDialog? = null
  private var callback: CustomViewCallback? = null
  private var orientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
  private var present: Runnable? = null

  private val wide get() = decor.width > decor.height

  private val autoRotate: Boolean
    get() = Settings.System.getInt(activity.contentResolver, Settings.System.ACCELEROMETER_ROTATION, 0) == 1

  private val turnable: Boolean
    get() = !activity.isInMultiWindowMode &&
      (Build.VERSION.SDK_INT < Build.VERSION_CODES.BAKLAVA || activity.resources.configuration.smallestScreenWidthDp < FREE_TURN_WIDTH_DP)

  private val back = object : OnBackPressedCallback(false) {
    override fun handleOnBackPressed() = onHideCustomView()
  }

  init {
    activity.onBackPressedDispatcher.addCallback(activity, back)
  }

  private fun still(window: Window): () -> Unit {
    val held = ViewTreeObserver.OnPreDrawListener { false }
    window.decorView.viewTreeObserver.addOnPreDrawListener(held)
    return { window.decorView.viewTreeObserver.removeOnPreDrawListener(held) }
  }

  private fun whenDrawn(full: Boolean, wide: Boolean, show: () -> Unit) {
    val shown = object : Runnable {
      override fun run() {
        if (present !== this) return
        present = null
        bridge.settled = null
        decor.removeCallbacks(this)
        show()
      }
    }
    present = shown
    decor.postDelayed(shown, READY_LIMIT_MS)
    bridge.settled = { isFull, isWide ->
      if (isFull == full && isWide == wide) {
        activity.runOnUiThread {
          page.postVisualStateCallback(
            0,
            object : WebView.VisualStateCallback() {
              override fun onComplete(requestId: Long) = shown.run()
            },
          )
        }
      }
    }
  }

  private fun barsOf(window: Window) = WindowCompat.getInsetsController(window, window.decorView)

  private fun hideBars(window: Window) = barsOf(window).run {
    systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
    hide(WindowInsetsCompat.Type.systemBars())
  }

  private fun stageOf(view: View) = ComponentDialog(activity, android.R.style.Theme_Black_NoTitleBar_Fullscreen).apply {
    val window = window ?: return@apply
    WindowCompat.setDecorFitsSystemWindows(window, false)
    window.setWindowAnimations(0)
    window.attributes = window.attributes.apply {
      layoutInDisplayCutoutMode = when {
        Build.VERSION.SDK_INT >= Build.VERSION_CODES.R -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
        else -> WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
      }
    }
    val seat = FrameLayout(activity)
    seat.doOnAttach {
      if (shown !== view) return@doOnAttach
      decor.removeView(view)
      seat.addView(view, WHOLE, WHOLE)
    }
    setContentView(seat)
    onBackPressedDispatcher.addCallback(this) { onHideCustomView() }
    hideBars(window)
  }

  override fun onShowCustomView(view: View, callback: CustomViewCallback) {
    if (shown != null) {
      callback.onCustomViewHidden()
      return
    }
    present?.run()
    shown = view
    this.callback = callback
    bridge.turned = !autoRotate && !bridge.upright && !wide && turnable
    bridge.covered = true
    if (bridge.turned) {
      decor.addView(view, decor.height, decor.width)
      val free = still(activity.window)
      orientation = activity.requestedOrientation
      activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
      stage = stageOf(view).apply { show() }
      whenDrawn(full = true, wide = true, free)
    } else {
      decor.addView(view, WHOLE, WHOLE)
      hideBars(activity.window)
      back.isEnabled = true
    }
  }

  override fun onHideCustomView() {
    val view = shown ?: return
    val stage = stage
    present?.run()
    this.stage = null
    shown = null
    bridge.upright = false
    back.isEnabled = false
    stage?.window?.let(::still)
    if (stage != null) activity.requestedOrientation = orientation
    callback?.onCustomViewHidden()
    callback = null
    decor.removeView(view)
    if (stage == null) barsOf(activity.window).show(WindowInsetsCompat.Type.systemBars())
    whenDrawn(full = false, wide = stage == null && wide) {
      stage?.dismiss()
      bridge.covered = false
      ViewCompat.requestApplyInsets(decor)
    }
  }

  override fun onPermissionRequest(request: PermissionRequest) = inner.onPermissionRequest(request)

  override fun onPermissionRequestCanceled(request: PermissionRequest) = inner.onPermissionRequestCanceled(request)

  override fun onJsAlert(view: WebView, url: String, message: String, result: JsResult) =
    inner.onJsAlert(view, url, message, result)

  override fun onJsConfirm(view: WebView, url: String, message: String, result: JsResult) =
    inner.onJsConfirm(view, url, message, result)

  override fun onJsPrompt(view: WebView, url: String, message: String, defaultValue: String?, result: JsPromptResult) =
    inner.onJsPrompt(view, url, message, defaultValue, result)

  override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) =
    inner.onGeolocationPermissionsShowPrompt(origin, callback)

  override fun onShowFileChooser(
    webView: WebView,
    filePathCallback: ValueCallback<Array<Uri>>,
    fileChooserParams: FileChooserParams,
  ) = inner.onShowFileChooser(webView, filePathCallback, fileChooserParams)

  override fun onConsoleMessage(consoleMessage: ConsoleMessage) = inner.onConsoleMessage(consoleMessage)

  override fun onReceivedTitle(view: WebView, title: String) = inner.onReceivedTitle(view, title)

  override fun onReceivedIcon(view: WebView, icon: Bitmap) = inner.onReceivedIcon(view, icon)

  override fun getDefaultVideoPoster(): Bitmap? = inner.defaultVideoPoster

  override fun onProgressChanged(view: WebView, newProgress: Int) = inner.onProgressChanged(view, newProgress)

  override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message) =
    inner.onCreateWindow(view, isDialog, isUserGesture, resultMsg)

  override fun onCloseWindow(window: WebView) = inner.onCloseWindow(window)
}
