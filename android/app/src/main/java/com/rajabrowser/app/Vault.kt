package com.rajabrowser.app

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Brankas password: JSON dienkripsi AES-256-GCM dengan kunci di Android Keystore
 *  (kunci tidak bisa diekspor dari perangkat). Format entri sama dengan versi desktop. */
object Vault {
    data class Cred(val id: String, val host: String, val username: String, var password: String,
                    val created: Long, var updated: Long)

    private const val ALIAS = "raja_vault"
    private lateinit var file: File
    val entries = ArrayList<Cred>()
    private var loaded = false

    /** true bila brankas ada tetapi gagal dibuka — jangan ditimpa dan jangan ikut disinkronkan. */
    var broken = false; private set
    var rev = 0L; private set

    fun init(ctx: Context) {
        if (loaded) return
        file = File(ctx.filesDir, "vault.bin")
        load(); loaded = true
    }

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let { return it.secretKey }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).build())
        return gen.generateKey()
    }

    private fun load() {
        entries.clear(); broken = false
        if (!file.exists()) return
        try {
            val raw = file.readBytes()
            val c = Cipher.getInstance("AES/GCM/NoPadding")
            c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, raw, 0, 12))
            val arr = JSONArray(String(c.doFinal(raw, 12, raw.size - 12), Charsets.UTF_8))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                entries.add(Cred(o.getString("id"), o.getString("host"), o.optString("username"),
                    o.getString("password"), o.optLong("created"), o.optLong("updated")))
            }
        } catch (_: Exception) { broken = true; entries.clear() }
    }

    private fun save() {
        if (broken) throw IllegalStateException("Brankas password tidak bisa dibuka")
        rev++
        val arr = JSONArray()
        entries.forEach { arr.put(toJson(it)) }
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, key())
        val tmp = File(file.parentFile, "vault.bin.tmp")
        tmp.writeBytes(c.iv + c.doFinal(arr.toString().toByteArray(Charsets.UTF_8)))
        tmp.renameTo(file)
    }

    fun hostKey(host: String?): String {
        val h = (host ?: "").lowercase()
        return if (h.startsWith("www.")) h.substring(4) else h
    }

    /** Hanya domain yang persis sama (www. diabaikan) — sama seperti desktop. */
    fun forHost(host: String?): List<Cred> {
        val k = hostKey(host); if (k.isEmpty()) return emptyList()
        return entries.filter { it.host == k }
    }

    fun find(host: String?, user: String) = entries.firstOrNull { it.host == hostKey(host) && it.username == user }

    /** Simpan/perbarui. Mengembalikan false bila sudah tersimpan persis sama. */
    fun put(host: String, user: String, pass: String): Boolean {
        val now = System.currentTimeMillis() / 1000
        val e = find(host, user)
        if (e != null) {
            if (e.password == pass) return false
            e.password = pass; e.updated = now
        } else {
            val id = (1..12).map { "0123456789abcdef"[SecureRandom().nextInt(16)] }.joinToString("")
            entries.add(Cred(id, hostKey(host), user, pass, now, now))
        }
        save(); return true
    }

    fun remove(c: Cred) { entries.remove(c); save() }

    private fun toJson(e: Cred) = JSONObject().put("id", e.id).put("host", e.host).put("username", e.username)
        .put("password", e.password).put("created", e.created).put("updated", e.updated)

    fun snapshot(): List<JSONObject> = entries.map { toJson(it) }

    fun replaceAll(list: List<JSONObject>) {
        if (broken) return
        entries.clear()
        list.forEach { o ->
            entries.add(Cred(o.optString("id").ifBlank { java.util.UUID.randomUUID().toString().take(12) },
                hostKey(o.optString("host")), o.optString("username"), o.optString("password"),
                o.optLong("created"), if (o.has("updated")) o.optLong("updated") else o.optLong("created")))
        }
        save()
    }

    /** Password acak kuat (tanpa karakter mirip seperti l/1/O/0) — sama seperti desktop. */
    fun generate(length: Int = 20): String {
        val lower = "abcdefghijkmnpqrstuvwxyz"; val upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
        val digits = "23456789"; val symbols = "!@#$%^&*-_=+?"
        val pool = lower + upper + digits + symbols
        val rnd = SecureRandom()
        while (true) {
            val pw = (1..length).map { pool[rnd.nextInt(pool.length)] }.joinToString("")
            if (pw.any { it in lower } && pw.any { it in upper } && pw.any { it in digits } && pw.any { it in symbols }) return pw
        }
    }
}
