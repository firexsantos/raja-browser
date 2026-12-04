package com.rajabrowser.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdaterTest {
    @Test fun versionComparison() {
        assertTrue(Updater.isNewer("0.9.10", "0.9.9"))      // bukan perbandingan teks
        assertTrue(Updater.isNewer("v1.0.0", "0.9.99"))
        assertTrue(Updater.isNewer("0.10", "0.9.9"))
        assertFalse(Updater.isNewer("0.9.9", "0.9.9"))
        assertFalse(Updater.isNewer("0.9.8", "0.9.9"))
        assertFalse(Updater.isNewer("0.9.9", "0.9.9.0"))
    }
}
