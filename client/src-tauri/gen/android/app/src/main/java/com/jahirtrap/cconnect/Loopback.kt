package com.jahirtrap.cconnect

import android.net.Uri
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.OutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

private const val HOST = "127.0.0.1"
private const val BACKLOG = 32
internal const val COPY_BUFFER = 64 * 1024

internal class Reply(private val output: OutputStream) {
    fun send(status: Int, type: String = "text/plain", length: Long = 0, body: (OutputStream) -> Unit = {}) {
        head(status, type, "Content-Length: $length")
        body(output)
        output.flush()
    }

    fun stream(type: String, body: (OutputStream) -> Unit) {
        head(200, type, "Transfer-Encoding: chunked")
        BufferedOutputStream(Chunks(output), COPY_BUFFER).let {
            body(it)
            it.flush()
        }
        output.write("0\r\n\r\n".toByteArray(Charsets.US_ASCII))
        output.flush()
    }

    private fun head(status: Int, type: String, size: String) {
        val lines = "HTTP/1.1 $status ${if (status == 200) "OK" else "Error"}\r\n" +
            "Content-Type: $type\r\n$size\r\nCache-Control: no-store\r\n" +
            "Access-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n"
        output.write(lines.toByteArray(Charsets.US_ASCII))
    }
}

private class Chunks(private val output: OutputStream) : OutputStream() {
    override fun write(byte: Int) = write(byteArrayOf(byte.toByte()), 0, 1)

    override fun write(bytes: ByteArray, offset: Int, count: Int) {
        if (count == 0) return
        output.write("${count.toString(16)}\r\n".toByteArray(Charsets.US_ASCII))
        output.write(bytes, offset, count)
        output.write("\r\n".toByteArray(Charsets.US_ASCII))
    }

    override fun flush() = output.flush()
}

internal class Loopback(private val answer: (Uri, Reply) -> Unit) {
    val workers: ExecutorService = Executors.newCachedThreadPool()
    private val server by lazy { ServerSocket(0, BACKLOG, InetAddress.getByName(HOST)).also(::listen) }

    fun url(path: String): String = "http://$HOST:${server.localPort}/$path"

    private fun listen(socket: ServerSocket) {
        Thread {
            while (!socket.isClosed) {
                val client = runCatching { socket.accept() }.getOrNull() ?: continue
                workers.execute { runCatching { client.use(::serve) } }
            }
        }.apply { isDaemon = true }.start()
    }

    private fun serve(client: Socket) {
        val input = BufferedInputStream(client.getInputStream())
        val line = readLine(input) ?: return
        while (readLine(input)?.isNotEmpty() == true) Unit
        val parts = line.split(" ")
        val reply = Reply(BufferedOutputStream(client.getOutputStream(), COPY_BUFFER))
        if (parts.size < 2 || parts[0] != "GET") reply.send(405) else answer(Uri.parse("http://$HOST${parts[1]}"), reply)
    }

    private fun readLine(input: BufferedInputStream): String? {
        val line = StringBuilder()
        while (true) {
            val next = input.read()
            if (next < 0) return if (line.isEmpty()) null else line.toString()
            if (next == '\n'.code) return line.toString().trimEnd('\r')
            line.append(next.toChar())
        }
    }
}
