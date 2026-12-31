package com.jahirtrap.cconnect

import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Message
import android.provider.Settings
import android.view.KeyEvent
import android.view.Surface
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
private val UPRIGHT_TURNS = setOf(Surface.ROTATION_0, Surface.ROTATION_180)

internal fun WebView.stepBack() = evaluateJavascript("window.__cconnectBack()", null)

class FullscreenBridge {
  @Volatile internal var upright = false

  @Volatile internal var turned = false

  @Volatile internal var covered = false

  @Volatile internal var entered = false

  @Volatile internal var settled: ((Boolean, Boolean) -> Unit)? = null

  @Volatile internal var willTurn: () -> Boolean = { false }

  @Volatile internal var immersed: (Boolean) -> Unit = {}

  @JavascriptInterface
  fun turns(upright: Boolean): Boolean {
    this.upright = upright
    return willTurn()
  }

  @JavascriptInterface
  fun immerse(full: Boolean) {
    upright = false
    immersed(full)
  }

  @JavascriptInterface
  fun turned(): Boolean = turned

  @JavascriptInterface
  fun settled(full: Boolean, wide: Boolean) {
    entered = full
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
  private var seat: Seat? = null
  private var stage: ComponentDialog? = null
  private var callback: CustomViewCallback? = null
  private var orientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
  private var present: Runnable? = null

  private val wide get() = decor.width > decor.height

  private fun systemSetting(name: String) = Settings.System.getInt(activity.contentResolver, name, 0)

  private val autoRotate get() = systemSetting(Settings.System.ACCELEROMETER_ROTATION) == 1

  private val heldUpright get() = !autoRotate && systemSetting(Settings.System.USER_ROTATION) in UPRIGHT_TURNS

  private val turnable: Boolean
    get() = !activity.isInMultiWindowMode &&
      (Build.VERSION.SDK_INT < Build.VERSION_CODES.BAKLAVA || activity.resources.configuration.smallestScreenWidthDp < FREE_TURN_WIDTH_DP)

  private val back = object : OnBackPressedCallback(false) {
    override fun handleOnBackPressed() = stepBack()
  }

  init {
    activity.onBackPressedDispatcher.addCallback(activity, back)
    bridge.willTurn = { !autoRotate && !bridge.upright && !wide && turnable }
    bridge.immersed = { full ->
      activity.runOnUiThread { oncePainted { if (full) hideBars(activity.window) else showBars() } }
    }
  }

  private fun showBars() = barsOf(activity.window).show(WindowInsetsCompat.Type.systemBars())

  private fun stepBack() = if (bridge.entered) page.stepBack() else onHideCustomView()

  private inner class Seat : FrameLayout(activity) {
    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
      if (event.keyCode != KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(event)
      if (event.action == KeyEvent.ACTION_UP && !event.isCanceled) stepBack()
      return true
    }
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
        activity.runOnUiThread { oncePainted(shown::run) }
      }
    }
  }

  private fun oncePainted(then: () -> Unit) = page.postVisualStateCallback(
    0,
    object : WebView.VisualStateCallback() {
      override fun onComplete(requestId: Long) = then()
    },
  )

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
    val seat = Seat()
    seat.doOnAttach {
      if (shown !== view) return@doOnAttach
      decor.removeView(view)
      seat.addView(view, WHOLE, WHOLE)
    }
    setContentView(seat)
    onBackPressedDispatcher.addCallback(this) { stepBack() }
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
    bridge.turned = bridge.willTurn()
    bridge.covered = true
    if (bridge.turned) {
      decor.addView(view, decor.height, decor.width)
      val free = still(activity.window)
      orientation = activity.requestedOrientation
      activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
      stage = stageOf(view).apply { show() }
      whenDrawn(full = true, wide = true, free)
    } else {
      seat = Seat().also {
        it.addView(view, WHOLE, WHOLE)
        decor.addView(it, WHOLE, WHOLE)
      }
      hideBars(activity.window)
      back.isEnabled = true
    }
  }

  override fun onHideCustomView() {
    val view = shown ?: return
    val stage = stage
    val wide = wide
    present?.run()
    bridge.turned = stage != null && heldUpright
    this.stage = null
    shown = null
    bridge.upright = false
    back.isEnabled = false
    stage?.window?.let(::still)
    if (stage != null) activity.requestedOrientation = orientation
    callback?.onCustomViewHidden()
    callback = null
    decor.removeView(seat ?: view)
    seat = null
    if (stage == null) showBars()
    whenDrawn(full = false, wide = wide && !bridge.turned) {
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
