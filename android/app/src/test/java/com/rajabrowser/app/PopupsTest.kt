package com.rajabrowser.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PopupsTest {
    @Test fun baseDomain() {
        assertEquals("detik.com", Popups.baseDomain("m.detik.com"))
        assertEquals("tokopedia.co.id", Popups.baseDomain("www.tokopedia.co.id"))
        assertEquals("ui.ac.id", Popups.baseDomain("scele.ui.ac.id"))
        assertEquals("github.io", Popups.baseDomain("a.github.io"))
        assertEquals("192.168.1.5", Popups.baseDomain("192.168.1.5"))
    }

    @Test fun rules() {
        // ketuk di sembarang tempat → situs iklan lain: blokir
        assertFalse(Popups.allow("filmku.xyz", "tracker-ads.top", tappedLink = false, blockedByList = false))
        // ketuk tautan target=_blank ke situs lain: izinkan
        assertTrue(Popups.allow("news.com", "wikipedia.org", tappedLink = true, blockedByList = false))
        // popup ke situs yang sama (mis. jendela login): izinkan
        assertTrue(Popups.allow("www.bank.co.id", "login.bank.co.id", tappedLink = false, blockedByList = false))
        // domain di daftar blokir selalu diblokir, walau lewat tautan
        assertFalse(Popups.allow("news.com", "popads.net", tappedLink = true, blockedByList = true))
        // popup tanpa alamat (ditulis skrip) hanya boleh dari ketukan tautan
        assertFalse(Popups.allow("a.com", null, tappedLink = false, blockedByList = false))
    }
}
