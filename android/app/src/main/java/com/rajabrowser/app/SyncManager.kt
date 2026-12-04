package com.rajabrowser.app

import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/** Sinkronisasi end-to-end ke server Raja (server/raja_sync_server.py) — protokol & format sama
 *  dengan desktop. Server hanya menyimpan blob terenkripsi; password akun tidak pernah dikirim. */
object SyncManager {
    /** Isi sama dengan CLOUD_SERVER / CLOUD_INVITE di raja/config.py bila Raja Cloud diaktifkan. */
    const val CLOUD_SERVER = ""
    const val CLOUD_INVITE = ""

    class AuthError(msg: String) : Exception(msg)
    private class Conflict : Exception()

    data class Account(val server: String, val username: String, val token: String, val password: String)
    private class Snap(val bookmarks: List<JSONObject>?, val passwords: List<JSONObject>?, val history: JSONArray?,
                       val bRev: Long, val pRev: Long, val hRev: Long)
    private class Result(var bookmarks: List<JSONObject>? = null, var passwords: List<JSONObject>? = null,
                         var history: JSONArray? = null, var state: JSONObject = JSONObject(), var summary: String = "")

    private lateinit var app: Context
    private val running = AtomicBoolean(false)
    private val main = Handler(Looper.getMainLooper())

    fun init(ctx: Context) { app = ctx.applicationContext }
    private val prefs get() = app.getSharedPreferences("raja_sync", Context.MODE_PRIVATE)
    private fun bool(k: String, d: Boolean) = prefs.getBoolean(k, d)
    private fun setBool(k: String, v: Boolean) = prefs.edit().putBoolean(k, v).apply()

    var enabled: Boolean get() = bool("enabled", false); set(v) = setBool("enabled", v)
    var syncBookmarks: Boolean get() = bool("bookmarks", true); set(v) = setBool("bookmarks", v)
    var syncPasswords: Boolean get() = bool("passwords", true); set(v) = setBool("passwords", v)
    var syncHistory: Boolean get() = bool("history", false); set(v) = setBool("history", v)
    var lastStatus: String get() = prefs.getString("status", "") ?: ""; set(v) = prefs.edit().putString("status", v).apply()
    var lastSync: Long get() = prefs.getLong("last", 0); set(v) = prefs.edit().putLong("last", v).apply()
    val isRunning get() = running.get()

    // ------------------------------------------------------------ akun
    fun account(): Account? = SecureBox.get(app, "sync")?.let {
        try { val o = JSONObject(it); Account(o.getString("server"), o.getString("username"), o.getString("token"), o.getString("password")) }
        catch (_: Exception) { null }
    }

    private fun saveAccount(a: Account) = SecureBox.put(app, "sync", JSONObject().put("server", a.server)
        .put("username", a.username).put("token", a.token).put("password", a.password).toString())

    // ------------------------------------------------------------ HTTP
    class Resp(val code: Int, val body: ByteArray, val etag: String?)

    fun api(base: String, method: String, path: String, token: String? = null, json: JSONObject? = null,
            raw: ByteArray? = null, ifMatch: String? = null): Resp {
        val conn = URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection
        try {
            conn.requestMethod = method
            conn.connectTimeout = 20000; conn.readTimeout = 25000
            conn.setRequestProperty("User-Agent", "RajaBrowser-Sync-Android")
            conn.setRequestProperty("Accept", "application/json")
            token?.let { conn.setRequestProperty("Authorization", "Bearer $it") }
            ifMatch?.let { conn.setRequestProperty("If-Match", it) }
            val data = raw ?: json?.toString()?.toByteArray(Charsets.UTF_8)
            if (data != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", if (raw != null) "application/octet-stream" else "application/json")
                conn.setFixedLengthStreamingMode(data.size)
                conn.outputStream.use { it.write(data) }
            }
            val code = conn.responseCode
            val body = (if (code >= 400) conn.errorStream else conn.inputStream)?.use { it.readBytes() } ?: ByteArray(0)
            return Resp(code, body, conn.getHeaderField("ETag"))
        } finally { conn.disconnect() }
    }

    fun apiError(body: ByteArray, default: String) =
        try { JSONObject(String(body, Charsets.UTF_8)).optString("error").ifBlank { default } } catch (_: Exception) { default }

    /** Masuk/daftar. BLOKING — panggil di thread latar. Mengembalikan pesan galat, atau null bila berhasil. */
    fun authenticate(server: String, user: String, pw: String, register: Boolean, invite: String): String? {
        val payload = JSONObject().put("username", user).put("auth_key", SyncCore.authKey(pw, user))
        if (register) payload.put("invite", invite)
        val r = try { api(server, "POST", if (register) "/api/register" else "/api/login", json = payload) }
                catch (e: Exception) { return "Server tidak bisa dihubungi: ${e.message}" }
        if (r.code != 200) return apiError(r.body, "Server menjawab ${r.code}")
        val token = try { JSONObject(String(r.body)).getString("token") } catch (_: Exception) { return "Jawaban server tidak valid" }
        // bila sudah ada data di server, pastikan password bisa membukanya
        try {
            val b = api(server, "GET", "/api/blob", token)
            if (b.code == 200 && b.body.isNotEmpty()) SyncCore.decryptBlob(b.body, pw)
        } catch (_: SyncCore.WrongPassphrase) {
            return "Login berhasil, tetapi password tidak bisa membuka data yang tersimpan. Data mungkin dienkripsi dengan password lama."
        } catch (_: Exception) { }
        saveAccount(Account(server, user, token, pw))
        stateFile().delete()                 // akun baru: status lama tidak boleh dipakai (bisa salah dikira "dihapus")
        enabled = true; lastStatus = ""; lastSync = 0
        return null
    }

    fun logout() {
        val a = account()
        if (a != null) thread(isDaemon = true) { try { api(a.server, "POST", "/api/logout", a.token, JSONObject()) } catch (_: Exception) { } }
        SecureBox.delete(app, "sync"); stateFile().delete()
        enabled = false; lastStatus = ""; lastSync = 0
    }

    /** BLOKING. Mengembalikan pesan galat atau null. */
    fun deleteAccount(): String? {
        val a = account() ?: return "Belum masuk"
        val r = try { api(a.server, "DELETE", "/api/account", a.token) } catch (e: Exception) { return "Gagal menghubungi server: ${e.message}" }
        if (r.code != 200) return apiError(r.body, "Server menjawab ${r.code}")
        SecureBox.delete(app, "sync"); stateFile().delete()
        enabled = false; lastStatus = ""; lastSync = 0
        return null
    }

    // ------------------------------------------------------------ status lokal
    private fun stateFile() = File(app.filesDir, "sync-state.json")
    private fun loadState() = try { JSONObject(stateFile().readText()) } catch (_: Exception) { JSONObject() }
    private fun saveState(s: JSONObject) = try { stateFile().writeText(s.toString()) } catch (_: Exception) { }

    // ------------------------------------------------------------ sinkron
    /** Panggil dari thread utama. onDone menerima ringkasan atau pesan galat. */
    fun syncNow(onDone: ((String) -> Unit)? = null) {
        val acc = account()
        if (!enabled || acc == null) { onDone?.invoke("Sinkronisasi belum diatur"); return }
        if (!running.compareAndSet(false, true)) { onDone?.invoke("Sinkronisasi sedang berjalan…"); return }
        val snap = Snap(
            if (syncBookmarks && !Store.bookmarksBroken) Store.bookmarksSnapshot() else null,
            if (syncPasswords && !Vault.broken) Vault.snapshot() else null,
            if (syncHistory && !Store.historyBroken) Store.historySnapshot() else null,
            Store.bookmarksRev, Vault.rev, Store.historyRev)
        thread(isDaemon = true) {
            val res: Result? = try { merge(acc, snap, 0) } catch (e: Exception) {
                val msg = when (e) {
                    is SyncCore.WrongPassphrase -> "⚠ ${e.message}"
                    is AuthError -> "⚠ ${e.message}"
                    is IOException -> "⚠ Sinkronisasi gagal: server tidak bisa dihubungi (${e.message})"
                    else -> "⚠ Sinkronisasi gagal: ${e.message}"
                }
                main.post { lastStatus = msg; running.set(false); onDone?.invoke(msg) }
                null
            }
            if (res != null) main.post {
                val again = apply(res, snap)
                lastStatus = res.summary; lastSync = System.currentTimeMillis() / 1000
                running.set(false)
                onDone?.invoke(res.summary)
                if (again) main.postDelayed({ syncNow() }, 3000)
            }
        }
    }

    private fun merge(acc: Account, snap: Snap, attempt: Int): Result {
        val g = api(acc.server, "GET", "/api/blob", acc.token)
        if (g.code == 401) throw AuthError("Sesi di server berakhir, silakan masuk lagi")
        val raw: ByteArray?; val version: Int
        when (g.code) {
            404 -> { raw = null; version = 0 }
            200 -> { raw = g.body; version = g.etag?.trim()?.trim('"')?.toIntOrNull() ?: 0 }
            else -> throw IOException(apiError(g.body, "server menjawab ${g.code}"))
        }
        val remote = if (raw != null && raw.isNotEmpty()) SyncCore.decryptBlob(raw, acc.password) else JSONObject()
        val now = System.currentTimeMillis() / 1000
        val round = SyncCore.mergeRound(remote, SyncCore.LocalSnap(snap.bookmarks, snap.passwords, snap.history),
            loadState(), now, "Android ${Build.MANUFACTURER} ${Build.MODEL}")
        val out = round.out

        val p = api(acc.server, "PUT", "/api/blob", acc.token,
            raw = SyncCore.encryptBlob(out, acc.password, SyncCore.blobSalt(raw)), ifMatch = "\"$version\"")
        when (p.code) {
            200 -> {}
            409 -> return if (attempt < 4) merge(acc, snap, attempt + 1) else throw IOException("data berubah terus di server, coba lagi nanti")
            401 -> throw AuthError("Sesi di server berakhir, silakan masuk lagi")
            else -> throw IOException(apiError(p.body, "server menjawab ${p.code}"))
        }
        val res = Result(round.bookmarks, round.passwords, round.history, round.state)
        res.summary = "✔ Tersinkron " + SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date()) +
            " — ${out.optJSONArray("bookmarks")?.length() ?: 0} bookmark, ${out.optJSONArray("passwords")?.length() ?: 0} password"
        return res
    }

    /** Terapkan hasil ke data lokal (thread utama). Mengembalikan true bila perlu sinkron ulang. */
    private fun apply(res: Result, snap: Snap): Boolean {
        var again = false
        val state = res.state
        val saved = loadState()
        // jenis yang tidak diterapkan memakai kunci status lama, supaya itemnya tidak dikira "dihapus"
        fun restore(key: String) { state.remove(key); saved.optJSONArray(key)?.let { state.put(key, it) } }

        res.bookmarks?.let {
            if (Store.bookmarksRev == snap.bRev) Store.replaceBookmarks(it)
            else { again = true; restore("bookmarks_keys") }       // bookmark berubah selama sinkron
        }
        res.passwords?.let {
            if (Vault.rev != snap.pRev) { again = true; restore("passwords_keys") }
            else try { Vault.replaceAll(it) } catch (_: Exception) { restore("passwords_keys") }
        }
        // riwayat: lewati bila berubah (gabungannya union, jadi terkejar di sinkron berikutnya)
        res.history?.let { if (Store.historyRev == snap.hRev) Store.replaceHistory(it) }
        // status disimpan SETELAH data lokal diperbarui (sama seperti desktop)
        saveState(state)
        return again
    }
}
