package com.jahirtrap.cconnect

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.util.Base64
import android.webkit.JavascriptInterface
import android.webkit.MimeTypeMap
import android.webkit.WebView
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors

private const val BUFFER_SIZE = 64 * 1024

private class Progress(val id: String) {
    @Volatile var bytes = 0L
    @Volatile var total = 0L
    @Volatile var status = "active"
    @Volatile var cancelled = false
    var shown = -1
}

private const val SAVED_LIMIT = 50
private const val CACHE_FOLDER = "shared"
private const val CLIPBOARD_FOLDER = "clipboard"
private const val CLIPBOARD_LABEL = "image"

internal fun mimeOf(filename: String): String {
    val extension = filename.substringAfterLast('.', "").lowercase()
    return MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension) ?: "application/octet-stream"
}

class Downloads(
    private val activity: Activity,
    private val webView: () -> WebView?,
    private val onSaveAs: (String, (Uri?) -> Unit) -> Unit,
    private val onPickFolder: ((Uri?) -> Unit) -> Unit,
) {
    private val workers = Executors.newCachedThreadPool()
    private val transfers = ConcurrentHashMap<String, Progress>()
    private val saved = ConcurrentHashMap<String, String>()
    private val folders = ConcurrentHashMap<String, Uri>()

    @JavascriptInterface
    fun enqueue(url: String, filename: String, headersJson: String): String =
        start { progress -> fetchInto(url, headersJson, progress) { copy -> writeToDownloads(filename, copy) } }

    @JavascriptInterface
    fun saveAs(url: String, filename: String, headersJson: String): String =
        startPicked(filename) { progress, target -> fetchInto(url, headersJson, progress) { copy -> writeToUri(target, copy) } }

    @JavascriptInterface
    fun pickFolder(): String {
        val progress = track()
        activity.runOnUiThread {
            onPickFolder { folder ->
                if (folder != null) folders[progress.id] = folder
                settle(progress, if (folder != null) "done" else "cancelled")
            }
        }
        return progress.id
    }

    @JavascriptInterface
    fun saveInto(folder: String, url: String, filename: String, headersJson: String): String =
        start { progress -> fetchInto(url, headersJson, progress) { copy -> writeToFolder(folders.getValue(folder), filename, copy) } }

    @JavascriptInterface
    fun forgetFolder(folder: String) {
        folders.remove(folder)
    }

    fun receive(filename: String, input: InputStream, total: Long): String =
        start { progress ->
            progress.total = total
            input.use { stream -> writeToDownloads(filename) { out -> pump(stream, out, progress, null) } }
        }

    @JavascriptInterface
    fun saveData(filename: String, base64: String): String =
        start { writeToDownloads(filename) { out -> out.write(Base64.decode(base64, Base64.NO_WRAP)) } }

    @JavascriptInterface
    fun saveDataAs(filename: String, base64: String): String =
        startPicked(filename) { _, target -> writeToUri(target) { out -> out.write(Base64.decode(base64, Base64.NO_WRAP)) } }

    private fun track(): Progress {
        val progress = Progress(UUID.randomUUID().toString())
        transfers[progress.id] = progress
        return progress
    }

    private fun start(work: (Progress) -> String?): String {
        val progress = track()
        workers.execute { finish(progress, runCatching { work(progress) }.getOrNull()) }
        return progress.id
    }

    private fun startPicked(filename: String, work: (Progress, Uri) -> String?): String {
        val progress = track()
        activity.runOnUiThread {
            onSaveAs(filename) { target ->
                if (target == null) settle(progress, "cancelled")
                else workers.execute { finish(progress, runCatching { work(progress, target) }.getOrNull()) }
            }
        }
        return progress.id
    }

    private fun finish(progress: Progress, target: String?) {
        if (target != null) remember(progress.id, target)
        settle(progress, if (target != null) "done" else "failed")
    }

    private fun settle(progress: Progress, status: String) {
        progress.status = status
        transfers.remove(progress.id)
        report(progress)
    }

    @JavascriptInterface
    fun openSaved(id: String): Boolean {
        val target = saved[id] ?: return false
        return viewSaved(target)
    }

    @JavascriptInterface
    fun cancel(id: String) {
        transfers.remove(id)?.cancelled = true
    }

    private fun report(progress: Progress) {
        val percent = transferPercent(progress.bytes, progress.total)
        if (progress.status == "active" && percent == progress.shown) return
        progress.shown = percent
        val payload = transferState(progress.status, progress.bytes, progress.total).put("id", progress.id)
        activity.runOnUiThread {
            webView()?.evaluateJavascript("window.__cconnectDownload && window.__cconnectDownload($payload)", null)
        }
    }

    @JavascriptInterface
    fun share(url: String, filename: String, headersJson: String): String =
        start { progress -> cacheFrom(url, filename, headersJson, progress)?.also { sendFile(File(it), filename) } }

    @JavascriptInterface
    fun open(url: String, filename: String, headersJson: String): String =
        start { progress -> cacheFrom(url, filename, headersJson, progress)?.also { openFile(File(it), filename) } }

    @JavascriptInterface
    fun shareData(filename: String, base64: String) {
        workers.execute {
            val file = cacheData(filename, base64) ?: return@execute
            sendFile(file, filename)
        }
    }

    @JavascriptInterface
    fun shareText(text: String) {
        choose(Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, text)
        })
    }

    @JavascriptInterface
    fun copyImage(base64: String): Boolean = runCatching {
        val folder = File(activity.cacheDir, CLIPBOARD_FOLDER).apply { deleteRecursively(); mkdirs() }
        val file = File(folder, "$CLIPBOARD_LABEL-${System.currentTimeMillis()}.png").apply { writeBytes(Base64.decode(base64, Base64.NO_WRAP)) }
        activity.getSystemService(ClipboardManager::class.java)
            .setPrimaryClip(ClipData.newUri(activity.contentResolver, CLIPBOARD_LABEL, sharedUri(file)))
    }.isSuccess

    @JavascriptInterface
    fun openData(filename: String, base64: String) {
        workers.execute {
            val file = cacheData(filename, base64) ?: return@execute
            openFile(file, filename)
        }
    }

    private fun cacheData(filename: String, base64: String): File? = runCatching {
        dedup(File(activity.cacheDir, CACHE_FOLDER), filename).apply { writeBytes(Base64.decode(base64, Base64.NO_WRAP)) }
    }.getOrNull()

    private fun openFile(file: File, filename: String) {
        if (!viewFile(file, filename)) sendFile(file, filename)
    }

    private fun writeToUri(target: Uri, copy: (OutputStream) -> Unit): String? =
        activity.contentResolver.openOutputStream(target)?.use { out ->
            copy(out)
            target.toString()
        }

    private fun writeToFolder(folder: Uri, filename: String, copy: (OutputStream) -> Unit): String? {
        val resolver = activity.contentResolver
        val parent = DocumentsContract.buildDocumentUriUsingTree(folder, DocumentsContract.getTreeDocumentId(folder))
        val target = DocumentsContract.createDocument(resolver, parent, mimeOf(filename), filename) ?: return null
        return try {
            writeToUri(target, copy)
        } catch (error: Throwable) {
            DocumentsContract.deleteDocument(resolver, target)
            throw error
        }
    }

    private fun fetchInto(
        url: String,
        headersJson: String,
        progress: Progress,
        write: ((OutputStream) -> Unit) -> String?,
    ): String? {
        val connection = connect(url, headersJson)
        progress.total = connection.contentLengthLong
        return connection.inputStream.use { stream -> write { out -> pump(stream, out, progress, connection.url.host) } }
    }

    private fun remember(id: String, target: String) {
        if (saved.size >= SAVED_LIMIT) saved.keys.take(saved.size - SAVED_LIMIT + 1).forEach(saved::remove)
        saved[id] = target
    }

    private fun viewSaved(target: String): Boolean = runCatching {
        val uri = if (target.startsWith("content://")) Uri.parse(target) else sharedUri(File(target))
        activity.contentResolver.openFileDescriptor(uri, "r")?.close() ?: return false
        view(uri, activity.contentResolver.getType(uri) ?: mimeOf(target))
    }.getOrDefault(false)

    private fun view(uri: Uri, type: String): Boolean = runCatching {
        val view = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, type)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        activity.startActivity(view)
        true
    }.getOrDefault(false)

    private fun choose(send: Intent) {
        runCatching { activity.startActivity(Intent.createChooser(send, null).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }

    private fun pump(stream: InputStream, out: OutputStream, progress: Progress, host: String?) {
        val buffer = ByteArray(BUFFER_SIZE)
        while (true) {
            if (progress.cancelled) throw InterruptedException()
            val read = stream.read(buffer)
            if (read < 0) break
            out.write(buffer, 0, read)
            progress.bytes += read
            host?.let(LinkPulse::beat)
            report(progress)
        }
    }

    private fun sendFile(file: File, filename: String) {
        runCatching {
            choose(Intent(Intent.ACTION_SEND).apply {
                type = mimeOf(filename)
                putExtra(Intent.EXTRA_STREAM, sharedUri(file))
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            })
        }
    }

    private fun viewFile(file: File, filename: String): Boolean = view(sharedUri(file), mimeOf(filename))

    private fun sharedUri(file: File): Uri =
        FileProvider.getUriForFile(activity, "${activity.packageName}.fileprovider", file)

    private fun cacheFrom(url: String, filename: String, headersJson: String, progress: Progress): String? {
        val file = dedup(File(activity.cacheDir, CACHE_FOLDER), filename)
        return fetchInto(url, headersJson, progress) { copy ->
            file.outputStream().use(copy)
            file.absolutePath
        }
    }

    private fun connect(url: String, headersJson: String) = (URL(url).openConnection() as HttpURLConnection).apply {
        headersOf(headersJson).forEach { (name, value) -> setRequestProperty(name, value) }
        setRequestProperty("Accept-Encoding", "identity")
        connectTimeout = 30_000
        readTimeout = 30_000
    }

    private fun writeToDownloads(filename: String, copy: (OutputStream) -> Unit): String? = runCatching {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, filename)
                put(MediaStore.Downloads.MIME_TYPE, mimeOf(filename))
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val resolver = activity.contentResolver
            val target = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
            try {
                resolver.openOutputStream(target)?.use(copy) ?: return null
            } catch (error: Throwable) {
                resolver.delete(target, null, null)
                throw error
            }
            values.clear()
            values.put(MediaStore.Downloads.IS_PENDING, 0)
            resolver.update(target, values, null, null)
            return target.toString()
        }
        val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS).apply { mkdirs() }
        val file = dedup(dir, filename)
        file.outputStream().use(copy)
        file.absolutePath
    }.getOrNull()

    private fun headersOf(json: String): Map<String, String> = runCatching {
        val parsed = JSONObject(json)
        parsed.keys().asSequence().associateWith { parsed.getString(it) }
    }.getOrDefault(emptyMap())

    private fun dedup(dir: File, name: String): File {
        dir.mkdirs()
        var target = File(dir, name)
        if (!target.exists()) return target
        val stem = name.substringBeforeLast('.', name)
        val extension = name.substringAfterLast('.', "").let { if (it.isEmpty()) "" else ".$it" }
        var index = 1
        while (target.exists()) {
            target = File(dir, "$stem ($index)$extension")
            index++
        }
        return target
    }
}
