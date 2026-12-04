package com.rajabrowser.app

import android.content.Context
import android.webkit.JavascriptInterface
import android.webkit.WebView
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap
import kotlin.concurrent.thread

/** Fitur tambahan berbasis skrip (dipakai ulang dari versi desktop):
 *  iklan YouTube, SponsorBlock, banner cookie, kecepatan video, reader mode. */
object Addons {
    private val js = HashMap<String, String>()
    private val SB_CATEGORIES = listOf("sponsor", "selfpromo", "interaction", "intro", "outro", "preview", "music_offtopic")
    private val sbCache = ConcurrentHashMap<String, String>()
    private val videoId = Regex("^[\\w-]{6,20}$")

    fun load(ctx: Context) {
        for (name in listOf("youtube_adblock", "sponsorblock", "cookie_banners", "video_speed", "reader_extract", "passwords", "ai_inject", "pull_refresh")) {
            js[name] = try { ctx.assets.open("js/$name.js").bufferedReader().readText() } catch (_: Exception) { "" }
        }
    }

    fun script(name: String) = js[name] ?: ""

    val documentStartSupported: Boolean
        get() = WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)

    /** Pasang pemblokir iklan YouTube sedini mungkin (sebelum skrip halaman jalan). */
    fun installDocumentStart(wv: WebView): ScriptHandler? {
        if (!Prefs.ytAdblock || !documentStartSupported) return null
        return try {
            WebViewCompat.addDocumentStartJavaScript(wv, script("youtube_adblock"), setOf("https://youtube.com", "https://*.youtube.com", "https://*.youtube-nocookie.com"))
        } catch (_: Exception) { null }
    }

    /** Skrip yang cukup dijalankan setelah halaman dimuat (semuanya aman bila diulang). */
    fun injectOnLoad(wv: WebView, started: Boolean) {
        val host = wv.url?.let { android.net.Uri.parse(it).host } ?: ""
        val yt = host == "youtube.com" || host.endsWith(".youtube.com")
        if (started) {
            // cadangan bila document-start tidak didukung WebView perangkat
            if (yt && Prefs.ytAdblock && !documentStartSupported) wv.evaluateJavascript(script("youtube_adblock"), null)
            return
        }
        if (yt && Prefs.ytAdblock && !documentStartSupported) wv.evaluateJavascript(script("youtube_adblock"), null)
        if (yt && Prefs.sponsorBlock) wv.evaluateJavascript(script("sponsorblock"), null)
        if (Prefs.cookieBanners) wv.evaluateJavascript(script("cookie_banners"), null)
        if (Prefs.videoSpeed) wv.evaluateJavascript(script("video_speed"), null)
    }

    fun setSpeed(wv: WebView, rate: Double) {
        if (!Prefs.videoSpeed) wv.evaluateJavascript(script("video_speed"), null)
        wv.evaluateJavascript("window.__rajaSetSpeed && window.__rajaSetSpeed($rate)", null)
    }

    /** Ambil segmen SponsorBlock (awalan hash SHA-256, jadi ID video tidak dikirim utuh). */
    fun sponsorSegments(id: String): String {
        sbCache[id]?.let { return it }
        var out = "[]"
        try {
            val prefix = MessageDigest.getInstance("SHA-256").digest(id.toByteArray())
                .joinToString("") { "%02x".format(it) }.substring(0, 4)
            val cats = URLEncoder.encode(JSONArray(SB_CATEGORIES).toString(), "UTF-8")
            val conn = URL("https://sponsor.ajay.app/api/skipSegments/$prefix?categories=$cats").openConnection() as HttpURLConnection
            conn.connectTimeout = 10000; conn.readTimeout = 10000
            conn.setRequestProperty("User-Agent", "RajaBrowser-Android")
            if (conn.responseCode == 200) {
                val arr = JSONArray(conn.inputStream.bufferedReader().readText())
                for (i in 0 until arr.length()) {
                    val item = arr.getJSONObject(i)
                    if (item.optString("videoID") != id) continue
                    val segs = item.optJSONArray("segments") ?: JSONArray()
                    val keep = JSONArray()
                    for (j in 0 until segs.length()) {
                        val s = segs.getJSONObject(j)
                        if (s.optString("actionType", "skip") == "skip") keep.put(s)
                    }
                    out = keep.toString()
                }
            }
            conn.disconnect()
        } catch (_: Exception) { }
        sbCache[id] = out
        return out
    }

    /** Jembatan JS → native, dipanggil skrip SponsorBlock lewat window.__rajaBridge. */
    class Bridge(private val wv: WebView) {
        @JavascriptInterface
        fun sponsorSegments(id: String) {
            if (!Prefs.sponsorBlock || !videoId.matches(id)) return
            thread(isDaemon = true) {
                val segs = sponsorSegments(id)
                wv.post { wv.evaluateJavascript("window.__rajaSB && window.__rajaSB(${JSONObject.quote(id)}, $segs)", null) }
            }
        }
    }
}
