package com.rajabrowser.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** Uji end-to-end HP (Kotlin) ⇄ server asli ⇄ desktop (raja/sync.py asli).
 *  Hanya jalan bila RAJA_SYNC_URL dan RAJA_PY diset (lihat scripts/test_android_sync.sh). */
class SyncE2ETest {
    private val url = System.getenv("RAJA_SYNC_URL")
    private val py = System.getenv("RAJA_PY")
    private val tmp = File(System.getProperty("java.io.tmpdir"), "raja-e2e-" + System.nanoTime()).apply { mkdirs() }

    private class R(val code: Int, val body: ByteArray, val etag: String?)
    private fun api(method: String, path: String, token: String? = null, json: JSONObject? = null, raw: ByteArray? = null, ifMatch: String? = null): R {
        val c = URL(url!!.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        token?.let { c.setRequestProperty("Authorization", "Bearer $it") }
        ifMatch?.let { c.setRequestProperty("If-Match", it) }
        val data = raw ?: json?.toString()?.toByteArray()
        if (data != null) { c.doOutput = true; c.setRequestProperty("Content-Type", if (raw != null) "application/octet-stream" else "application/json"); c.outputStream.use { it.write(data) } }
        val code = c.responseCode
        val body = (if (code >= 400) c.errorStream else c.inputStream)?.use { it.readBytes() } ?: ByteArray(0)
        return R(code, body, c.getHeaderField("ETag"))
    }

    private var phoneState = JSONObject()

    /** Satu putaran sinkron sisi HP — sama dengan SyncManager.merge (GET → mergeRound → PUT If-Match). */
    private fun phone(token: String, pw: String, bms: List<JSONObject>, pws: List<JSONObject>): SyncCore.Round {
        val g = api("GET", "/api/blob", token)
        val raw = if (g.code == 200) g.body else null
        val version = g.etag?.trim('"')?.toIntOrNull() ?: 0
        val remote = raw?.let { SyncCore.decryptBlob(it, pw) } ?: JSONObject()
        val round = SyncCore.mergeRound(remote, SyncCore.LocalSnap(bms, pws, null), phoneState, System.currentTimeMillis() / 1000, "Android uji")
        val p = api("PUT", "/api/blob", token, raw = SyncCore.encryptBlob(round.out, pw, SyncCore.blobSalt(raw)), ifMatch = "\"$version\"")
        assertEquals("PUT dari HP", 200, p.code)
        phoneState = round.state
        return round
    }

    private fun desktop(token: String, pw: String, local: JSONObject): JSONObject {
        val lf = File(tmp, "local.json").apply { writeText(local.toString()) }
        val proc = ProcessBuilder(py, File("src/test/desktop_step.py").absolutePath, url, token, pw,
            File(tmp, "desktop-state.json").absolutePath, lf.absolutePath).redirectErrorStream(false).start()
        val out = proc.inputStream.bufferedReader().readText(); val err = proc.errorStream.bufferedReader().readText()
        assertEquals("desktop_step gagal: $err", 0, proc.waitFor())
        return JSONObject(out.trim().lines().last())
    }

    private fun urls(a: JSONArray?) = SyncCore.list(a).map { it.getString("url") }.toSet()
    private fun now() = System.currentTimeMillis() / 1000

    @Test fun phoneAndDesktopConverge() {
        assumeTrue("RAJA_SYNC_URL/RAJA_PY tidak diset", url != null && py != null)
        val user = "uji" + System.nanoTime() % 1_000_000; val pw = "Password-uji-123"
        val reg = api("POST", "/api/register", json = JSONObject().put("username", user).put("auth_key", SyncCore.authKey(pw, user)))
        assertEquals(String(reg.body), 200, reg.code)
        val token = JSONObject(String(reg.body)).getString("token")

        // 1) HP: satu bookmark (folder Ponsel) + satu password
        val p1 = JSONObject().put("id", "hp0000000001").put("url", "https://hp.id/").put("title", "Dari HP").put("folder", "Ponsel").put("added", now() - 100)
        val pwPhone = JSONObject().put("id", "pw0000000001").put("host", "phone.id").put("username", "budi").put("password", "rahasia-hp").put("created", now() - 100).put("updated", now() - 100)
        phone(token, pw, listOf(p1), listOf(pwPhone))

        // server hanya menyimpan data terenkripsi
        val stored = String(api("GET", "/api/blob", token).body)
        assertFalse("blob di server tidak boleh berisi teks asli", stored.contains("rahasia-hp") || stored.contains("hp.id"))

        // 2) Desktop: bookmark lain di folder bilah + password lain + pengaturan
        val d1 = JSONObject().put("id", "dk0000000001").put("url", "https://desktop.id/").put("title", "Dari Desktop").put("folder", "Bilah bookmark").put("added", now() - 50)
        val pwDesk = JSONObject().put("id", "pw0000000002").put("host", "desk.id").put("username", "ani").put("password", "rahasia-desk").put("created", now() - 50).put("updated", now() - 50)
        val dres = desktop(token, pw, JSONObject().put("bookmarks", JSONArray().put(d1)).put("passwords", JSONArray().put(pwDesk))
            .put("settings", JSONObject().put("theme", JSONObject().put("mode", "dark"))))
        assertEquals(setOf("https://hp.id/", "https://desktop.id/"), urls(dres.getJSONArray("bookmarks")))
        assertEquals(2, dres.getJSONArray("passwords").length())

        // 3) HP sinkron lagi: menerima bookmark & password desktop, folder desktop tetap utuh
        val r3 = phone(token, pw, listOf(p1), listOf(pwPhone))
        assertEquals(setOf("https://hp.id/", "https://desktop.id/"), r3.bookmarks!!.map { it.getString("url") }.toSet())
        assertEquals("Bilah bookmark", r3.bookmarks!!.first { it.getString("url") == "https://desktop.id/" }.getString("folder"))
        assertEquals(setOf("phone.id", "desk.id"), r3.passwords!!.map { it.getString("host") }.toSet())
        assertEquals("pengaturan desktop diteruskan", "dark", r3.out.getJSONObject("settings").getJSONObject("data").getJSONObject("theme").getString("mode"))

        // 4) HP menghapus bookmark hp.id → tombstone; desktop ikut menghapusnya
        val afterDelete = r3.bookmarks!!.filter { it.getString("url") != "https://hp.id/" }
        val r4 = phone(token, pw, afterDelete, r3.passwords!!)
        assertTrue(r4.out.getJSONObject("bookmark_tombstones").has("https://hp.id"))
        val d5 = desktop(token, pw, JSONObject().put("bookmarks", dres.getJSONArray("bookmarks")).put("passwords", dres.getJSONArray("passwords"))
            .put("settings", JSONObject().put("theme", JSONObject().put("mode", "dark"))))
        assertEquals(setOf("https://desktop.id/"), urls(d5.getJSONArray("bookmarks")))

        // 5) Password diubah di desktop (lebih baru) → HP menerima versi terbaru
        val newer = SyncCore.list(d5.getJSONArray("passwords")).map { e ->
            if (e.getString("host") == "phone.id") JSONObject(e.toString()).put("password", "diganti-di-desktop").put("updated", now() + 5) else e }
        desktop(token, pw, JSONObject().put("bookmarks", d5.getJSONArray("bookmarks")).put("passwords", JSONArray(newer))
            .put("settings", JSONObject().put("theme", JSONObject().put("mode", "dark"))))
        val r6 = phone(token, pw, r4.bookmarks!!, r4.passwords!!)
        assertEquals("diganti-di-desktop", r6.passwords!!.first { it.getString("host") == "phone.id" }.getString("password"))

        // 6) PUT dengan versi usang ditolak (409) — dasar penanganan konflik
        val stale = api("PUT", "/api/blob", token, raw = SyncCore.encryptBlob(JSONObject(), pw), ifMatch = "\"1\"")
        assertEquals(409, stale.code)

        api("DELETE", "/api/account", token)
    }
}
