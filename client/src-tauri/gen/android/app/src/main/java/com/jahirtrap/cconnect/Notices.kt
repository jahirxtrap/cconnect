package com.jahirtrap.cconnect

import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.service.notification.StatusBarNotification
import java.util.concurrent.Executors
import java.util.concurrent.Future

private const val GROUP = "cconnect.chats"

internal object Notices {
  private val line = Executors.newSingleThreadExecutor()

  fun proof(context: Context): PendingIntent = PendingIntent.getBroadcast(
    context,
    0,
    Intent(context, NoticeAnswer::class.java).setAction(EXTRA_PROOF),
    PendingIntent.FLAG_IMMUTABLE,
  )

  fun post(context: Context, tag: String, key: Int, notice: Notification.Builder) = line.execute {
    val manager = managerOf(context)
    val joins = shown(manager).any { it.tag != tag || it.id != key }
    val built = notice.setGroup(GROUP).build()
    manager.notify(tag, key, built)
    if (joins) gather(context, manager, built)
  }

  fun drop(context: Context, gone: (StatusBarNotification) -> Boolean): Future<*> = line.submit {
    val manager = managerOf(context)
    val (leaving, staying) = shown(manager).partition(gone)
    leaving.forEach { manager.cancel(it.tag, it.id) }
    if (staying.isEmpty()) {
      manager.cancel(GROUP, 0)
    } else if (leaving.isNotEmpty()) {
      gather(context, manager, staying.maxBy { it.postTime }.notification)
    }
  }

  private fun gather(context: Context, manager: NotificationManager, latest: Notification) = manager.notify(
    GROUP,
    0,
    Notification.Builder(context, latest.channelId)
      .setSmallIcon(R.drawable.ic_notification)
      .setContentIntent(latest.contentIntent)
      .setGroup(GROUP)
      .setGroupSummary(true)
      .setGroupAlertBehavior(Notification.GROUP_ALERT_CHILDREN)
      .build(),
  )

  private fun shown(manager: NotificationManager) =
    manager.activeNotifications.filter { it.notification.group == GROUP && it.tag != GROUP }

  private fun managerOf(context: Context) = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
}
