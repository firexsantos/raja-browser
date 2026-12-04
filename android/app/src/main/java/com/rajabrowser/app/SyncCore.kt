package com.rajabrowser.app

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import java.util.concurrent.ConcurrentHashMap
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.IvParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/** Inti sinkronisasi — Kotlin murni (tanpa API Android) dan kompatibel byte-per-byte dengan
 *  raja/sync.py di desktop: blob = header JSON + "\n" + token Fernet + "\n". */
object SyncCore {
    const val ITERATIONS = 600_000
    const val TOMBSTONE_DAYS = 120
    private const val MAX_ITER = 5_000_000          // tolak header yang meminta iterasi berlebihan

    class WrongPassphrase : Exception("Password tidak bisa membuka data sinkronisasi ini")

    // ------------------------------------------------------------ kunci
    private val keyCache = ConcurrentHashMap<String, ByteArray>()

    fun pbkdf2(password: String, salt: ByteArray, iterations: Int): ByteArray {
        val f = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
        return f.generateSecret(PBEKeySpec(password.toCharArray(), salt, iterations, 256)).encoded
    }

    private fun key(passphrase: String, salt: ByteArray, iterations: Int): ByteArray {
        val ck = MessageDigest.getInstance("SHA-256").digest((passphrase + "\u0000" + iterations).toByteArray() + salt)
            .joinToString("") { "%02x".format(it) }
        return keyCache.getOrPut(ck) { pbkdf2(passphrase, salt, iterations) }
    }

    /** Turunan password untuk login ke server (salt berbeda dari kunci enkripsi). */
    fun authKey(password: String, username: String): String =
        pbkdf2(password, ("raja-browser-auth|" + username.lowercase()).toByteArray(), 200_000)
            .joinToString("") { "%02x".format(it) }

    // ------------------------------------------------------------ Fernet
    private val b64url = Base64.getUrlEncoder()
    private val b64urlDec = Base64.getUrlDecoder()

    fun fernetEncrypt(key32: ByteArray, plain: ByteArray, nowSec: Long = System.currentTimeMillis() / 1000,
                      iv: ByteArray = ByteArray(16).also { SecureRandom().nextBytes(it) }): String {
        val signing = key32.copyOfRange(0, 16); val enc = key32.copyOfRange(16, 32)
        val c = Cipher.getInstance("AES/CBC/PKCS5Padding")
        c.init(Cipher.ENCRYPT_MODE, SecretKeySpec(enc, "AES"), IvParameterSpec(iv))
        val ct = c.doFinal(plain)
        val head = ByteArray(9).also { it[0] = 0x80.toByte(); for (i in 0 until 8) it[1 + i] = (nowSec ushr (56 - 8 * i)).toByte() }
        val body = head + iv + ct
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(signing, "HmacSHA256")) }.doFinal(body)
        return b64url.encodeToString(body + mac)
    }

    fun fernetDecrypt(key32: ByteArray, token: String): ByteArray {
        val raw = try { b64urlDec.decode(token.trim()) } catch (_: Exception) { throw WrongPassphrase() }
        if (raw.size < 1 + 8 + 16 + 16 + 32 || raw[0] != 0x80.toByte()) throw WrongPassphrase()
        val body = raw.copyOfRange(0, raw.size - 32); val mac = raw.copyOfRange(raw.size - 32, raw.size)
        val expect = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key32.copyOfRange(0, 16), "HmacSHA256")) }.doFinal(body)
        if (!MessageDigest.isEqual(mac, expect)) throw WrongPassphrase()
        val c = Cipher.getInstance("AES/CBC/PKCS5Padding")
        c.init(Cipher.DECRYPT_MODE, SecretKeySpec(key32.copyOfRange(16, 32), "AES"), IvParameterSpec(body, 9, 16))
        return c.doFinal(body, 25, body.size - 25)
    }

    // ------------------------------------------------------------ blob
    fun blobSalt(raw: ByteArray?): ByteArray? = try {
        val header = JSONObject(String(raw!!, Charsets.UTF_8).substringBefore("\n"))
        Base64.getDecoder().decode(header.getString("salt"))
    } catch (_: Exception) { null }

    fun decryptBlob(raw: ByteArray, passphrase: String): JSONObject {
        val text = String(raw, Charsets.UTF_8)
        val nl = text.indexOf('\n'); if (nl < 0) throw WrongPassphrase()
        val header = try { JSONObject(text.substring(0, nl)) } catch (_: Exception) { throw WrongPassphrase() }
        val iter = header.optInt("iter", ITERATIONS)
        if (iter < 100_000 || iter > MAX_ITER) throw WrongPassphrase()
        val salt = Base64.getDecoder().decode(header.getString("salt"))
        val plain = fernetDecrypt(key(passphrase, salt, iter), text.substring(nl + 1))
        return JSONObject(String(plain, Charsets.UTF_8))
    }

    fun encryptBlob(data: JSONObject, passphrase: String, salt: ByteArray? = null): ByteArray {
        val s = salt ?: ByteArray(16).also { SecureRandom().nextBytes(it) }
        // byte-identik dengan json.dumps di desktop — server memeriksa awalan '{"app": "raja-browser"'
        val header = "{\"app\": \"raja-browser\", \"v\": 1, \"kdf\": \"pbkdf2-sha256\", \"iter\": $ITERATIONS, " +
            "\"salt\": \"${Base64.getEncoder().encodeToString(s)}\"}"
        val token = fernetEncrypt(key(passphrase, s, ITERATIONS), data.toString().toByteArray(Charsets.UTF_8))
        return (header + "\n" + token + "\n").toByteArray(Charsets.UTF_8)
    }

    // ------------------------------------------------------------ penggabungan (sama dengan _merge_items)
    fun bkey(b: JSONObject) = b.optString("url").trimEnd('/').lowercase()
    fun pkey(e: JSONObject) = e.optString("host") + "\u0000" + e.optString("username")
    fun bstamp(b: JSONObject) = if (b.has("updated")) b.optLong("updated") else b.optLong("added")
    fun pstamp(e: JSONObject) = if (e.has("updated")) e.optLong("updated") else e.optLong("created")

    class Merged(val items: List<JSONObject>, val tombs: Map<String, Long>)

    fun mergeItems(local: List<JSONObject>, remote: List<JSONObject>, key: (JSONObject) -> String,
                   stamp: (JSONObject) -> Long, tombLocal: Map<String, Long>, tombRemote: Map<String, Long>,
                   nowSec: Long): Merged {
        val tombs = HashMap(tombRemote)
        for ((k, ts) in tombLocal) tombs[k] = maxOf(ts, tombs[k] ?: 0L)
        val out = LinkedHashMap<String, JSONObject>()
        for (item in remote + local) {
            val k = key(item); val cur = out[k]
            if (cur == null || stamp(item) >= stamp(cur)) out[k] = item
        }
        val merged = out.filter { (k, it) -> (tombs[k] ?: 0L) < stamp(it) }.values.toList()
        val cutoff = nowSec - TOMBSTONE_DAYS * 86400L
        val keys = merged.map(key).toSet()
        return Merged(merged, tombs.filter { (k, ts) -> ts > cutoff && k !in keys })
    }

    fun list(arr: JSONArray?): List<JSONObject> =
        if (arr == null) emptyList() else (0 until arr.length()).mapNotNull { arr.optJSONObject(it) }

    fun tombs(o: JSONObject?): Map<String, Long> =
        if (o == null) emptyMap() else o.keys().asSequence().associateWith { o.optLong(it) }

    fun tombsJson(m: Map<String, Long>) = JSONObject().also { j -> m.forEach { (k, v) -> j.put(k, v) } }

    class LocalSnap(val bookmarks: List<JSONObject>?, val passwords: List<JSONObject>?, val history: JSONArray?)
    class Round(val out: JSONObject, val bookmarks: List<JSONObject>?, val passwords: List<JSONObject>?,
                val history: JSONArray?, val state: JSONObject)

    /** Satu putaran penggabungan — padanan SyncManager._merge di desktop (tanpa jaringan).
     *  snap.x == null berarti jenis itu tidak disinkronkan dari perangkat ini (data server diteruskan). */
    fun mergeRound(remote: JSONObject, snap: LocalSnap, stateIn: JSONObject, now: Long, device: String): Round {
        val state = JSONObject(stateIn.toString())
        val out = JSONObject().put("updated", now).put("device", device)
        fun tombFromSnapshot(kind: String, current: List<String>): Map<String, Long> {
            val prev = state.optJSONArray("${kind}_keys")?.let { a -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()
            val cur = current.toSet()
            return prev.filter { it !in cur }.associateWith { now }
        }
        fun keep(vararg keys: String) = keys.forEach { k -> if (remote.has(k)) out.put(k, remote.get(k)) }

        var bms: List<JSONObject>? = null; var pws: List<JSONObject>? = null; var hist: JSONArray? = null
        if (snap.bookmarks != null) {
            val m = mergeItems(snap.bookmarks, list(remote.optJSONArray("bookmarks")), ::bkey, ::bstamp,
                tombFromSnapshot("bookmarks", snap.bookmarks.map(::bkey)), tombs(remote.optJSONObject("bookmark_tombstones")), now)
            out.put("bookmarks", JSONArray(m.items)).put("bookmark_tombstones", tombsJson(m.tombs)); bms = m.items
        } else keep("bookmarks", "bookmark_tombstones")
        if (snap.passwords != null) {
            val m = mergeItems(snap.passwords, list(remote.optJSONArray("passwords")), ::pkey, ::pstamp,
                tombFromSnapshot("passwords", snap.passwords.map(::pkey)), tombs(remote.optJSONObject("password_tombstones")), now)
            out.put("passwords", JSONArray(m.items)).put("password_tombstones", tombsJson(m.tombs)); pws = m.items
        } else keep("passwords", "password_tombstones")
        keep("settings")                 // pengaturan desktop diteruskan apa adanya
        if (snap.history != null) { hist = mergeHistory(snap.history, remote.optJSONArray("history")); out.put("history", hist) }
        else keep("history")

        bms?.let { l -> state.put("bookmarks_keys", JSONArray(l.map(::bkey))) }
        pws?.let { l -> state.put("passwords_keys", JSONArray(l.map(::pkey))) }
        state.put("last", now)
        return Round(out, bms, pws, hist, state)
    }

    /** Gabungkan riwayat [url, judul, detik]: per URL ambil yang terbaru, urut terbaru, maks 5000. */
    fun mergeHistory(local: JSONArray, remote: JSONArray?): JSONArray {
        val best = LinkedHashMap<String, JSONArray>()
        fun add(a: JSONArray?) {
            if (a == null) return
            for (i in 0 until a.length()) {
                val h = a.optJSONArray(i) ?: continue
                val url = h.optString(0); val ts = h.optLong(2)
                val cur = best[url]
                if (cur == null || ts > cur.optLong(2)) best[url] = h
            }
        }
        add(remote); add(local)
        return JSONArray(best.values.sortedByDescending { it.optLong(2) }.take(5000))
    }
}
