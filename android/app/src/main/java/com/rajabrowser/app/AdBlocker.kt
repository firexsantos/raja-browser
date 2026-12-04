package com.rajabrowser.app

import android.content.Context
import java.io.ByteArrayInputStream
import android.webkit.WebResourceResponse
import kotlin.concurrent.thread

/** Pemblokir iklan & pelacak tingkat jaringan untuk WebView.
 *  Daftar domain dibundel di assets/adblock_hosts.txt (dari StevenBlack + EasyPrivacy). */
object AdBlocker {
    private val BUILTIN = setOf(
        "doubleclick.net", "googlesyndication.com", "googleadservices.com", "google-analytics.com",
        "googletagmanager.com", "googletagservices.com", "adservice.google.com", "facebook.net",
        "connect.facebook.net", "scorecardresearch.com", "quantserve.com", "taboola.com",
        "outbrain.com", "criteo.com", "adnxs.com", "rubiconproject.com", "pubmatic.com",
        "amazon-adsystem.com", "hotjar.com", "mixpanel.com", "segment.io", "adsrvr.org",
        "moatads.com", "bat.bing.com", "adsterra.com", "monetag.com", "galaksion.com", "ads.linkedin.com", "analytics.tiktok.com", "clarity.ms"
    )

    @Volatile private var domains: Set<String> = BUILTIN
    @Volatile var enabled: Boolean = true
    private val empty = WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))

    fun load(ctx: Context) {
        thread(isDaemon = true) {
            try {
                val set = HashSet<String>(140000)
                set.addAll(BUILTIN)
                ctx.assets.open("adblock_hosts.txt").bufferedReader().useLines { lines ->
                    lines.forEach { l -> if (l.isNotEmpty() && l[0] != '#') set.add(l.trim()) }
                }
                domains = set
            } catch (_: Exception) { }
        }
    }

    fun count(): Int = domains.size

    /** True bila host (atau domain induknya) ada dalam daftar blokir. */
    fun isBlocked(host: String?): Boolean {
        if (!enabled || host.isNullOrEmpty()) return false
        val h = host.lowercase()
        if (domains.contains(h)) return true
        var i = h.indexOf('.')
        while (i >= 0 && i < h.length - 1) {
            if (domains.contains(h.substring(i + 1))) return true
            i = h.indexOf('.', i + 1)
        }
        return false
    }

    /** Response kosong untuk permintaan yang diblokir, atau null untuk diteruskan. */
    fun intercept(pageHost: String?, reqHost: String?): WebResourceResponse? {
        if (!enabled || reqHost == null) return null
        // jangan blokir permintaan ke domain situs itu sendiri
        if (pageHost != null && (reqHost == pageHost || pageHost.endsWith(".$reqHost") || reqHost.endsWith(".$pageHost"))) return null
        return if (isBlocked(reqHost)) empty else null
    }
}
