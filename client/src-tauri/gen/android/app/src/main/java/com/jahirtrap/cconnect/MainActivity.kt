package com.jahirtrap.cconnect

import android.Manifest
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.view.MotionEvent
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebView
import androidx.activity.BackEventCompat
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import android.view.View
import androidx.core.content.IntentCompat
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import java.io.File
import org.json.JSONArray
import org.json.JSONObject

private const val SHARE_CALL = "share"
private const val LINK_CALL = "link"
private const val OPEN_CALL = "open"
private const val RETURN_CALL = "return"
private const val NOTICE_CALL = "notice"
private const val SERVE_HOOK = "__cconnectServe"
private const val LINK_SCHEME = "cconnect"
private const val WEBVIEW_DATA = "app_webview"
private const val WEBVIEW_SEED = "variations_seed"

open class MainActivity : TauriActivity() {
  protected open val bubble = false

  companion object {
    @Volatile var alive = false
      private set

    @Volatile var present = false
      private set

    fun released() {
      if (!present) alive = false
    }
  }

  private lateinit var downloads: Downloads
  private val installer by lazy { Installer(this) { content } }
  private val dictation by lazy { Dictation(this) { content } }
  private val narrator = lazy { Speech(this) { content } }
  private var pendingSave: ((Uri?) -> Unit)? = null
  private var content: RustWebView? = null
  private var calls = emptyList<Pair<String, JSONArray>>()
  private var accent: Int? = null
  @Volatile private var safeArea: Insets = Insets.NONE
  @Volatile private var keyboard = 0

  private val backCallback = object : OnBackPressedCallback(false) {
    override fun handleOnBackStarted(backEvent: BackEventCompat) = pull(backEvent)

    override fun handleOnBackProgressed(backEvent: BackEventCompat) = pull(backEvent)

    override fun handleOnBackCancelled() {
      content?.evaluateJavascript("window.__cconnectBackPull(null)", null)
    }

    override fun handleOnBackPressed() {
      content?.stepBack()
    }

    private fun pull(event: BackEventCompat) {
      if (event.swipeEdge == BackEventCompat.EDGE_NONE) return
      content?.evaluateJavascript("window.__cconnectBackPull(${event.progress}, ${event.swipeEdge})", null)
    }
  }

  private val googleConsent: ActivityResultLauncher<IntentSenderRequest> =
    registerForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { result ->
      googleAuth.onConsent(result.data)
    }

  private val googleAuth by lazy { GoogleAuth(this, { content }, { googleConsent }) }

  private val link by lazy { BackgroundLink(this) { content } }

  private val pdfPages by lazy { PdfPages(this) { content } }

  private val pdfScreen by lazy { PdfScreen(this) { content } }

  private val fullscreen = FullscreenBridge()

  private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

  private var pendingFiles: ValueCallback<Array<Uri>>? = null

  private val pageFiles = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
    pendingFiles?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data))
    pendingFiles = null
  }

  private val browser by lazy {
    Browser(
      this,
      { content },
      { intent, callback ->
        pendingFiles?.onReceiveValue(null)
        pendingFiles = callback
        runCatching { pageFiles.launch(intent) }.onFailure {
          pendingFiles = null
          callback.onReceiveValue(null)
        }
      },
      { name, input, total -> downloads.receive(name, input, total) },
    )
  }

  private val screenShot by lazy { ScreenShot(this, bubble) { content } }

  private val server: (Boolean) -> Unit = { serving ->
    content?.post { content?.evaluateJavascript("window.$SERVE_HOOK && window.$SERVE_HOOK($serving)", null) }
  }

  private val createDocument = registerForActivityResult(object : ActivityResultContracts.CreateDocument("*/*") {
    override fun createIntent(context: Context, input: String): Intent = super.createIntent(context, input).setType(mimeOf(input))
  }) { uri: Uri? -> picked(uri) }

  private val openFolder = registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri: Uri? -> picked(uri) }

  private fun picked(uri: Uri?) {
    val write = pendingSave ?: return
    pendingSave = null
    write(uri)
  }

  private fun <T> pick(picker: ActivityResultLauncher<T>, input: T, write: (Uri?) -> Unit) {
    pendingSave?.invoke(null)
    pendingSave = write
    picker.launch(input)
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    if (!bubble) dropWebViewExperiments()
    Certificates.register()
    enableEdgeToEdge()
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) window.isNavigationBarContrastEnforced = false
    downloads = Downloads(
      this,
      { content },
      { filename, write -> pick(createDocument, filename, write) },
      { write -> pick(openFolder, null, write) },
    )
    super.onCreate(savedInstanceState)
    onBackPressedDispatcher.addCallback(this, backCallback)
    trackWindowInsets()
    if (bubble) {
      Bubble.server = server
      return
    }
    alive = true
    present = true
    Bubble.serve(false)
    Bubble.offerShare(this, Bubble.shown(this))
    Bubble.listener = { shown ->
      content?.post { content?.evaluateJavascript("window.__cconnectBubble && window.__cconnectBubble($shown)", null) }
    }
    askNotifications()
    installer.prune()
    val relaunched = (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0
    if (savedInstanceState == null && !relaunched) {
      takeShare(intent)
      takeReveal(intent)
      takeNotice(intent)
    }
  }

  override fun onNewIntent(intent: Intent) {
    super.onNewIntent(intent)
    setIntent(intent)
    takeNotice(intent)
    takeReturn(intent)
    takeReveal(intent)
    takeShare(intent)
  }

  private fun takeNotice(intent: Intent) {
    val notice = runCatching { JSONObject(intent.getStringExtra(EXTRA_NOTICE).orEmpty()) }.getOrNull() ?: return
    val proof = IntentCompat.getParcelableExtra(intent, EXTRA_PROOF, PendingIntent::class.java)
    intent.removeExtra(EXTRA_NOTICE)
    if (proof == Notices.proof(this)) call(NOTICE_CALL, notice)
  }

  private fun takeReveal(intent: Intent) {
    if (!intent.getBooleanExtra(REVEAL_EXTRA, false)) return
    intent.removeExtra(REVEAL_EXTRA)
    NowPlaying.reveal()
  }

  private fun dropWebViewExperiments() {
    File(dataDir, WEBVIEW_DATA).listFiles { file -> file.name.startsWith(WEBVIEW_SEED) }?.forEach(File::delete)
  }

  private fun askNotifications() {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
    if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
    notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
  }

  private fun takeShare(intent: Intent?) {
    val link = intent?.takeIf { it.action == Intent.ACTION_VIEW }?.data?.takeIf { it.scheme == LINK_SCHEME }
    if (link != null) {
      call(LINK_CALL, link.toString())
      return
    }
    val shared = intent?.let { PastedContent.shared(this, it) } ?: return
    call(SHARE_CALL, shared, intent.action == Intent.ACTION_VIEW)
  }

  private fun takeReturn(intent: Intent) {
    val tab = intent.getStringExtra(Bubble.RETURN_TAB) ?: return
    intent.removeExtra(Bubble.RETURN_TAB)
    if (tab.isNotEmpty()) call(RETURN_CALL, tab)
  }

  protected fun receive(shared: String) = call(SHARE_CALL, shared, false)

  protected fun reveal(chat: String) = call(OPEN_CALL, chat)

  private fun call(name: String, vararg values: Any) {
    calls += name to JSONArray(values)
    content?.evaluateJavascript("window.__cconnectCalls && window.__cconnectCalls()", null)
  }

  private fun listenToPage(webView: WebView) {
    if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) return
    WebViewCompat.addWebMessageListener(webView, "AndroidCalls", setOf("*")) { _, message, _, mainFrame, reply ->
      val name = message.data
      if (!mainFrame || name == null) return@addWebMessageListener
      val (asked, rest) = calls.partition { it.first == name }
      if (asked.isEmpty()) return@addWebMessageListener
      calls = rest
      reply.postMessage(JSONArray(listOf(name, JSONArray(asked.map { it.second }))).toString())
    }
    WebViewCompat.addWebMessageListener(webView, "AndroidNotices", setOf("*")) { _, message, _, mainFrame, _ ->
      val notice = message.data
      if (mainFrame && notice != null) link.raise(JSONObject(notice))
    }
  }

  private fun trackWindowInsets() {
    val root = findViewById<View>(android.R.id.content)
    ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets ->
      keyboard = insets.getInsets(WindowInsetsCompat.Type.ime()).bottom
      val bars = Insets.max(
        insets.getInsetsIgnoringVisibility(WindowInsetsCompat.Type.systemBars()),
        insets.getInsets(WindowInsetsCompat.Type.displayCutout()),
      )
      safeArea = Insets.of(bars.left, bars.top, bars.right, (bars.bottom - keyboard).coerceAtLeast(0))
      if (!fullscreen.covered) content?.evaluateJavascript("window.__cconnectInsets && window.__cconnectInsets(${safeAreaJson()})", null)
      WindowInsetsCompat.Builder(insets)
        .setInsets(WindowInsetsCompat.Type.ime(), Insets.NONE)
        .build()
    }
  }

  private fun safeAreaJson(): String {
    val density = resources.displayMetrics.density
    return JSONObject()
      .put("top", safeArea.top / density)
      .put("bottom", safeArea.bottom / density)
      .put("left", safeArea.left / density)
      .put("right", safeArea.right / density)
      .put("keyboard", keyboard / density)
      .put("focused", hasWindowFocus())
      .toString()
  }

  inner class SafeAreaBridge {
    @JavascriptInterface
    fun get(): String = safeAreaJson()
  }

  inner class MediaBridge {
    @JavascriptInterface
    fun show(state: String) {
      val playing = playingOf(state) ?: return
      runOnUiThread {
        val view = content ?: return@runOnUiThread
        view.sounding.active = playing.playing && playing.video
        NowPlaying.show(applicationContext, view, playing) { event ->
          val action = event.optString("action")
          if (bubble && action == ACTION_REVEAL) Bubble.expand(this@MainActivity)
          if (action == ACTION_PLAY && playing.video) view.sounding.wake()
          view.evaluateJavascript("window.__cconnectMedia && window.__cconnectMedia($event)", null)
        }
      }
    }

    @JavascriptInterface
    fun clear() = runOnUiThread {
      val view = content ?: return@runOnUiThread
      view.sounding.active = false
      NowPlaying.clear(view)
    }
  }

  override fun onResume() {
    super.onResume()
    dismissUpdateNotice(this)
    if (!bubble) Bubble.resume(this)
    installer.resume()
    link.onForeground()
    browser.resume()
    content?.evaluateJavascript("window.__cconnectResume && window.__cconnectResume()", null)
  }

  override fun onPause() {
    super.onPause()
    link.onBackground()
    browser.pause()
  }

  override fun onWindowFocusChanged(hasFocus: Boolean) {
    super.onWindowFocusChanged(hasFocus)
    if (hasFocus) SelectionHandle.color = accent
  }

  override fun finishAfterTransition() {
    if (bubble || !moveTaskToBack(true)) super.finishAfterTransition()
  }

  override fun onDestroy() {
    link.closeAll()
    browser.closeAll()
    pdfPages.closeAll()
    pdfScreen.dismiss()
    if (narrator.isInitialized()) narrator.value.shutdown()
    if (!bubble) Bubble.listener = null
    if (bubble && Bubble.server === server) Bubble.server = null
    val kept = !bubble && isFinishing && Bubble.keeps(this)
    if (!kept && !isChangingConfigurations) content?.let(NowPlaying::clear)
    if (!bubble && isFinishing) {
      present = false
      if (kept) {
        Bubble.serve(true)
      } else {
        alive = false
        Bubble.dismiss(this)
      }
    }
    super.onDestroy()
    if ((bubble || kept) && !isChangingConfigurations) content?.destroy()
  }

  override fun dispatchTouchEvent(event: MotionEvent): Boolean =
    browser.dispatch(event) || pdfScreen.dispatch(event) || super.dispatchTouchEvent(event)

  override fun onWebViewHistoryChanged(webView: WebView) = Unit

  override fun onWebViewCreate(webView: WebView) {
    content = webView as RustWebView
    webView.post {
      val chrome = webView.webChromeClient
      if (chrome != null && chrome !is Fullscreen) webView.webChromeClient = Fullscreen(this, webView, chrome, fullscreen)
    }
    webView.addJavascriptInterface(fullscreen, "AndroidFullscreen")
    listenToPage(webView)
    webView.addJavascriptInterface(BackBridge(), "AndroidBack")
    webView.addJavascriptInterface(SystemBars(), "AndroidSystemBars")
    webView.addJavascriptInterface(SafeAreaBridge(), "AndroidInsets")
    webView.addJavascriptInterface(MediaBridge(), "AndroidMedia")
    webView.addJavascriptInterface(downloads, "AndroidDownloads")
    webView.addJavascriptInterface(Background(), "AndroidBackground")
    webView.addJavascriptInterface(CodeScanner(), "AndroidQrScan")
    webView.addJavascriptInterface(installer, "AndroidInstaller")
    webView.addJavascriptInterface(Voice(), "AndroidVoice")
    webView.addJavascriptInterface(Narrator(), "AndroidSpeech")
    webView.addJavascriptInterface(googleAuth, "AndroidGoogleAuth")
    webView.addJavascriptInterface(link, "AndroidLink")
    webView.addJavascriptInterface(browser, "AndroidBrowser")
    webView.addJavascriptInterface(pdfPages, "AndroidPdf")
    webView.addJavascriptInterface(pdfScreen, "AndroidPdfScreen")
    webView.addJavascriptInterface(BubbleBridge(), "AndroidBubble")
    webView.addJavascriptInterface(screenShot, "AndroidScreen")
    PastedContent(webView).install()
    FileUploads(webView).install()
    RawKeys(webView).install()
  }

  inner class BubbleBridge {
    @JavascriptInterface
    fun available(): Boolean = Bubble.available()

    @JavascriptInterface
    fun shown(): Boolean = Bubble.shown(this@MainActivity)

    @JavascriptInterface
    fun toggle(): Boolean = Bubble.toggle(this@MainActivity)

    @JavascriptInterface
    fun restore(): Boolean = Bubble.restore(this@MainActivity)

    @JavascriptInterface
    fun openApp(tab: String) = Bubble.openApp(this@MainActivity, tab)

    @JavascriptInterface
    fun keep(kept: Boolean) {
      Bubble.keep = kept
    }

    @JavascriptInterface
    fun serving(): Boolean = bubble && !present
  }

  inner class CodeScanner {
    private val scanner by lazy { QrScan(this@MainActivity) { content } }

    @JavascriptInterface
    fun isAvailable(): Boolean = scanner.available()

    @JavascriptInterface
    fun scan() = scanner.scan()
  }

  override fun onRequestPermissionsResult(
    requestCode: Int,
    permissions: Array<out String>,
    grantResults: IntArray,
  ) {
    super.onRequestPermissionsResult(requestCode, permissions, grantResults)
    if (requestCode != Dictation.PERMISSION_REQUEST) return
    dictation.onPermissionResult(grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED)
  }

  inner class Voice {
    @JavascriptInterface
    fun isAvailable(): Boolean = dictation.available()

    @JavascriptInterface
    fun start(language: String) = dictation.start(language)

    @JavascriptInterface
    fun stop() = dictation.stop()
  }

  inner class Narrator {
    @JavascriptInterface
    fun isAvailable(): Boolean = narrator.value.available()

    @JavascriptInterface
    fun voices(): String = narrator.value.voices()

    @JavascriptInterface
    fun speak(key: String, chunks: String, language: String, voice: String, rate: Float) =
      narrator.value.speak(key, chunks, language, voice, rate)

    @JavascriptInterface
    fun stop() = narrator.value.stop()
  }

  inner class Background {
    @JavascriptInterface
    fun batteryOptimizationIgnored(): Boolean {
      val power = getSystemService(Context.POWER_SERVICE) as PowerManager
      return power.isIgnoringBatteryOptimizations(packageName)
    }

    @JavascriptInterface
    fun requestIgnoreBatteryOptimization() {
      val target =
        if (batteryOptimizationIgnored()) Settings.ACTION_APPLICATION_DETAILS_SETTINGS
        else Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS
      runCatching {
        startActivity(Intent(target, Uri.parse("package:$packageName")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
      }
    }
  }

  inner class BackBridge {
    @JavascriptInterface
    fun handles(on: Boolean) = runOnUiThread { backCallback.isEnabled = on }
  }

  inner class SystemBars {
    @JavascriptInterface
    fun accent(): String {
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) return ""
      return String.format("#%06X", 0xFFFFFF and getColor(android.R.color.system_accent1_500))
    }

    @JavascriptInterface
    fun tintHandles(red: Int, green: Int, blue: Int) {
      runOnUiThread {
        accent = Color.rgb(red, green, blue)
        if (hasWindowFocus()) SelectionHandle.color = accent
      }
    }

    @JavascriptInterface
    fun setAppearance(dark: Boolean) {
      runOnUiThread {
        WindowCompat.getInsetsController(window, window.decorView).apply {
          isAppearanceLightStatusBars = !dark
          isAppearanceLightNavigationBars = !dark
        }
      }
    }
  }
}
