package com.jahirtrap.cconnect

import android.app.KeyguardManager
import android.app.Notification
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import java.io.IOException
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import org.json.JSONArray
import org.json.JSONObject

private const val API = "/api/"
private const val ANSWER_PATH = "/api/chat/interaction"
private const val GONE = 404
private const val JSON_TYPE = "application/json"
private const val EXTRA_URL = "cconnect.answer.url"
private const val EXTRA_REQUEST = "cconnect.answer.request"
private const val EXTRA_OPTION = "cconnect.answer.option"
private const val EXTRA_TAG = "cconnect.answer.tag"
private const val EXTRA_KEY = "cconnect.answer.key"

internal class NoticeRequest(val id: String, val summary: String, private val options: JSONArray, private val url: String) {
  fun actions(context: Context, tag: String, key: Int, labels: JSONObject): List<Notification.Action> =
    (0 until options.length()).mapNotNull { index ->
      val option = options.optJSONObject(index) ?: return@mapNotNull null
      val chosen = option.optString("id")
      val label = (if (option.isNull("label")) "" else option.optString("label")).ifEmpty { labels.optString(chosen) }
      if (label.isEmpty()) null else action(context, tag, key, chosen, label)
    }

  private fun action(context: Context, tag: String, key: Int, option: String, label: String): Notification.Action {
    val answer = Intent(context, NoticeAnswer::class.java)
      .putExtra(EXTRA_URL, url.toHttpUrl().run { newBuilder().encodedPath(encodedPath.substringBefore(API) + ANSWER_PATH).build() }.toString())
      .putExtra(EXTRA_REQUEST, id)
      .putExtra(EXTRA_OPTION, option)
      .putExtra(EXTRA_TAG, tag)
      .putExtra(EXTRA_KEY, key)
    val sent = PendingIntent.getBroadcast(
      context,
      "$id$option".hashCode(),
      answer,
      PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
    val built = Notification.Action.Builder(Icon.createWithResource(context, R.drawable.ic_notification), label, sent)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) built.setAuthenticationRequired(true)
    return built.build()
  }

  companion object {
    fun of(event: JSONObject, socketUrl: String?): NoticeRequest? {
      val request = event.optJSONObject("request") ?: return null
      val url = socketUrl?.replaceFirst("ws", "http") ?: return null
      val summary = if (request.isNull("summary")) "" else request.optString("summary")
      return NoticeRequest(request.optString("id"), summary, request.optJSONArray("options") ?: JSONArray(), url)
    }
  }
}

class NoticeAnswer : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    val url = intent.getStringExtra(EXTRA_URL) ?: return
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S && context.getSystemService(KeyguardManager::class.java).isDeviceLocked) {
      context.startActivity(Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
      return
    }
    val body = JSONObject()
      .put("id", intent.getStringExtra(EXTRA_REQUEST))
      .put("option_id", intent.getStringExtra(EXTRA_OPTION))
      .toString()
      .toRequestBody(JSON_TYPE.toMediaType())
    val pending = goAsync()
    OkHttpClient().newCall(Request.Builder().url(url).post(body).build()).enqueue(
      object : Callback {
        override fun onFailure(call: Call, e: IOException) = pending.finish()

        override fun onResponse(call: Call, response: Response) {
          response.use {
            if (it.isSuccessful || it.code == GONE) {
              val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
              manager.cancel(intent.getStringExtra(EXTRA_TAG), intent.getIntExtra(EXTRA_KEY, 0))
            }
          }
          pending.finish()
        }
      },
    )
  }
}
