package com.rajabrowser.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Penyimpanan bookmark & riwayat sederhana (JSON di penyimpanan internal aplikasi). */
object Store {
    data class Entry(val url: String, val title: String, val time: Long)

    private lateinit var dir: File
    val bookmarks = ArrayList<Entry>()
    val history = ArrayList<Entry>()
    private const val MAX_HISTORY = 3000

    fun init(ctx: Context) {
        dir = ctx.filesDir
        load("bookmarks.json", bookmarks)
        load("history.json", history)
    }

    private fun file(name: String) = File(dir, name)

    private fun load(name: String, into: ArrayList<Entry>) {
        into.clear()
        val f = file(name)
        if (!f.exists()) return
        try {
            val arr = JSONArray(f.readText())
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                into.add(Entry(o.getString("url"), o.optString("title"), o.optLong("time")))
            }
        } catch (_: Exception) { }
    }

    private fun save(name: String, from: List<Entry>) {
        try {
            val arr = JSONArray()
            from.forEach { e ->
                arr.put(JSONObject().put("url", e.url).put("title", e.title).put("time", e.time))
            }
            file(name).writeText(arr.toString())
        } catch (_: Exception) { }
    }

    // ---------------------------------------------------------------- bookmark
    fun isBookmarked(url: String) = bookmarks.any { it.url == url }

    fun toggleBookmark(url: String, title: String): Boolean {
        val existing = bookmarks.indexOfFirst { it.url == url }
        return if (existing >= 0) {
            bookmarks.removeAt(existing); save("bookmarks.json", bookmarks); false
        } else {
            bookmarks.add(0, Entry(url, title.ifBlank { url }, System.currentTimeMillis()))
            save("bookmarks.json", bookmarks); true
        }
    }

    fun removeBookmark(url: String) {
        bookmarks.removeAll { it.url == url }; save("bookmarks.json", bookmarks)
    }

    // ---------------------------------------------------------------- riwayat
    fun addHistory(url: String, title: String) {
        if (url.isBlank() || url.startsWith("about:") || url.startsWith("data:")) return
        history.removeAll { it.url == url }
        history.add(0, Entry(url, title.ifBlank { url }, System.currentTimeMillis()))
        while (history.size > MAX_HISTORY) history.removeAt(history.size - 1)
        save("history.json", history)
    }

    fun removeHistory(url: String) {
        history.removeAll { it.url == url }; save("history.json", history)
    }

    fun clearHistory() { history.clear(); save("history.json", history) }

    fun search(list: List<Entry>, q: String): List<Entry> {
        if (q.isBlank()) return list
        val needle = q.lowercase()
        return list.filter { it.url.lowercase().contains(needle) || it.title.lowercase().contains(needle) }
    }
}
