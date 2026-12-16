package com.jahirtrap.cconnect

import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentResolver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.webkit.JavascriptInterface
import android.webkit.MimeTypeMap
import android.webkit.WebView
import androidx.core.content.IntentCompat
import androidx.core.view.ContentInfoCompat
import androidx.core.view.OnReceiveContentListener
import androidx.core.view.ViewCompat
import androidx.core.view.inputmethod.EditorInfoCompat
import androidx.core.view.inputmethod.InputConnectionCompat
import org.json.JSONArray
import org.json.JSONObject

class PastedContent(private val webView: WebView) : OnReceiveContentListener {

    companion object {
        val MIME_TYPES = arrayOf("image/*", "video/*", "audio/*", "text/*", "application/*")

        @JvmStatic
        fun inputConnection(view: View, connection: InputConnection?, outAttrs: EditorInfo): InputConnection? {
            EditorInfoCompat.setContentMimeTypes(outAttrs, MIME_TYPES)
            RawKeys.shape(view, outAttrs)
            if (connection == null) return null
            return InputConnectionCompat.createWrapper(view, connection, outAttrs)
        }

        fun encode(context: Context, clip: ClipData): String =
            encode(context, (0 until clip.itemCount).mapNotNull { clip.getItemAt(it).uri?.takeIf { uri -> foreign(context, uri) } })

        fun shared(context: Context, intent: Intent): String? {
            val uris = when (intent.action) {
                Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
                Intent.ACTION_SEND_MULTIPLE ->
                    IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
                Intent.ACTION_VIEW -> listOfNotNull(intent.data)
                else -> return null
            }
            val text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()
                ?: intent.getCharSequenceArrayListExtra(Intent.EXTRA_TEXT)?.joinToString("\n")
            val files = encode(context, uris.filter { foreign(context, it) })
            return if (text.isNullOrBlank() && files == "[]") null else held(text.orEmpty(), files)
        }

        private fun held(text: String, files: String): String =
            JSONObject().put("text", text).put("files", JSONArray(files)).toString()

        private fun foreign(context: Context, uri: Uri): Boolean {
            val authority = uri.authority ?: return false
            return uri.scheme == ContentResolver.SCHEME_CONTENT && '@' !in authority &&
                context.packageManager.resolveContentProvider(authority, 0)?.packageName != context.packageName
        }

        fun encode(context: Context, uris: List<Uri>): String {
            val files = JSONArray()
            for (uri in uris) read(context, uri)?.let { files.put(it) }
            return files.toString()
        }

        private fun read(context: Context, uri: Uri): JSONObject? = runCatching {
            val resolver: ContentResolver = context.contentResolver
            val mime = resolver.getType(uri) ?: "application/octet-stream"
            val bytes = resolver.openInputStream(uri)?.use { it.readBytes() } ?: return null
            JSONObject()
                .put("name", nameOf(context, uri, mime))
                .put("mime", mime)
                .put("data", Base64.encodeToString(bytes, Base64.NO_WRAP))
        }.getOrNull()

        private fun nameOf(context: Context, uri: Uri, mime: String): String {
            val display = runCatching {
                context.contentResolver
                    .query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            }.getOrNull()
            if (!display.isNullOrBlank()) return display
            val extension = MimeTypeMap.getSingleton().getExtensionFromMimeType(mime) ?: "bin"
            return "pasted-${System.currentTimeMillis()}.$extension"
        }
    }

    fun install() {
        ViewCompat.setOnReceiveContentListener(webView, MIME_TYPES, this)
        webView.addJavascriptInterface(this, "AndroidClipboard")
    }

    @JavascriptInterface
    fun read() {
        val context = webView.context
        val clip = (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).primaryClip
        val text = clip?.let {
            (0 until it.itemCount)
                .mapNotNull { index -> it.getItemAt(index).takeIf { item -> item.uri == null }?.coerceToText(context)?.toString() }
                .joinToString("\n")
        }.orEmpty()
        val held = held(text, clip?.let { encode(context, it) } ?: "[]")
        webView.post {
            webView.evaluateJavascript(
                "window.__cconnectClipboard && window.__cconnectClipboard(${JSONObject.quote(held)})",
                null,
            )
        }
    }

    override fun onReceiveContent(view: View, payload: ContentInfoCompat): ContentInfoCompat? {
        val split = payload.partition { item -> item.uri != null }
        val media = split.first ?: return split.second
        val json = encode(webView.context, media.clip)
        if (json != "[]") {
            webView.post {
                webView.evaluateJavascript(
                    "window.__cconnectPaste && window.__cconnectPaste(${JSONObject.quote(json)})",
                    null,
                )
            }
        }
        return split.second
    }
}
