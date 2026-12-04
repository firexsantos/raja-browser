package com.rajabrowser.app

import android.content.Context
import android.content.SharedPreferences

/** Pengaturan fitur (disimpan di SharedPreferences). Semua aktif secara bawaan. */
object Prefs {
    private lateinit var sp: SharedPreferences

    fun init(ctx: Context) {
        if (!::sp.isInitialized) sp = ctx.getSharedPreferences("raja", Context.MODE_PRIVATE)
    }

    private fun get(key: String) = sp.getBoolean(key, true)
    private fun set(key: String, v: Boolean) = sp.edit().putBoolean(key, v).apply()

    var adblock: Boolean get() = get("adblock"); set(v) = set("adblock", v)
    var ytAdblock: Boolean get() = get("yt_adblock"); set(v) = set("yt_adblock", v)
    var sponsorBlock: Boolean get() = get("sponsorblock"); set(v) = set("sponsorblock", v)
    var cookieBanners: Boolean get() = get("cookie_banners"); set(v) = set("cookie_banners", v)
    var videoSpeed: Boolean get() = get("video_speed"); set(v) = set("video_speed", v)
    var popupBlock: Boolean get() = get("popup_block"); set(v) = set("popup_block", v)
    var pullToRefresh: Boolean get() = get("pull_refresh"); set(v) = set("pull_refresh", v)
    var autoUpdate: Boolean get() = get("auto_update"); set(v) = set("auto_update", v)
    var remoteDebug: Boolean get() = sp.getBoolean("remote_debug", false); set(v) = set("remote_debug", v)

    /** Mesin pencari (bawaan Google). */
    val engines = linkedMapOf(
        "Google" to "https://www.google.com/search?q=%s",
        "Bing" to "https://www.bing.com/search?q=%s",
        "DuckDuckGo" to "https://duckduckgo.com/?q=%s",
        "Brave" to "https://search.brave.com/search?q=%s",
        "Ecosia" to "https://www.ecosia.org/search?q=%s",
    )
    var searchEngine: String
        get() = sp.getString("search_engine", "Google").takeIf { it in engines } ?: "Google"
        set(v) = sp.edit().putString("search_engine", v).apply()
    val searchTemplate: String get() = engines[searchEngine]!!

    /** Container (profil terpisah dengan cookie sendiri), mirip versi desktop. */
    var containers: List<String>
        get() = try {
            val a = org.json.JSONArray(sp.getString("containers", null) ?: return listOf("Pribadi", "Kerja", "Belanja", "Sosial"))
            (0 until a.length()).map { a.getString(it) }
        } catch (_: Exception) { listOf("Pribadi", "Kerja", "Belanja", "Sosial") }
        set(v) = sp.edit().putString("containers", org.json.JSONArray(v).toString()).apply()
}
