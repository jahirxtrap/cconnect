package com.jahirtrap.cconnect

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Person
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ShortcutInfo
import android.content.pm.ShortcutManager
import android.graphics.drawable.Icon
import android.os.Build
import android.provider.Settings
import androidx.annotation.ChecksSdkIntAtLeast
import androidx.annotation.RequiresApi

object Bubble {
  const val RETURN_TAB = "cconnect.companion.tab"
  private const val CHANNEL_ID = "companion"
  private const val SHORTCUT_ID = "companion"
  private const val SHARE_CATEGORY = "com.jahirtrap.cconnect.COMPANION"
  private const val NOTIFICATION_ID = 0x0C0B
  private const val QUIET_GROUP = "companion.quiet"
  private const val HEIGHT_DP = 600

  @ChecksSdkIntAtLeast(api = Build.VERSION_CODES.R)
  fun available(): Boolean = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R

  @Volatile private var requested = false

  @Volatile private var open = false

  @Volatile private var shared: String? = null

  private data class Notice(val title: String, val body: String, val time: Long, val chat: String, val asks: Boolean)

  private val notices = LinkedHashMap<Int, Notice>()

  @Volatile var listener: ((Boolean) -> Unit)? = null

  @Volatile var server: ((Boolean) -> Unit)? = null

  @Volatile var keep = false

  fun keeps(context: Context): Boolean = keep && server != null && available() && shown(context)

  fun serve(serving: Boolean) {
    server?.invoke(serving)
  }

  fun shown(context: Context): Boolean =
    manager(context).activeNotifications.any { it.id == NOTIFICATION_ID && (it.notification.flags and Notification.FLAG_BUBBLE) != 0 }

  fun dismiss(context: Context) {
    forget()
    offerShare(context, false)
    manager(context).cancel(NOTIFICATION_ID)
  }

  fun offerShare(context: Context, offered: Boolean) {
    val state = if (offered) PackageManager.COMPONENT_ENABLED_STATE_ENABLED else PackageManager.COMPONENT_ENABLED_STATE_DEFAULT
    val target = ComponentName(context, CompanionShareActivity::class.java)
    context.packageManager.setComponentEnabledSetting(target, state, PackageManager.DONT_KILL_APP)
  }

  fun hand(context: Context, content: String) {
    shared = content
    expand(context)
  }

  fun takeShared(): String? = shared.also { shared = null }

  fun notice(context: Context, key: Int, title: String, body: String, chat: String, asks: Boolean): Boolean {
    if (!available() || !shown(context)) return false
    if (open) return true
    synchronized(notices) {
      val known = notices[key]
      if (known?.title == title && known.body == body) return true
      notices.remove(key)
      notices[key] = Notice(title, body, System.currentTimeMillis(), chat, asks)
    }
    post(context, alert = true)
    return true
  }

  fun read(context: Context, chat: String) = drop(context) { it.chat == chat }

  fun answered(context: Context, chat: String) = drop(context) { it.chat == chat && it.asks }

  private fun drop(context: Context, gone: (Notice) -> Boolean) {
    val removed = synchronized(notices) { notices.values.removeAll(gone) }
    if (removed && available() && shown(context)) post(context, alert = false)
  }

  fun expanded(context: Context): String? {
    open = true
    val chat = synchronized(notices) { notices.values.lastOrNull { it.chat.isNotEmpty() }?.chat }
    if (forget() && available() && shown(context)) post(context, alert = false)
    return chat
  }

  fun collapsed() {
    open = false
  }

  fun expand(context: Context) {
    if (available() && shown(context)) post(context, alert = false, expand = true)
  }

  private fun forget(): Boolean = synchronized(notices) { notices.isNotEmpty().also { notices.clear() } }

  fun closed(context: Context) {
    dismiss(context)
    listener?.invoke(false)
    MainActivity.released()
  }

  fun toggle(context: Context): Boolean {
    if (shown(context)) {
      dismiss(context)
      return false
    }
    if (!available()) return false
    if (!allowed(context)) {
      requested = true
      context.startActivity(
        Intent(Settings.ACTION_APP_NOTIFICATION_BUBBLE_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName),
      )
      return false
    }
    show(context)
    return true
  }

  fun openApp(context: Context, tab: String) {
    context.startActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK).putExtra(RETURN_TAB, tab))
    closed(context)
  }

  fun restore(context: Context): Boolean {
    if (shown(context)) return true
    if (!available() || !allowed(context)) return false
    show(context)
    return true
  }

  fun resume(context: Context) {
    if (!requested || !available()) return
    requested = false
    if (!allowed(context)) return
    show(context)
    listener?.invoke(true)
  }

  @RequiresApi(Build.VERSION_CODES.R)
  private fun allowed(context: Context): Boolean {
    val manager = manager(context)
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
      @Suppress("DEPRECATION")
      return manager.areBubblesAllowed()
    }
    return manager.areBubblesEnabled() && manager.bubblePreference != NotificationManager.BUBBLE_PREFERENCE_NONE
  }

  private fun manager(context: Context) = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

  private fun appSender(context: Context, icon: Icon): Person = sender(context.getString(R.string.app_name), icon)

  private fun sender(name: String, icon: Icon): Person =
    Person.Builder().setName(name).setKey(name).setIcon(icon).setImportant(true).build()

  @RequiresApi(Build.VERSION_CODES.R)
  private fun show(context: Context) {
    forget()
    val name = context.getString(R.string.companion)
    val icon = Icon.createWithResource(context, R.mipmap.ic_companion)
    context.getSystemService(ShortcutManager::class.java).pushDynamicShortcut(
      ShortcutInfo.Builder(context, SHORTCUT_ID)
        .setShortLabel(name)
        .setIcon(icon)
        .setLongLived(true)
        .setCategories(setOf(SHARE_CATEGORY))
        .setPerson(appSender(context, icon))
        .setIntent(Intent(context, MainActivity::class.java).setAction(Intent.ACTION_VIEW))
        .build(),
    )
    val channel = NotificationChannel(CHANNEL_ID, name, NotificationManager.IMPORTANCE_HIGH)
    channel.setAllowBubbles(true)
    manager(context).createNotificationChannel(channel)
    offerShare(context, true)
    post(context, alert = false)
  }

  @RequiresApi(Build.VERSION_CODES.R)
  private fun post(context: Context, alert: Boolean, expand: Boolean = false) {
    val name = context.getString(R.string.companion)
    val icon = Icon.createWithResource(context, R.mipmap.ic_companion)
    val person = appSender(context, icon)
    val target = PendingIntent.getActivity(
      context,
      NOTIFICATION_ID,
      Intent(context, CompanionActivity::class.java),
      PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
    val gone = PendingIntent.getBroadcast(
      context,
      NOTIFICATION_ID,
      Intent(context, BubbleClosed::class.java),
      PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
    val bubble = Notification.BubbleMetadata.Builder(target, icon)
      .setDesiredHeight(HEIGHT_DP)
      .setSuppressNotification(!alert)
      .setAutoExpandBubble(expand)
      .setDeleteIntent(gone)
      .build()
    val pending = synchronized(notices) { notices.values.toList() }
    val style = Notification.MessagingStyle(person)
    if (pending.isEmpty()) style.addMessage(Notification.MessagingStyle.Message(name, System.currentTimeMillis(), person))
    for (notice in pending) {
      val from = if (notice.body.isEmpty()) person else sender(notice.title, icon)
      style.addMessage(Notification.MessagingStyle.Message(notice.body.ifEmpty { notice.title }, notice.time, from))
    }
    val builder = Notification.Builder(context, CHANNEL_ID)
      .setContentTitle(name)
      .setSmallIcon(R.drawable.ic_notification)
      .setCategory(Notification.CATEGORY_MESSAGE)
      .setShortcutId(SHORTCUT_ID)
      .setStyle(style)
      .setOnlyAlertOnce(!alert)
      .setBubbleMetadata(bubble)
      .setContentIntent(target)
      .setDeleteIntent(gone)
    if (!alert) builder.setGroup(QUIET_GROUP).setGroupAlertBehavior(Notification.GROUP_ALERT_SUMMARY)
    manager(context).notify(NOTIFICATION_ID, builder.build())
  }
}

class BubbleClosed : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) = Bubble.closed(context)
}
