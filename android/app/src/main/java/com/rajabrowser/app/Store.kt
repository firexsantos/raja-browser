package com.rajabrowser.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.SecureRandom

/** Penyimpanan bookmark & riwayat (JSON di penyimpanan internal aplikasi).
 *  Bookmark disimpan dalam format desktop {id,url,title,folder,added,updated?} agar bisa disinkronkan
 *  tanpa kehilangan field (mis. folder dari desktop). */
object Store {
    data class Entry(val url: String, val title: String, val time: Long)

    const val MOBILE_FOLDER = "Ponsel"
    private lateinit var dir: File
    private val bms = ArrayList<JSONObject>()
    val history = ArrayList<Entry>()
    private const val MAX_HISTORY = 3000
    private var loaded = false

    /** true bila file ada tetapi gagal dibaca — sinkronisasi tidak boleh menganggapnya "kosong". */
    var bookmarksBroken = false; private set
    var historyBroken = false; private set

    /** Naik setiap ada perubahan — sinkronisasi memakai ini untuk mendeteksi perubahan di tengah jalan. */
    var bookmarksRev = 0L; private set
    var historyRev = 0L; private set

    fun init(ctx: Context) {
        if (loaded) return
        dir = ctx.filesDir
        loadBookmarks(); loadHistory(); loaded = true
    }

    private fun file(name: String) = File(dir, name)
    private fun newId() = (1..12).map { "0123456789abcdef"[SecureRandom().nextInt(16)] }.joinToString("")
    private fun nowSec() = System.currentTimeMillis() / 1000

    // ---------------------------------------------------------------- muat/simpan
    private fun loadBookmarks() {
        bms.clear(); bookmarksBroken = false
        val f = file("bookmarks.json"); if (!f.exists()) return
        try {
            val arr = JSONArray(f.readText())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                if (!o.has("added") && o.has("time")) {          // format lama (v0.9.7): {url,title,time ms}
                    bms.add(JSONObject().put("id", newId()).put("url", o.getString("url"))
                        .put("title", o.optString("title")).put("folder", MOBILE_FOLDER).put("added", o.optLong("time") / 1000))
                } else bms.add(o)
            }
        } catch (_: Exception) { bookmarksBroken = true }
    }

    private fun loadHistory() {
        history.clear(); historyBroken = false
        val f = file("history.json"); if (!f.exists()) return
        try {
            val arr = JSONArray(f.readText())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                history.add(Entry(o.getString("url"), o.optString("title"), o.optLong("time")))
            }
        } catch (_: Exception) { historyBroken = true }
    }

    private fun write(name: String, text: String) {
        val tmp = file("$name.tmp"); tmp.writeText(text); tmp.renameTo(file(name))
    }

    private fun saveBookmarks() {
        bookmarksRev++
        if (bookmarksBroken) return
        try { write("bookmarks.json", JSONArray(bms).toString()) } catch (_: Exception) { }
    }

    private fun saveHistory() {
        historyRev++
        if (historyBroken) return
        try {
            val arr = JSONArray()
            history.forEach { e -> arr.put(JSONObject().put("url", e.url).put("title", e.title).put("time", e.time)) }
            write("history.json", arr.toString())
        } catch (_: Exception) { }
    }

    // ---------------------------------------------------------------- bookmark
    /** Untuk tampilan: terbaru di atas. */
    val bookmarks: List<Entry>
        get() = bms.map { Entry(it.optString("url"), it.optString("title").ifBlank { it.optString("url") }, SyncCore.bstamp(it) * 1000) }
            .sortedByDescending { it.time }

    fun isBookmarked(url: String) = bms.any { it.optString("url") == url }

    fun toggleBookmark(url: String, title: String): Boolean {
        val existing = bms.indexOfFirst { it.optString("url") == url }
        return if (existing >= 0) {
            bms.removeAt(existing); saveBookmarks(); false
        } else {
            bms.add(JSONObject().put("id", newId()).put("url", url).put("title", title.ifBlank { url })
                .put("folder", MOBILE_FOLDER).put("added", nowSec()))
            saveBookmarks(); true
        }
    }

    fun removeBookmark(url: String) { bms.removeAll { it.optString("url") == url }; saveBookmarks() }

    fun bookmarksSnapshot(): List<JSONObject> = bms.map { JSONObject(it.toString()) }
    fun replaceBookmarks(list: List<JSONObject>) { bms.clear(); bms.addAll(list); saveBookmarks() }

    // ---------------------------------------------------------------- riwayat
    fun addHistory(url: String, title: String) {
        if (url.isBlank() || url.startsWith("about:") || url.startsWith("data:")) return
        history.removeAll { it.url == url }
        history.add(0, Entry(url, title.ifBlank { url }, System.currentTimeMillis()))
        while (history.size > MAX_HISTORY) history.removeAt(history.size - 1)
        saveHistory()
    }

    fun removeHistory(url: String) { history.removeAll { it.url == url }; saveHistory() }
    fun clearHistory() { history.clear(); saveHistory() }

    /** Format desktop: [[url, judul, detik], ...] */
    fun historySnapshot(): JSONArray = JSONArray().also { a -> history.forEach { a.put(JSONArray().put(it.url).put(it.title).put(it.time / 1000)) } }

    fun replaceHistory(arr: JSONArray) {
        history.clear()
        for (i in 0 until minOf(arr.length(), MAX_HISTORY)) {
            val h = arr.optJSONArray(i) ?: continue
            history.add(Entry(h.optString(0), h.optString(1), h.optLong(2) * 1000))
        }
        saveHistory()
    }

    fun search(list: List<Entry>, q: String): List<Entry> {
        if (q.isBlank()) return list
        val needle = q.lowercase()
        return list.filter { it.url.lowercase().contains(needle) || it.title.lowercase().contains(needle) }
    }
}
