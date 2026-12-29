package com.jahirtrap.cconnect

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import java.io.Closeable
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import okhttp3.Call
import okhttp3.Headers
import okhttp3.HttpUrl
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import org.json.JSONObject

private const val STALL_SECONDS = 30L
private const val OFFLINE_SECONDS = 60L
private const val ATTEMPTS = 3
private const val PARTIAL = 206
private const val WEAK = "W/"
private val IMPERSONAL = setOf("accept-encoding", "range", "referer", "user-agent")

internal object Http {
    val client by lazy { OkHttpClient() }

    val transfers by lazy {
        client.newBuilder()
            .protocols(listOf(Protocol.HTTP_1_1))
            .connectTimeout(STALL_SECONDS, TimeUnit.SECONDS)
            .readTimeout(STALL_SECONDS, TimeUnit.SECONDS)
            .addNetworkInterceptor(::withinOrigin)
            .build()
    }

    fun headersOf(json: String): Headers {
        val given = JSONObject(json)
        return Headers.Builder().apply {
            given.keys().forEach { addUnsafeNonAscii(it, given.getString(it).filterNot(Char::isISOControl)) }
        }.build()
    }

    private fun withinOrigin(chain: Interceptor.Chain): Response {
        val asked = chain.call().request()
        val hop = chain.request()
        if (hop.url.origin() == asked.url.origin()) return chain.proceed(hop)
        val personal = asked.headers.names().filterNot { it.lowercase() in IMPERSONAL }
        return chain.proceed(hop.newBuilder().apply { personal.forEach(::removeHeader) }.build())
    }

    private fun HttpUrl.origin() = Triple(scheme, host, port)
}

internal class Fetch(
    private val context: Context,
    private val url: String,
    private val headers: Headers = Headers.headersOf(),
) {
    @Volatile private var call: Call? = null
    @Volatile private var offline: CountDownLatch? = null
    @Volatile private var cancelled = false

    fun cancel() {
        cancelled = true
        offline?.countDown()
        call?.cancel()
    }

    fun open(from: Long = 0): Opened {
        val answer = ask(from)
        if (from > 0 && answer.code != PARTIAL) {
            answer.close()
            return open()
        }
        if (!answer.isSuccessful) {
            answer.close()
            throw IOException("$url answered ${answer.code}")
        }
        return Opened(answer, from)
    }

    fun into(file: File) = open().use { opened -> file.outputStream().use { opened.copyTo(it) } }

    private fun ask(from: Long): Response {
        val request = Request.Builder().url(url).headers(headers).header("Accept-Encoding", "identity")
        if (from > 0) request.header("Range", "bytes=$from-")
        val asking = Http.transfers.newCall(request.build())
        call = asking
        if (cancelled) asking.cancel()
        return asking.execute()
    }

    private fun awaitNetwork() {
        val latch = CountDownLatch(1)
        offline = latch
        if (cancelled) return
        val connectivity = context.getSystemService(ConnectivityManager::class.java)
        val back = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) = latch.countDown()
        }
        connectivity.registerDefaultNetworkCallback(back)
        try {
            latch.await(OFFLINE_SECONDS, TimeUnit.SECONDS)
        } finally {
            connectivity.unregisterNetworkCallback(back)
        }
    }

    inner class Opened(private var answer: Response, val start: Long) : Closeable {
        val total = answer.body.contentLength().let { if (it < 0) it else start + it }
        private val version = versionOf(answer)

        fun copyTo(out: OutputStream, onRead: (Int, String) -> Unit = { _, _ -> }) {
            val buffer = ByteArray(COPY_BUFFER)
            var at = start
            var moved = true
            while (true) {
                val read = try {
                    answer.body.byteStream().read(buffer)
                } catch (lost: IOException) {
                    if (!moved) throw lost
                    resume(at, lost)
                    moved = false
                    continue
                }
                if (read < 0) return
                out.write(buffer, 0, read)
                at += read
                moved = true
                onRead(read, answer.request.url.host)
            }
        }

        override fun close() = answer.close()

        private fun resume(at: Long, lost: IOException) {
            answer.close()
            if (total < 0) throw lost
            repeat(ATTEMPTS) {
                awaitNetwork()
                if (cancelled) throw lost
                val next = runCatching { ask(at) }.getOrNull() ?: return@repeat
                answer = next
                if (follows(next, at)) return
                throw lost
            }
            throw lost
        }

        private fun follows(next: Response, at: Long) =
            (if (at > 0) next.code == PARTIAL else next.isSuccessful) &&
                next.body.contentLength() == total - at && versionOf(next) == version

        private fun versionOf(answer: Response) = answer.header("ETag")?.removePrefix(WEAK) ?: answer.header("Last-Modified")
    }
}
