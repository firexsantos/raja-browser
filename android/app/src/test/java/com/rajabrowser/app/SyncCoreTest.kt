package com.rajabrowser.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File

/** Uji kompatibilitas dengan raja/sync.py (fixture dibuat oleh kode Python desktop). */
class SyncCoreTest {
    private fun res(name: String) = javaClass.classLoader!!.getResource(name)!!.readBytes()
    private val ref = JSONObject(String(res("py_ref.json")))

    @Test fun decryptsBlobFromDesktop() {
        val d = SyncCore.decryptBlob(res("py_blob.enc"), "rahasia-uji-123")
        val b = d.getJSONArray("bookmarks").getJSONObject(0)
        assertEquals("Contoh — ünïcödé 👑", b.getString("title"))
        assertEquals("Bilah bookmark", b.getString("folder"))
        assertEquals("s3cr3t\"\\/", d.getJSONArray("passwords").getJSONObject(0).getString("password"))
        assertEquals("dark", d.getJSONObject("settings").getJSONObject("data").getJSONObject("theme").getString("mode"))
    }

    @Test fun wrongPassphraseIsRejected() {
        try { SyncCore.decryptBlob(res("py_blob.enc"), "salah"); fail("harus gagal") }
        catch (_: SyncCore.WrongPassphrase) { }
    }

    @Test fun encryptsBlobForDesktop() {
        val data = JSONObject().put("bookmarks", JSONArray().put(JSONObject().put("url", "https://hp.id/").put("title", "Dari HP 📱").put("added", 1)))
        val raw = SyncCore.encryptBlob(data, "rahasia-uji-123", SyncCore.blobSalt(res("py_blob.enc")))
        File(System.getProperty("java.io.tmpdir"), "kotlin_blob.enc").writeBytes(raw)
        // bisa dibuka lagi oleh Kotlin, dan salt dipertahankan
        assertEquals("Dari HP 📱", SyncCore.decryptBlob(raw, "rahasia-uji-123").getJSONArray("bookmarks").getJSONObject(0).getString("title"))
        assertTrue(SyncCore.blobSalt(raw)!!.contentEquals(SyncCore.blobSalt(res("py_blob.enc"))!!))
        // header harus byte-identik dengan buatan desktop (server memeriksa awalannya)
        assertEquals(String(res("py_blob.enc")).substringBefore("\n"), String(raw).substringBefore("\n"))
    }

    @Test fun authKeyMatchesDesktop() {
        assertEquals(ref.getString("auth_key"), SyncCore.authKey("Password!1", "Firman"))
    }

    @Test fun mergeMatchesDesktop() {
        val m = ref.getJSONObject("merge")
        val r = SyncCore.mergeItems(SyncCore.list(m.getJSONArray("local")), SyncCore.list(m.getJSONArray("remote")),
            SyncCore::bkey, SyncCore::bstamp, SyncCore.tombs(m.getJSONObject("tomb_local")),
            SyncCore.tombs(m.getJSONObject("tomb_remote")), m.getLong("now"))
        val expect = SyncCore.list(m.getJSONArray("items"))
        assertEquals(expect.map { it.toString() }, r.items.map { it.toString() })
        assertEquals(SyncCore.tombs(m.getJSONObject("tombs")), r.tombs)
    }

    @Test fun historyMergeMatchesDesktop() {
        val h = ref.getJSONObject("history")
        val out = SyncCore.mergeHistory(h.getJSONArray("local"), h.getJSONArray("remote"))
        assertEquals(h.getJSONArray("merged").toString(), out.toString())
    }
}
