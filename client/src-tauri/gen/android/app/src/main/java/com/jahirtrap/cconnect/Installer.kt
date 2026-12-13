package com.jahirtrap.cconnect

import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.core.content.IntentCompat
import java.io.File
import java.lang.ref.WeakReference
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

private const val BUFFER_SIZE = 64 * 1024
private const val PACKAGE_FILE = "update.apk"
private const val UPDATES_FOLDER = "updates"

class Installer(private val activity: Activity, private val webView: () -> WebView?) {
    private val workers = Executors.newSingleThreadExecutor()

    @Volatile private var bytes = 0L
    @Volatile private var total = 0L
    @Volatile private var state = "idle"
    @Volatile private var cancelled = false
    private var shown = -1

    @Volatile private var awaiting: Pair<String, String>? = null

    @JavascriptInterface
    fun start(url: String, notice: String) {
        bytes = 0
        total = 0
        cancelled = false
        state = "active"
        shown = -1
        if (activity.packageManager.canRequestPackageInstalls()) {
            begin(url, notice)
            return
        }
        awaiting = url to notice
        activity.startActivity(
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${activity.packageName}"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        )
    }

    fun resume() {
        val (url, notice) = awaiting ?: return
        awaiting = null
        if (activity.packageManager.canRequestPackageInstalls()) begin(url, notice) else settle("cancelled")
    }

    private fun begin(url: String, notice: String) {
        rememberUpdateNotice(activity, notice)
        workers.execute {
            val folder = File(activity.cacheDir, UPDATES_FOLDER)
            runCatching { commit(fetch(url, folder)) }.onFailure { settle(if (cancelled) "cancelled" else "failed") }
            folder.deleteRecursively()
        }
    }

    @JavascriptInterface
    fun cancel() {
        cancelled = true
    }

    internal fun settle(status: String) {
        state = status
        report()
    }

    private fun report() {
        val percent = transferPercent(bytes, total)
        if (state == "active" && percent == shown) return
        shown = percent
        val payload = transferState(state, bytes, total)
        activity.runOnUiThread {
            webView()?.evaluateJavascript("window.__cconnectInstall && window.__cconnectInstall($payload)", null)
        }
    }

    private fun commit(file: File) {
        val installer = activity.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(activity.packageName)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
        }
        val id = installer.createSession(params)
        installer.openSession(id).use { session ->
            session.openWrite(PACKAGE_FILE, 0, file.length()).use { out ->
                file.inputStream().use { it.copyTo(out, BUFFER_SIZE) }
                session.fsync(out)
            }
            val status = PendingIntent.getBroadcast(
                activity,
                id,
                Intent(activity, InstallStatus::class.java),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
            )
            installing = WeakReference(this)
            session.commit(status.intentSender)
        }
    }

    private fun fetch(url: String, folder: File): File {
        val file = File(folder.apply { mkdirs() }, PACKAGE_FILE)
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            instanceFollowRedirects = true
            setRequestProperty("Accept-Encoding", "identity")
            connectTimeout = 30_000
            readTimeout = 30_000
        }
        total = connection.contentLengthLong
        connection.inputStream.use { stream ->
            file.outputStream().use { out ->
                val buffer = ByteArray(BUFFER_SIZE)
                while (true) {
                    if (cancelled) throw InterruptedException()
                    val read = stream.read(buffer)
                    if (read < 0) break
                    out.write(buffer, 0, read)
                    bytes += read
                    report()
                }
            }
        }
        return file
    }

    companion object {
        @Volatile internal var installing: WeakReference<Installer>? = null
    }
}

class InstallStatus : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val installer = Installer.installing?.get()
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION ->
                IntentCompat.getParcelableExtra(intent, Intent.EXTRA_INTENT, Intent::class.java)?.let {
                    context.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }
            PackageInstaller.STATUS_SUCCESS -> installer?.settle("done")
            PackageInstaller.STATUS_FAILURE_ABORTED -> installer?.settle("cancelled")
            else -> installer?.settle("failed")
        }
    }
}
