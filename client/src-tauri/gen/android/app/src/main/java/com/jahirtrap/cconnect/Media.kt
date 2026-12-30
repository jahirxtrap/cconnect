@file:OptIn(UnstableApi::class)

package com.jahirtrap.cconnect

import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Looper
import android.util.Base64
import androidx.annotation.OptIn
import androidx.core.net.toUri
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.SimpleBasePlayer
import androidx.media3.common.util.UnstableApi
import androidx.media3.common.util.Util
import androidx.media3.session.CommandButton
import androidx.media3.session.DefaultMediaNotificationProvider
import androidx.media3.session.MediaController
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import androidx.media3.session.R as MediaR
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionResult
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import org.json.JSONObject

internal const val ACTION_PLAY = "play"
internal const val ACTION_REVEAL = "reveal"
internal const val REVEAL_EXTRA = "cconnect.media.reveal"
private const val ACTION_PAUSE = "pause"
private const val ACTION_SEEK = "seek"
private const val ACTION_STOP = "stop"
private const val ACTION_PREVIOUS = "previous"
private const val ACTION_NEXT = "next"
private val STEPS = listOf(ACTION_PREVIOUS, ACTION_NEXT)
private const val ITEM_ID = "now-playing"
private const val SESSION_ID = "cconnect"
private const val MILLIS_PER_SECOND = 1000.0
private val WEB_ARTWORK = setOf("http", "https")

class Playing(
  val title: String,
  val artist: String,
  val artwork: ByteArray?,
  val artworkUri: Uri?,
  val durationMs: Long,
  val positionMs: Long,
  val rate: Float,
  val playing: Boolean,
  val video: Boolean,
  val previous: Boolean,
  val next: Boolean,
)

private fun JSONObject.millis(name: String): Long =
  optDouble(name, 0.0).takeIf { it.isFinite() && it > 0 }?.let { (it * MILLIS_PER_SECOND).toLong() } ?: 0

internal fun playingOf(json: String): Playing? = runCatching { playingOf(JSONObject(json)) }.getOrNull()

internal fun playingOf(state: JSONObject): Playing? = runCatching {
  state.run {
    Playing(
      title = optString("title"),
      artist = optString("artist"),
      artwork = if (isNull("artwork")) null else Base64.decode(optString("artwork"), Base64.DEFAULT),
      artworkUri = optString("artworkUrl").toUri().takeIf { it.scheme in WEB_ARTWORK },
      durationMs = millis("duration"),
      positionMs = millis("position"),
      rate = optDouble("rate", 1.0).toFloat().takeIf { it.isFinite() && it > 0f } ?: 1f,
      playing = optBoolean("playing"),
      video = optBoolean("video"),
      previous = optBoolean("previous"),
      next = optBoolean("next"),
    )
  }
}.getOrNull()

class AppPlayer : SimpleBasePlayer(Looper.getMainLooper()) {
  var playing: Playing? = null
    private set
  private var target: (JSONObject) -> Unit = {}

  fun show(playing: Playing?, target: (JSONObject) -> Unit) {
    this.playing = playing
    this.target = target
    invalidateState()
  }

  fun send(action: String, seconds: Double? = null) =
    target(JSONObject().put("action", action).apply { if (seconds != null) put("seconds", seconds) })

  override fun getState(): State {
    val now = playing ?: return State.Builder().build()
    val seekable = now.durationMs > 0
    val metadata = MediaMetadata.Builder()
      .setTitle(now.title)
      .setArtist(now.artist.ifBlank { null })
      .apply {
        val bytes = now.artwork
        if (bytes != null) setArtworkData(bytes, MediaMetadata.PICTURE_TYPE_FRONT_COVER) else setArtworkUri(now.artworkUri)
      }
      .build()
    val item = MediaItemData.Builder(ITEM_ID)
      .setMediaItem(MediaItem.Builder().setMediaId(ITEM_ID).setMediaMetadata(metadata).build())
      .setDurationUs(if (seekable) Util.msToUs(now.durationMs) else C.TIME_UNSET)
      .setIsSeekable(seekable)
      .build()
    val commands = Player.Commands.Builder()
      .addAll(Player.COMMAND_PLAY_PAUSE, Player.COMMAND_STOP, Player.COMMAND_GET_CURRENT_MEDIA_ITEM, Player.COMMAND_GET_METADATA, Player.COMMAND_GET_TIMELINE)
      .addIf(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM, seekable)
      .build()
    return State.Builder()
      .setAvailableCommands(commands)
      .setPlaylist(listOf(item))
      .setPlaybackState(Player.STATE_READY)
      .setPlayWhenReady(now.playing, Player.PLAY_WHEN_READY_CHANGE_REASON_REMOTE)
      .setPlaybackParameters(PlaybackParameters(now.rate))
      .setContentPositionMs(PositionSupplier.getExtrapolating(now.positionMs, if (now.playing) now.rate else 0f))
      .build()
  }

  override fun handleSetPlayWhenReady(playWhenReady: Boolean): ListenableFuture<*> = sent(if (playWhenReady) ACTION_PLAY else ACTION_PAUSE)

  override fun handleSeek(mediaItemIndex: Int, positionMs: Long, seekCommand: Int): ListenableFuture<*> =
    sent(ACTION_SEEK, positionMs / MILLIS_PER_SECOND)

  override fun handleStop(): ListenableFuture<*> {
    send(ACTION_STOP)
    playing = null
    return Futures.immediateVoidFuture()
  }

  private fun sent(action: String, seconds: Double? = null): ListenableFuture<*> {
    send(action, seconds)
    return Futures.immediateVoidFuture()
  }
}

object NowPlaying {
  val player by lazy(::AppPlayer)
  private var owner: Any? = null
  private var controller: ListenableFuture<MediaController>? = null

  fun show(context: Context, from: Any, playing: Playing, target: (JSONObject) -> Unit) {
    if (from !== owner && !playing.playing) return
    owner = from
    player.show(playing, target)
    if (controller == null) {
      controller = MediaController.Builder(context, SessionToken(context, ComponentName(context, MediaService::class.java))).buildAsync()
    }
  }

  fun clear(from: Any) {
    if (from !== owner) return
    owner = null
    player.show(null) {}
    controller?.let(MediaController::releaseFuture)
    controller = null
  }

  fun reveal() = player.send(ACTION_REVEAL)
}

private class StepCommands(private val onStep: (String) -> Unit) : MediaSession.Callback {
  override fun onConnect(session: MediaSession, controller: MediaSession.ControllerInfo): MediaSession.ConnectionResult =
    MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller)
      .setAvailableSessionCommands(
        MediaSession.ConnectionResult.DEFAULT_SESSION_COMMANDS.buildUpon().apply { STEPS.forEach { add(SessionCommand(it, Bundle.EMPTY)) } }.build(),
      )
      .build()

  override fun onCustomCommand(
    session: MediaSession,
    controller: MediaSession.ControllerInfo,
    customCommand: SessionCommand,
    args: Bundle,
  ): ListenableFuture<SessionResult> {
    if (customCommand.customAction !in STEPS) return super.onCustomCommand(session, controller, customCommand, args)
    onStep(customCommand.customAction)
    return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
  }
}

class MediaService : MediaSessionService() {
  private var session: MediaSession? = null
  private var steps: Pair<Boolean, Boolean>? = null
  private val follow = object : Player.Listener {
    override fun onEvents(player: Player, events: Player.Events) = showSteps()
  }

  override fun onCreate() {
    super.onCreate()
    session = MediaSession.Builder(this, NowPlaying.player)
      .setId(SESSION_ID)
      .setCallback(StepCommands { NowPlaying.player.send(it) })
      .setSessionActivity(
        PendingIntent.getActivity(
          this,
          0,
          Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP).putExtra(REVEAL_EXTRA, true),
          PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        ),
      )
      .build()
    NowPlaying.player.addListener(follow)
    showSteps()
    setMediaNotificationProvider(DefaultMediaNotificationProvider.Builder(applicationContext).build().apply { setSmallIcon(R.drawable.ic_notification) })
    setShowNotificationForIdlePlayer(SHOW_NOTIFICATION_FOR_IDLE_PLAYER_NEVER)
  }

  private fun stepButton(icon: Int, label: Int, action: String, slot: Int): CommandButton =
    CommandButton.Builder(icon)
      .setDisplayName(getString(label))
      .setSessionCommand(SessionCommand(action, Bundle.EMPTY))
      .setSlots(slot)
      .build()

  private fun showSteps() {
    val now = NowPlaying.player.playing
    val shown = (now?.previous == true) to (now?.next == true)
    if (shown == steps) return
    steps = shown
    session?.setMediaButtonPreferences(buildList {
      if (shown.first) add(stepButton(CommandButton.ICON_PREVIOUS, MediaR.string.media3_controls_seek_to_previous_description, ACTION_PREVIOUS, CommandButton.SLOT_BACK))
      if (shown.second) add(stepButton(CommandButton.ICON_NEXT, MediaR.string.media3_controls_seek_to_next_description, ACTION_NEXT, CommandButton.SLOT_FORWARD))
    })
  }

  override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = session

  override fun onDestroy() {
    NowPlaying.player.removeListener(follow)
    session?.release()
    session = null
    super.onDestroy()
  }
}
