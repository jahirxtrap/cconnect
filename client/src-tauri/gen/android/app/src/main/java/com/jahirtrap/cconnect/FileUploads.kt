package com.jahirtrap.cconnect

import android.os.SystemClock
import android.webkit.JavascriptInterface
import android.webkit.WebView
import okhttp3.Call
import okhttp3.Callback
import okhttp3.Headers.Companion.toHeaders
import okhttp3.MediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.Response
import okio.BufferedSink
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

private const val STALL_SECONDS = 60L
private const val REPORT_MS = 100L

private val client by lazy {
    OkHttpClient.Builder()
        .writeTimeout(STALL_SECONDS, TimeUnit.SECONDS)
        .readTimeout(STALL_SECONDS, TimeUnit.SECONDS)
        .build()
}

private class FileBody(private val file: ReceivedFile, private val onSent: (Long) -> Unit) : RequestBody() {
    override fun contentType(): MediaType? = null

    override fun contentLength(): Long = file.size

    override fun writeTo(sink: BufferedSink) {
        val input = file.open()
        val buffer = ByteArray(COPY_BUFFER)
        var sent = 0L
        var reported = 0L
        while (true) {
            val count = input.read(buffer)
            if (count < 0) return
            sink.write(buffer, 0, count)
            sent += count
            val now = SystemClock.elapsedRealtime()
            if (now - reported < REPORT_MS) continue
            reported = now
            onSent(sent)
        }
    }
}

class FileUploads(private val webView: WebView) {
    private val calls = ConcurrentHashMap<String, Call>()

    fun install() {
        webView.addJavascriptInterface(this, "AndroidFiles")
    }

    @JavascriptInterface
    fun upload(id: String, file: String, url: String, headers: String) {
        val call = runCatching {
            val body = FileBody(ReceivedFiles.find(file) ?: error("released")) { report(id) { put("sent", it) } }
            val given = JSONObject(headers)
            client.newCall(Request.Builder().url(url).headers(given.keys().asSequence().associateWith(given::getString).toHeaders()).put(body).build())
        }.getOrNull() ?: return report(id)
        calls[id] = call
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) = settle(id)

            override fun onResponse(call: Call, response: Response) {
                val answer = runCatching { response.use { it.body.string() } }.getOrNull()
                if (answer == null) settle(id) else settle(id) { put("status", response.code).put("body", answer) }
            }
        })
    }

    @JavascriptInterface
    fun cancel(id: String) {
        calls.remove(id)?.cancel()
    }

    @JavascriptInterface
    fun release(file: String) = ReceivedFiles.release(file)

    private fun settle(id: String, fields: JSONObject.() -> Unit = {}) {
        if (calls.remove(id) != null) report(id, fields)
    }

    private fun report(id: String, fields: JSONObject.() -> Unit = {}) {
        val payload = JSONObject().put("id", id).apply(fields)
        webView.post { webView.evaluateJavascript("window.__cconnectUpload && window.__cconnectUpload($payload)", null) }
    }
}
