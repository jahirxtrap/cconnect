package com.jahirtrap.cconnect

import android.content.res.AssetFileDescriptor
import android.os.ParcelFileDescriptor
import android.system.ErrnoException
import android.system.Os
import android.system.OsConstants
import org.json.JSONObject
import java.io.FileDescriptor
import java.io.InputStream
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

private const val CONTENT_TYPE = "application/octet-stream"

private class Span(private val source: FileDescriptor, private var at: Long, private val end: Long) : InputStream() {
    override fun read(): Int {
        val one = ByteArray(1)
        return if (read(one, 0, 1) < 0) -1 else one[0].toInt() and 0xff
    }

    override fun read(bytes: ByteArray, offset: Int, count: Int): Int {
        if (count == 0) return 0
        if (at >= end) return -1
        val got = try {
            Os.pread(source, bytes, offset, minOf(count.toLong(), end - at).toInt(), at)
        } catch (failure: ErrnoException) {
            throw failure.rethrowAsIOException()
        }
        if (got <= 0) return -1
        at += got
        return got
    }
}

internal class ReceivedFile(private val descriptor: ParcelFileDescriptor, private val start: Long, val size: Long) {
    fun open(): InputStream = Span(descriptor.fileDescriptor, start, start + size)

    fun close() = descriptor.close()
}

internal object ReceivedFiles {
    private val kept = ConcurrentHashMap<String, ReceivedFile>()
    private val passing = ConcurrentHashMap<String, InputStream>()

    private val server = Loopback { target, reply ->
        val id = target.lastPathSegment.orEmpty()
        val file = kept[id]
        val input = file?.open() ?: passing.remove(id)
        when {
            input == null -> reply.send(404)
            file == null -> input.use { reply.stream(CONTENT_TYPE) { output -> it.copyTo(output, COPY_BUFFER) } }
            else -> reply.send(200, CONTENT_TYPE, file.size) { output -> input.copyTo(output, COPY_BUFFER) }
        }
    }

    fun offer(source: AssetFileDescriptor): JSONObject {
        val id = UUID.randomUUID().toString()
        val offered = JSONObject().put("url", server.url(id))
        val size = readableAgain(source)
        if (size <= 0) {
            passing[id] = source.createInputStream()
            return offered
        }
        kept[id] = ReceivedFile(source.parcelFileDescriptor, source.startOffset, size)
        return offered.put("id", id).put("size", size)
    }

    fun find(id: String): ReceivedFile? = kept[id]

    fun release(id: String) {
        kept.remove(id)?.close()
    }

    private fun readableAgain(source: AssetFileDescriptor): Long = runCatching {
        Os.lseek(source.fileDescriptor, 0, OsConstants.SEEK_CUR)
        if (source.declaredLength >= 0) source.declaredLength else Os.fstat(source.fileDescriptor).st_size - source.startOffset
    }.getOrDefault(0)
}
