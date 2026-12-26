package com.jahirtrap.cconnect

import android.content.res.Resources
import android.graphics.Canvas
import android.graphics.drawable.DrawableWrapper
import android.util.AttributeSet
import org.xmlpull.v1.XmlPullParser

private const val ANDROID_NAMESPACE = "http://schemas.android.com/apk/res/android"
private const val SHAPE = "drawable"

class SelectionHandle : DrawableWrapper(null) {
  companion object {
    @Volatile var color: Int? = null
  }

  private var painted: Int? = null

  override fun inflate(resources: Resources, parser: XmlPullParser, attrs: AttributeSet, theme: Resources.Theme?) {
    val shape = attrs.getAttributeResourceValue(ANDROID_NAMESPACE, SHAPE, 0)
    val system = resources.newTheme().apply { applyStyle(android.R.style.Theme_DeviceDefault, true) }
    val styled = system.obtainStyledAttributes(intArrayOf(shape))
    drawable = styled.getDrawable(0)?.mutate()
    styled.recycle()
  }

  override fun draw(canvas: Canvas) {
    val wanted = color
    if (wanted != null && wanted != painted) {
      painted = wanted
      setTint(wanted)
    }
    super.draw(canvas)
  }
}
