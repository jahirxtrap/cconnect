package com.jahirtrap.cconnect

import java.io.InputStream
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

internal object ReceivedFiles {
    private val waiting = ConcurrentHashMap<String, InputStream>()

    private val server = Loopback { target, reply ->
        val input = target.lastPathSegment?.let(waiting::remove)
        if (input == null) reply.send(404)
        else input.use { reply.stream("application/octet-stream") { output -> it.copyTo(output, COPY_BUFFER) } }
    }

    fun offer(input: InputStream): String {
        val token = UUID.randomUUID().toString()
        waiting[token] = input
        return server.url(token)
    }
}
