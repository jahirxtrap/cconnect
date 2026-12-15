package com.jahirtrap.cconnect

import android.os.Bundle

class CompanionActivity : MainActivity() {
  override val bubble = true

  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    if (MainActivity.alive) return
    Bubble.dismiss(this)
    finish()
  }

  override fun onResume() {
    super.onResume()
    Bubble.expanded(this)
  }

  override fun onPause() {
    super.onPause()
    Bubble.collapsed()
  }
}
