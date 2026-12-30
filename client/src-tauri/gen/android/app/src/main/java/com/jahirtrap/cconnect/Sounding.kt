package com.jahirtrap.cconnect

import android.view.View
import android.webkit.WebView

class Sounding(private val page: WebView, private val show: (Int) -> Unit) {
  private var window = View.VISIBLE

  var active = false
    set(value) {
      field = value
      settle()
    }

  fun follow(visibility: Int) {
    window = visibility
    settle()
  }

  fun wake() {
    page.onResume()
    show(View.VISIBLE)
  }

  private fun settle() = show(if (active) View.VISIBLE else window)
}
