package com.rajabrowser.app

/** Aturan pemblokir popup (Kotlin murni agar bisa diuji).
 *  Popup diizinkan bila pengguna mengetuk TAUTAN (target=_blank) atau tujuannya situs yang sama.
 *  Ketukan di sembarang tempat yang memicu window.open ke situs lain — pola iklan popup/popunder — diblokir. */
object Popups {
    private val SECOND_LEVEL = setOf("co", "com", "net", "org", "ac", "go", "or", "my", "web", "sch", "gov", "edu", "ne")

    /** Domain inti, mis. m.detik.com → detik.com, www.tokopedia.co.id → tokopedia.co.id. */
    fun baseDomain(host: String?): String? {
        val h = host?.lowercase()?.trimEnd('.')?.removePrefix("www.") ?: return null
        if (h.isEmpty()) return null
        if (h.all { it.isDigit() || it == '.' } || h.contains(':')) return h     // alamat IP
        val p = h.split('.')
        if (p.size >= 3 && p[p.size - 1].length == 2 && p[p.size - 2] in SECOND_LEVEL) return p.takeLast(3).joinToString(".")
        return p.takeLast(2).joinToString(".")
    }

    fun sameSite(a: String?, b: String?): Boolean {
        val x = baseDomain(a); val y = baseDomain(b)
        return x != null && x == y
    }

    /** true = izinkan popup ke [target]. */
    fun allow(openerHost: String?, target: String?, tappedLink: Boolean, blockedByList: Boolean): Boolean {
        if (blockedByList) return false
        if (target == null) return tappedLink
        return tappedLink || sameSite(openerHost, target)
    }
}
