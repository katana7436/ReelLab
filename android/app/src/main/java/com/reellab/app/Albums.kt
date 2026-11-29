package com.reellab.app

import android.content.ContentUris
import android.content.Context
import android.net.Uri
import android.provider.MediaStore
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** The phone's video albums (MediaStore "buckets") and uploading every video of one album to the PC. */
class Albums(private val ctx: Context) {
    data class Video(val uri: Uri, val name: String, val size: Long)

    private val collection: Uri = MediaStore.Video.Media.EXTERNAL_CONTENT_URI

    /** [{id, name, count, bytes}], biggest albums first. */
    fun list(): JSONArray {
        data class A(val name: String, var count: Int = 0, var bytes: Long = 0)
        val map = LinkedHashMap<String, A>()
        val proj = arrayOf(MediaStore.Video.Media.BUCKET_ID, MediaStore.Video.Media.BUCKET_DISPLAY_NAME, MediaStore.Video.Media.SIZE)
        ctx.contentResolver.query(collection, proj, null, null, null)?.use { c ->
            val iId = c.getColumnIndexOrThrow(MediaStore.Video.Media.BUCKET_ID)
            val iName = c.getColumnIndexOrThrow(MediaStore.Video.Media.BUCKET_DISPLAY_NAME)
            val iSize = c.getColumnIndexOrThrow(MediaStore.Video.Media.SIZE)
            while (c.moveToNext()) {
                val id = c.getString(iId) ?: continue
                val a = map.getOrPut(id) { A(c.getString(iName) ?: "Videos") }
                a.count++
                a.bytes += c.getLong(iSize)
            }
        }
        val out = JSONArray()
        map.entries.sortedByDescending { it.value.count }.forEach { (id, a) ->
            out.put(JSONObject().put("id", id).put("name", a.name).put("count", a.count).put("bytes", a.bytes))
        }
        return out
    }

    /** Every video in one album, oldest first (the order they were filmed). */
    fun videos(bucketId: String): List<Video> {
        val out = mutableListOf<Video>()
        val proj = arrayOf(MediaStore.Video.Media._ID, MediaStore.Video.Media.DISPLAY_NAME, MediaStore.Video.Media.SIZE)
        ctx.contentResolver.query(collection, proj, "${MediaStore.Video.Media.BUCKET_ID} = ?", arrayOf(bucketId),
            "${MediaStore.Video.Media.DATE_TAKEN} ASC")?.use { c ->
            val iId = c.getColumnIndexOrThrow(MediaStore.Video.Media._ID)
            val iName = c.getColumnIndexOrThrow(MediaStore.Video.Media.DISPLAY_NAME)
            val iSize = c.getColumnIndexOrThrow(MediaStore.Video.Media.SIZE)
            while (c.moveToNext()) {
                val id = c.getLong(iId)
                val uri = ContentUris.withAppendedId(collection, id)
                var size = c.getLong(iSize)
                if (size <= 0) size = try {
                    ctx.contentResolver.openAssetFileDescriptor(uri, "r")?.use { it.length } ?: 0L
                } catch (e: Exception) { 0L }
                // the id keeps two "VID_0001.mp4" from different folders apart
                if (size > 0) out.add(Video(uri, "${id}_${c.getString(iName) ?: "video.mp4"}", size))
            }
        }
        return out
    }

    /**
     * Sends every video of the album to the PC (skipping ones already there).
     * progress(bytesDone, bytesTotal, fileIndex, fileCount). Returns (sent, skipped). Throws with a readable message.
     */
    fun upload(base: String, cookie: String?, trip: String, bucketId: String, cancelled: () -> Boolean,
               progress: (Long, Long, Int, Int) -> Unit): Pair<Int, Int> {
        val vids = videos(bucketId)
        if (vids.isEmpty()) throw Exception("That album has no videos")
        val total = vids.sumOf { it.size }
        var done = 0L
        var sent = 0
        var skipped = 0
        fun q(s: String) = URLEncoder.encode(s, "UTF-8")
        for ((i, v) in vids.withIndex()) {
            if (cancelled()) throw Exception("Stopped")
            progress(done, total, i, vids.size)
            val has = try {
                val c = URL("$base/api/has?trip=${q(trip)}&kind=clip&name=${q(v.name)}&size=${v.size}").openConnection() as HttpURLConnection
                c.connectTimeout = 8000; c.readTimeout = 15000
                if (cookie != null) c.setRequestProperty("Cookie", cookie)
                val ok = c.responseCode == 200 && JSONObject(c.inputStream.bufferedReader().readText()).optBoolean("exists")
                c.disconnect(); ok
            } catch (e: Exception) { false }
            if (has) { skipped++; done += v.size; continue }
            val c = URL("$base/api/upload?trip=${q(trip)}&kind=clip&name=${q(v.name)}").openConnection() as HttpURLConnection
            c.requestMethod = "POST"
            c.doOutput = true
            c.connectTimeout = 10000; c.readTimeout = 120000
            c.setFixedLengthStreamingMode(v.size)            // stream: phone videos can be several GB
            c.setRequestProperty("Content-Type", "application/octet-stream")
            if (cookie != null) c.setRequestProperty("Cookie", cookie)
            val input = ctx.contentResolver.openInputStream(v.uri) ?: throw Exception("Can't read ${v.name}")
            input.use { inp ->
                c.outputStream.use { out ->
                    val buf = ByteArray(1 shl 16)
                    var last = 0L
                    while (true) {
                        if (cancelled()) { c.disconnect(); throw Exception("Stopped") }
                        val n = inp.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n)
                        done += n
                        if (done - last > (1 shl 20)) { last = done; progress(done, total, i, vids.size) }
                    }
                }
            }
            val code = c.responseCode
            val body = (if (code == 200) c.inputStream else c.errorStream)?.bufferedReader()?.readText() ?: ""
            c.disconnect()
            if (code != 200) throw Exception(try { JSONObject(body).optString("error") } catch (e: Exception) { "" }
                .ifEmpty { "the computer answered $code" } + " (${v.name})")
            sent++
        }
        progress(total, total, vids.size, vids.size)
        return sent to skipped
    }
}
