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
}
