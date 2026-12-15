package com.jahirtrap.cconnect

import android.content.Context
import android.text.InputType
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.webkit.JavascriptInterface
import android.webkit.WebView
import java.util.Collections
import java.util.WeakHashMap

class RawKeys(private val webView: WebView) {

  companion object {
    private val raw: MutableSet<View> = Collections.newSetFromMap(WeakHashMap())

    fun shape(view: View, outAttrs: EditorInfo) {
      if (view !in raw) return
      outAttrs.inputType = InputType.TYPE_CLASS_TEXT or
        InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or
        InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS or
        (outAttrs.inputType and InputType.TYPE_TEXT_FLAG_MULTI_LINE)
    }
  }

  fun install() = webView.addJavascriptInterface(this, "AndroidKeys")

  @JavascriptInterface
  fun raw(on: Boolean) {
    webView.post {
      if (on == webView in raw) return@post
      if (on) raw.add(webView) else raw.remove(webView)
      (webView.context.getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).restartInput(webView)
    }
  }
}
