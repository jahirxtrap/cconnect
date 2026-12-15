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
import java.io.FileOutputStream
import java.io.IOException
import java.lang.ref.WeakReference
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

private const val BUFFER_SIZE = 64 * 1024
private const val PACKAGE_FILE = "update.apk"
private const val UPDATES_FOLDER = "updates"
private const val PACKAGE = "apk"
private const val PARTIAL = "part"
private const val TIMEOUT_MS = 30_000
private val VERSION = Regex("[A-Za-z0-9.-]+")
private val NOT_DIGITS = Regex("\\D+")

private data class Request(val url: String, val version: String, val notice: String, val channel: String)

private fun numbers(version: String): List<Long> = version.split(NOT_DIGITS).mapNotNull { it.toLongOrNull() }

private fun newer(version: List<Long>, than: List<Long>): Boolean {
    for (index in 0 until minOf(version.size, than.size)) {
        if (version[index] != than[index]) return version[index] > than[index]
    }
    return version.size > than.size
}

class Installer(private val activity: Activity, private val webView: () -> WebView?) {
    private val workers = Executors.newSingleThreadExecutor()
    private val folder get() = File(activity.cacheDir, UPDATES_FOLDER)

    @Volatile private var bytes = 0L
    @Volatile private var total = 0L
    @Volatile private var state = "idle"
    @Volatile private var cancelled = false
    @Volatile private var session: Int? = null
    @Volatile private var installed: File? = null
    private var shown = -1

    @Volatile private var awaiting: Request? = null

    private fun file(version: String, kind: String) = File(folder, "$version.$kind")

    @JavascriptInterface
    fun ready(version: String): Boolean = VERSION.matches(version) && file(version, PACKAGE).isFile

    @JavascriptInterface
    fun start(url: String, version: String, notice: String, channel: String) {
        bytes = 0
        total = 0
        cancelled = false
        state = "active"
        shown = -1
        if (!VERSION.matches(version)) {
            settle("failed")
            return
        }
        val request = Request(url, version, notice, channel)
        if (activity.packageManager.canRequestPackageInstalls()) {
            begin(request)
            return
        }
        awaiting = request
        activity.startActivity(
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${activity.packageName}"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        )
    }

    fun resume() {
        val request = awaiting ?: return
        awaiting = null
        if (activity.packageManager.canRequestPackageInstalls()) begin(request) else settle("cancelled")
    }

    fun prune() {
        val current = numbers(activity.packageManager.getPackageInfo(activity.packageName, 0).versionName.orEmpty())
        workers.execute {
            folder.listFiles()?.filterNot { newer(numbers(it.nameWithoutExtension), current) }?.forEach { it.delete() }
        }
    }

    private fun begin(request: Request) {
        rememberUpdateNotice(activity, request.notice, request.channel)
        workers.execute {
            runCatching { commit(download(request)) }.onFailure { settle(if (cancelled) "cancelled" else "failed") }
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

    internal fun discard() {
        installed?.delete()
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
        session?.let { runCatching { installer.abandonSession(it) } }
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL).apply {
            setAppPackageName(activity.packageName)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            }
        }
        val id = installer.createSession(params)
        session = id
        installed = file
        installer.openSession(id).use { opened ->
            opened.openWrite(PACKAGE_FILE, 0, file.length()).use { out ->
                file.inputStream().use { it.copyTo(out, BUFFER_SIZE) }
                opened.fsync(out)
            }
            val status = PendingIntent.getBroadcast(
                activity,
                id,
                Intent(activity, InstallStatus::class.java),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
            )
            installing = WeakReference(this)
            opened.commit(status.intentSender)
        }
    }

    private fun open(url: String, from: Long): HttpURLConnection =
        (URL(url).openConnection() as HttpURLConnection).apply {
            instanceFollowRedirects = true
            setRequestProperty("Accept-Encoding", "identity")
            if (from > 0) setRequestProperty("Range", "bytes=$from-")
            connectTimeout = TIMEOUT_MS
            readTimeout = TIMEOUT_MS
        }

    private fun download(request: Request): File {
        val ready = file(request.version, PACKAGE)
        if (ready.isFile) return ready
        folder.mkdirs()
        folder.listFiles()?.filterNot { it.nameWithoutExtension == request.version }?.forEach { it.delete() }
        val partial = file(request.version, PARTIAL)
        var from = if (partial.isFile) partial.length() else 0L
        var connection = open(request.url, from)
        if (from > 0 && connection.responseCode != HttpURLConnection.HTTP_PARTIAL) {
            connection.disconnect()
            from = 0
            connection = open(request.url, 0)
        }
        if (connection.responseCode !in HttpURLConnection.HTTP_OK until HttpURLConnection.HTTP_MULT_CHOICE) {
            throw IOException("${request.url} answered ${connection.responseCode}")
        }
        val length = connection.contentLengthLong
        bytes = from
        total = if (length >= 0) from + length else 0
        connection.inputStream.use { stream ->
            FileOutputStream(partial, from > 0).use { out ->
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
        if (!partial.renameTo(ready)) throw IOException("could not keep ${ready.name}")
        return ready
    }

    companion object {
        @Volatile internal var installing: WeakReference<Installer>? = null
    }
}

class InstallStatus : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val installer = Installer.installing?.get()
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                IntentCompat.getParcelableExtra(intent, Intent.EXTRA_INTENT, Intent::class.java)?.let {
                    context.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }
                installer?.settle("ready")
            }
            PackageInstaller.STATUS_SUCCESS -> installer?.settle("done")
            PackageInstaller.STATUS_FAILURE_ABORTED -> installer?.settle("ready")
            else -> {
                installer?.discard()
                installer?.settle("failed")
            }
        }
    }
}
