package com.jahirtrap.cconnect

import android.app.Activity
import android.content.Intent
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
    Bubble.expanded(this)?.let(::reveal)
    Bubble.takeShared()?.let(::receive)
  }

  override fun onPause() {
    super.onPause()
    Bubble.collapsed()
  }
}

class CompanionShareActivity : Activity() {
  override fun onResume() {
    super.onResume()
    if (MainActivity.alive && Bubble.shown(this)) {
      PastedContent.shared(this, intent)?.let { Bubble.hand(this, it) }
    } else {
      startActivity(
        Intent(intent)
          .setClass(this, MainActivity::class.java)
          .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION),
      )
    }
    finish()
  }
}
