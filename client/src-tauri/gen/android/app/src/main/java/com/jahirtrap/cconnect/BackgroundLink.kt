package com.jahirtrap.cconnect

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.net.ConnectivityManager
import android.net.Network
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebView
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit
import kotlin.math.roundToInt
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject

private const val CHANNEL_ID = "cconnect.chat"
private const val PING_SECONDS = 20L
private const val REOPEN_WINDOW_MS = PING_SECONDS * 2 * 1000
private const val NORMAL_CLOSURE = 1000
private const val QUEUE_LIMIT = 2000
private const val BATCH_LIMIT = 200
private const val ACTIVITY = "activity"
private const val READY = "ready"
private const val WAITING = "waiting"
private const val AWAITING = "awaiting"
private const val DEFAULT_AWAITING = "permission"
private const val NAME_SLOT = "{1}"
private const val POWER = "power"
private const val POWER_MARK = "\"power\""
private const val SENT = "notification"
private const val SENT_MARK = "\"notification\""
private const val ANSWERED = "request_answered"
private const val ANSWERED_MARK = "\"request_answered\""
private const val SNAPSHOT = "snapshot"
private const val CHANGED = "session_changed"
private val LISTED_MARKS = listOf("\"$SNAPSHOT\"", "\"$CHANGED\"")
private const val APP_TAG = "app"
private const val LEVEL = "level"
private const val CRITICAL = "critical"
private const val UNPLUGGED = "unplugged"
private const val PLUGGED = "plugged"
private const val PERCENT = "percent"
private const val EXTRA_ASKS = "cconnect.notification.asks"
internal const val EXTRA_NOTICE = "cconnect.notification.notice"
internal const val EXTRA_PROOF = "cconnect.notification.proof"
private val BUSY = setOf("working", "retrying", "compacting")
private val NAMES = arrayOf("title", "preview")
private val PLACE = arrayOf("session_id", "project_key", "path", "color", *NAMES)

object LinkPulse {
  private val beats = ConcurrentHashMap<String, Long>()

  fun beat(host: String) {
    beats[host] = System.currentTimeMillis()
  }

  fun recent(host: String, withinMs: Long) = System.currentTimeMillis() - (beats[host] ?: 0L) < withinMs
}

class BackgroundLink(private val context: Context, private val view: () -> WebView?) {
  private val client = Http.client.newBuilder()
    .pingInterval(PING_SECONDS, TimeUnit.SECONDS)
    .readTimeout(0, TimeUnit.MILLISECONDS)
    .build()

  private val sockets = ConcurrentHashMap<String, WebSocket>()
  private val urls = ConcurrentHashMap<String, String>()
  private val reopened = ConcurrentHashMap.newKeySet<String>()
  private val queued = ConcurrentHashMap<String, MutableList<String>>()
  private val activity = ConcurrentHashMap<String, String>()
  private val agents = ConcurrentHashMap<String, String>()
  private val tabs = ConcurrentHashMap<String, String>()
  private val subjects = ConcurrentHashMap<String, String>()
  private val introductions = ConcurrentHashMap<String, String>()
  private val states = ConcurrentHashMap<String, String>()
  private val asked = ConcurrentHashMap<String, String>()
  private val watched = ConcurrentHashMap.newKeySet<String>()
  private val power = ConcurrentHashMap<String, JSONObject>()
  private val outbox = ArrayDeque<String>()
  private var draining = false

  @Volatile private var awake = true
  @Volatile private var doneTitle = ""
  @Volatile private var waitingTitles = JSONObject()
  @Volatile private var claudeName = ""
  @Volatile private var powerTitles = JSONObject()
  @Volatile private var channelName = ""
  @Volatile private var showsSent = false
  @Volatile private var optionLabels = JSONObject()

  private val manager get() = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

  private val networks = context.getSystemService(ConnectivityManager::class.java)
  private val moves = object : ConnectivityManager.NetworkCallback() {
    private var current: Network? = null

    override fun onAvailable(network: Network) {
      val moved = current != null && current != network
      current = network
      if (moved) for ((id, url) in urls) sockets[id]?.let { reopen(id, url, it) }
    }
  }

  init {
    networks.registerDefaultNetworkCallback(moves)
  }

  fun release() {
    networks.unregisterNetworkCallback(moves)
    closeAll()
  }

  fun onForeground() {
    awake = true
    for (id in queued.keys.toList()) {
      val pending = queued.remove(id) ?: continue
      for (frame in pending) deliver(frame)
    }
  }

  fun onBackground() {
    awake = false
  }

  fun closeAll() {
    for (socket in sockets.values) socket.cancel()
    sockets.clear()
    urls.clear()
    reopened.clear()
    queued.clear()
    agents.clear()
    tabs.clear()
    subjects.clear()
    introductions.clear()
    states.clear()
    power.clear()
    synchronized(outbox) {
      outbox.clear()
      draining = false
    }
  }

  @JavascriptInterface
  fun reset() = closeAll()

  @JavascriptInterface
  fun notifications(
    done: String,
    waiting: String,
    claude: String,
    battery: String,
    channel: String,
    sent: Boolean,
    options: String,
  ) {
    showsSent = sent
    optionLabels = runCatching { JSONObject(options) }.getOrDefault(JSONObject())
    doneTitle = done
    waitingTitles = runCatching { JSONObject(waiting) }.getOrDefault(JSONObject())
    claudeName = claude
    powerTitles = runCatching { JSONObject(battery) }.getOrDefault(JSONObject())
    channelName = channel
  }

  @JavascriptInterface
  fun watched(ids: String) {
    val parsed = runCatching { JSONArray(ids) }.getOrNull() ?: return
    val next = (0 until parsed.length()).map { parsed.optString(it) }.filter { it.isNotEmpty() }
    watched.clear()
    watched.addAll(next)
  }

  @JavascriptInterface
  fun withdraw(chat: String) {
    Bubble.read(context, chat)
    Notices.drop(context) { it.tag == chat }
  }

  @JavascriptInterface
  fun answered(chat: String) {
    Bubble.answered(context, chat)
    Notices.drop(context) { it.tag == chat && it.notification.extras.getBoolean(EXTRA_ASKS) }
  }

  @JavascriptInterface
  fun open(id: String, url: String, agent: String, tab: String) {
    close(id)
    if (agent.isNotEmpty()) agents[id] = agent
    tabs[id] = tab
    urls[id] = url
    connect(id, url)
  }

  private fun connect(id: String, url: String) {
    val request = Request.Builder().url(url.replaceFirst("ws", "http")).build()
    val host = request.url.host
    sockets[id] = client.newWebSocket(
      request,
      object : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
          if (sockets[id] !== webSocket) return
          reopened.remove(id)
          introductions[id]?.let(webSocket::send)
          emit(id, "open", "")
        }
        override fun onMessage(webSocket: WebSocket, text: String) {
          if (sockets[id] !== webSocket) return
          LinkPulse.beat(host)
          if (agents.containsKey(id) && text.contains(ACTIVITY)) follow(id, text)
          if (text.contains(POWER_MARK)) powered(id, text)
          if (!awake && text.contains(ANSWERED_MARK) && heardAnswer(text)) return
          if (!awake && text.contains(SENT_MARK) && sent(id, text)) return
          if (LISTED_MARKS.any(text::contains)) watch(id, text)
          emit(id, "message", text)
        }
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
          webSocket.close(NORMAL_CLOSURE, null)
          if (sockets.remove(id, webSocket)) emit(id, "close", reason)
        }
        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
          if (sockets[id] !== webSocket) return
          if (response == null && !reopened.contains(id) && LinkPulse.recent(host, REOPEN_WINDOW_MS)) {
            reopen(id, url, webSocket)
            return
          }
          reopened.remove(id)
          sockets.remove(id)
          emit(id, "close", t.message ?: "failed")
        }
      },
    )
  }

  private fun reopen(id: String, url: String, left: WebSocket) {
    reopened.add(id)
    emit(id, "reopening", "")
    connect(id, url)
    left.cancel()
  }

  @JavascriptInterface
  fun send(id: String, text: String) {
    if (reopened.contains(id)) return
    sockets[id]?.send(text)
  }

  @JavascriptInterface
  fun introduce(id: String, text: String) {
    introductions[id] = text
    send(id, text)
  }

  @JavascriptInterface
  fun describe(id: String, subject: String) {
    subjects[id] = subject
  }

  @JavascriptInterface
  fun close(id: String) {
    sockets.remove(id)?.cancel()
    urls.remove(id)
    reopened.remove(id)
    queued.remove(id)
    agents.remove(id)
    tabs.remove(id)
    subjects.remove(id)
    introductions.remove(id)
    states.remove(id)
  }

  private fun follow(id: String, text: String) {
    val event = runCatching { JSONObject(text) }.getOrNull() ?: return
    when (event.optString("type")) {
      READY -> states[id] = event.optString(ACTIVITY)
      ACTIVITY -> moved(id, event)
    }
  }

  private fun moved(id: String, event: JSONObject) {
    val now = event.optString("state")
    val before = states.put(id, now).orEmpty()
    val agent = agents[id] ?: return
    if (!awake) changed(id, tabs[id].orEmpty(), before, now, event, agent, subjects[id].orEmpty(), null)
  }

  private fun changed(
    socket: String,
    chat: String,
    before: String,
    now: String,
    event: JSONObject,
    name: String,
    body: String,
    session: JSONObject?,
  ) {
    val request = NoticeRequest.of(event, urls[socket])
    val known = if (request == null) asked.remove(chat) else asked.put(chat, request.id)
    if (now == WAITING && (before != WAITING || (request != null && request.id != known))) {
      val awaiting = if (event.isNull(AWAITING)) DEFAULT_AWAITING else event.optString(AWAITING)
      notify(socket, chat, titled(waitingTitles.optString(awaiting), name), body, session, request = request, asks = true)
    } else if (before in BUSY && now !in BUSY && now != WAITING) {
      notify(socket, chat, titled(doneTitle, name), body, session)
    } else if (before == WAITING && now != WAITING) {
      answered(chat)
    }
  }

  private fun titled(template: String, name: String) = template.replace(NAME_SLOT, name)

  private fun powered(socket: String, text: String) {
    val event = runCatching { JSONObject(text) }.getOrNull() ?: return
    if (event.optString("type") != POWER) return
    val battery = event.optJSONObject("battery")
    val before = if (battery == null) power.remove(socket) else power.put(socket, battery)
    if (awake || battery == null || before == null) return
    val was = before.level()
    val now = battery.level()
    val sinking = now.isNotEmpty() && now != was && (now == CRITICAL || was.isEmpty())
    val unplugged = before.optBoolean(PLUGGED) && !battery.optBoolean(PLUGGED)
    val title = (if (sinking) powerTitles.optString(now) else "").ifEmpty { if (unplugged) powerTitles.optString(UNPLUGGED) else "" }
    notify(socket, "", titled(title, subjects[socket].orEmpty()), "${battery.optDouble(PERCENT).roundToInt()}%", null)
  }

  private fun sent(socket: String, text: String): Boolean {
    val event = runCatching { JSONObject(text) }.getOrNull() ?: return false
    if (event.optString("type") != SENT) return false
    val chat = event.optString("session_id")
    if (showsSent) notify(socket, chat, event.optString("title"), event.optString("text"), event, text.hashCode())
    return true
  }

  private fun heardAnswer(text: String): Boolean {
    val event = runCatching { JSONObject(text) }.getOrNull() ?: return false
    if (event.optString("type") != ANSWERED) return false
    answered(event.optString("session_id"))
    return true
  }

  private fun JSONObject.level() = if (isNull(LEVEL)) "" else optString(LEVEL)

  private fun watch(socket: String, text: String) {
    val event = runCatching { JSONObject(text) }.getOrNull() ?: return
    when (event.optString("type")) {
      SNAPSHOT -> {
        val sessions = event.optJSONArray("sessions") ?: return
        for (index in 0 until sessions.length()) remember(sessions.optJSONObject(index) ?: continue)
      }
      CHANGED -> announce(socket, event.optJSONObject("session") ?: return)
    }
  }

  private fun remember(session: JSONObject) {
    val id = session.optString("session_id")
    if (id.isEmpty()) return
    activity[id] = session.optString("activity")
  }

  private fun announce(socket: String, session: JSONObject) {
    val id = session.optString("session_id")
    if (id.isEmpty()) return
    val before = activity[id] ?: ""
    val now = session.optString("activity")
    remember(session)
    if (awake || id !in watched) return
    val label = NAMES.firstOrNull { !session.isNull(it) }?.let(session::optString).orEmpty()
    changed(socket, id, before, now, session, claudeName, label, session)
  }

  private fun notify(
    socket: String,
    chat: String,
    title: String,
    body: String,
    session: JSONObject?,
    key: Int = chat.ifEmpty { socket }.hashCode(),
    request: NoticeRequest? = null,
    asks: Boolean = false,
  ) {
    if (title.isEmpty()) return
    if (Bubble.notice(context, key, title, body, chat, asks)) return
    val tag = chat.ifEmpty { APP_TAG }
    val place = JSONObject()
      .put("chat", chat)
      .put("url", urls[socket].orEmpty().replaceFirst("ws", "http").substringBefore('?'))
      .put("session", session?.let { JSONObject(it, PLACE) } ?: JSONObject.NULL)
    val summary = request?.summary.orEmpty()
    val built = drawn(title, summary.ifEmpty { body }, opening(key, place))
      .addExtras(Bundle().apply { putBoolean(EXTRA_ASKS, asks) })
    if (summary.isNotEmpty()) built.setSubText(body)
    request?.actions(context, tag, key, optionLabels)?.forEach(built::addAction)
    Notices.post(context, tag, key, built)
  }

  fun raise(notice: JSONObject) {
    val key = notice.optString("key")
    val acting = { action: String? ->
      val acted = JSONObject().put("key", key).put("action", action ?: JSONObject.NULL).put("raised", notice.opt("raised"))
      opening("$key$action".hashCode(), acted)
    }
    val built = drawn(notice.optString("title"), notice.optString("body"), acting(null))
    val actions = notice.optJSONArray("actions") ?: JSONArray()
    for (index in 0 until actions.length()) {
      val action = actions.optJSONObject(index) ?: continue
      val icon = Icon.createWithResource(context, R.drawable.ic_notification)
      built.addAction(Notification.Action.Builder(icon, action.optString("label"), acting(action.optString("id"))).build())
    }
    Notices.post(context, key, key.hashCode(), built)
  }

  private fun opening(key: Int, notice: JSONObject): PendingIntent = PendingIntent.getActivity(
    context,
    key,
    Intent(context, MainActivity::class.java)
      .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
      .putExtra(EXTRA_NOTICE, notice.toString())
      .putExtra(EXTRA_PROOF, Notices.proof(context)),
    PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
  )

  private fun drawn(title: String, text: String, open: PendingIntent): Notification.Builder {
    manager.createNotificationChannel(
      NotificationChannel(CHANNEL_ID, channelName, NotificationManager.IMPORTANCE_DEFAULT),
    )
    return Notification.Builder(context, CHANNEL_ID)
      .setContentTitle(title)
      .setContentText(text)
      .setStyle(Notification.BigTextStyle().bigText(text))
      .setSmallIcon(R.drawable.ic_notification)
      .setContentIntent(open)
      .setAutoCancel(true)
  }

  private fun emit(id: String, kind: String, payload: String) {
    val frame = JSONObject().put("id", id).put("kind", kind).put("payload", payload).toString()
    if (awake) {
      deliver(frame)
      return
    }
    val pending = queued.getOrPut(id) { mutableListOf() }
    synchronized(pending) {
      if (pending.size >= QUEUE_LIMIT) pending.removeAt(0)
      pending.add(frame)
    }
  }

  private fun deliver(frame: String) {
    synchronized(outbox) {
      outbox.addLast(frame)
      if (draining) return
      draining = true
    }
    drain()
  }

  private fun drain() {
    val target = view()
    if (target == null) {
      synchronized(outbox) {
        outbox.clear()
        draining = false
      }
      return
    }
    target.post {
      val batch = synchronized(outbox) {
        List(minOf(outbox.size, BATCH_LIMIT)) { outbox.removeFirst() }
      }
      target.evaluateJavascript("window.__cconnectLink && window.__cconnectLink([${batch.joinToString(",")}])") {
        val more = synchronized(outbox) {
          draining = outbox.isNotEmpty()
          draining
        }
        if (more) drain()
      }
    }
  }
}
