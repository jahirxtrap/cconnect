package com.jahirtrap.cconnect

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build

private const val PREFS = "cconnect.update"
private const val NOTICE = "notice"
private const val CHANNEL = "channel"
private const val CHANNEL_ID = "cconnect.update"
private const val NOTIFICATION_ID = 0x0dd

internal fun rememberUpdateNotice(context: Context, notice: String, channel: String) {
    context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(NOTICE, notice).putString(CHANNEL, channel).apply()
}

internal fun dismissUpdateNotice(context: Context) {
    (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(NOTIFICATION_ID)
}

class Updated : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val notice = prefs.getString(NOTICE, null) ?: return
        val channel = prefs.getString(CHANNEL, null) ?: return
        prefs.edit().remove(NOTICE).remove(CHANNEL).apply()
        val open = Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        notify(context, notice, channel, open)
        runCatching { context.startActivity(open) }
    }

    private fun notify(context: Context, notice: String, channel: String, open: Intent) {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, channel, NotificationManager.IMPORTANCE_DEFAULT),
            )
        }
        manager.notify(
            NOTIFICATION_ID,
            Notification.Builder(context, CHANNEL_ID)
                .setContentTitle(context.getString(R.string.app_name))
                .setContentText(notice)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentIntent(PendingIntent.getActivity(context, NOTIFICATION_ID, open, PendingIntent.FLAG_IMMUTABLE))
                .setAutoCancel(true)
                .build(),
        )
    }
}
