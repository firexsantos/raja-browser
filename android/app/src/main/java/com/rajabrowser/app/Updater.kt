package com.rajabrowser.app

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.core.content.FileProvider
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import kotlin.concurrent.thread

/** Pemeriksa update dari GitHub Releases (seperti updater desktop).
 *  APK diverifikasi dengan SHA256SUMS dan harus ditandatangani kunci yang sama dengan aplikasi terpasang.
 *  Android tidak mengizinkan aplikasi di luar Play Store memasang diam-diam: pengguna mengetuk "Instal" sekali. */
object Updater {
    const val REPO = "firexsantos/raja-browser"
    private const val API = "https://api.github.com/repos/$REPO/releases/latest"
    private const val INTERVAL = 12 * 3600L

    class Release(val version: String, val apkName: String, val apkUrl: String, val sumsUrl: String?, val notes: String)

    private var pendingApk: File? = null

    /** Versi terbaru yang diketahui (untuk titik di tombol menu & item "Update ke vX"). */
    fun availableVersion(c: Context): String? =
        prefs(c).getString("latest", null)?.takeIf { !BuildConfig.DEBUG && isNewer(it, BuildConfig.VERSION_NAME) }

    /** Dipanggil setelah pemeriksaan selesai agar UI bisa memperbarui tanda update. */
    var onStateChanged: (() -> Unit)? = null
    private var busy = false

    private fun prefs(c: Context) = c.getSharedPreferences("raja_update", Context.MODE_PRIVATE)

    // ------------------------------------------------------------ versi
    fun parse(v: String) = v.trim().removePrefix("v").split('.', '-', '+').mapNotNull { it.toIntOrNull() }

    fun isNewer(remote: String, local: String): Boolean {
        val a = parse(remote); val b = parse(local)
        for (i in 0 until maxOf(a.size, b.size)) {
            val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    // ------------------------------------------------------------ jaringan
    private fun get(url: String): HttpURLConnection = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 15000; readTimeout = 30000; instanceFollowRedirects = true
        setRequestProperty("User-Agent", "RajaBrowser-Android-Updater")
        setRequestProperty("Accept", "application/vnd.github+json")
    }

    fun fetchLatest(): Release? {
        val c = get(API)
        try {
            if (c.responseCode != 200) return null
            val o = JSONObject(c.inputStream.bufferedReader().readText())
            val assets = o.optJSONArray("assets") ?: return null
            var apk: JSONObject? = null; var sums: String? = null
            for (i in 0 until assets.length()) {
                val a = assets.getJSONObject(i); val n = a.optString("name")
                if (n.endsWith("-android.apk")) apk = a
                if (n == "SHA256SUMS") sums = a.optString("browser_download_url")
            }
            apk ?: return null
            return Release(o.optString("tag_name").removePrefix("v"), apk.getString("name"),
                apk.getString("browser_download_url"), sums, o.optString("body"))
        } finally { c.disconnect() }
    }

    // ------------------------------------------------------------ alur
    /** manual=false: dipanggil saat aplikasi dibuka (maks. tiap 12 jam, menghormati "Nanti"). */
    fun check(act: Activity, manual: Boolean) {
        if (BuildConfig.DEBUG) { if (manual) toast(act, "Build debug tidak diperbarui otomatis"); return }
        val p = prefs(act); val now = System.currentTimeMillis() / 1000
        if (!manual && now - p.getLong("last_check", 0) < INTERVAL) return
        if (busy) return
        busy = true
        if (manual) toast(act, "Memeriksa update…")
        thread(isDaemon = true) {
            val rel = try { fetchLatest() } catch (_: Exception) { null }
            act.runOnUiThread {
                busy = false
                if (act.isFinishing) return@runOnUiThread
                p.edit().putLong("last_check", now).apply()
                if (rel != null) { p.edit().putString("latest", rel.version).apply(); onStateChanged?.invoke() }
                when {
                    rel == null -> if (manual) toast(act, "Tidak bisa memeriksa update (cek koneksi)")
                    !isNewer(rel.version, BuildConfig.VERSION_NAME) -> if (manual) toast(act, "Raja Browser sudah versi terbaru (${BuildConfig.VERSION_NAME})")
                    !manual && p.getString("skipped", "") == rel.version && now - p.getLong("skipped_at", 0) < 3 * 86400 -> {}
                    else -> prompt(act, rel)
                }
            }
        }
    }

    private fun prompt(act: Activity, rel: Release) {
        val notes = rel.notes.replace(Regex("[#*`]"), "").trim().take(700)
        AlertDialog.Builder(act).setTitle("Update tersedia: v${rel.version}")
            .setMessage("Versi Anda: ${BuildConfig.VERSION_NAME}\n\n$notes")
            .setPositiveButton("Update") { _, _ -> download(act, rel) }
            .setNegativeButton("Nanti") { _, _ ->
                prefs(act).edit().putString("skipped", rel.version).putLong("skipped_at", System.currentTimeMillis() / 1000).apply()
            }.show()
    }

    private fun download(act: Activity, rel: Release) {
        val bar = ProgressBar(act, null, android.R.attr.progressBarStyleHorizontal).apply { max = 100; isIndeterminate = true }
        val label = TextView(act).apply { text = "Mengunduh v${rel.version}…"; setPadding(0, 0, 0, 16) }
        val box = LinearLayout(act).apply { orientation = LinearLayout.VERTICAL; setPadding(60, 40, 60, 10); addView(label); addView(bar) }
        val dlg = AlertDialog.Builder(act).setTitle("Update Raja Browser").setView(box).setCancelable(false).show()
        thread(isDaemon = true) {
            val err: String? = try {
                val dir = File(act.cacheDir, "updates").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
                val f = File(dir, rel.apkName)
                val c = get(rel.apkUrl)
                val total = c.contentLengthLong
                val md = MessageDigest.getInstance("SHA-256")
                c.inputStream.use { input -> f.outputStream().use { out ->
                    val buf = ByteArray(64 * 1024); var done = 0L
                    while (true) {
                        val n = input.read(buf); if (n < 0) break
                        out.write(buf, 0, n); md.update(buf, 0, n); done += n
                        if (total > 0) act.runOnUiThread { bar.isIndeterminate = false; bar.progress = (done * 100 / total).toInt() }
                    }
                } }
                c.disconnect()
                val hash = md.digest().joinToString("") { "%02x".format(it) }
                act.runOnUiThread { label.text = "Memverifikasi…"; bar.isIndeterminate = true }
                verify(act, f, hash, rel)
                pendingApk = f
                null
            } catch (e: Exception) { e.message ?: "gagal" }
            act.runOnUiThread {
                dlg.dismiss()
                if (err != null) AlertDialog.Builder(act).setTitle("Update gagal").setMessage(err).setPositiveButton("Tutup", null).show()
                else install(act)
            }
        }
    }

    /** SHA256SUMS harus memuat file ini dengan hash yang sama, dan tanda tangan harus sama dengan aplikasi terpasang. */
    private fun verify(ctx: Context, f: File, hash: String, rel: Release) {
        val sumsUrl = rel.sumsUrl ?: throw Exception("Rilis tidak memuat SHA256SUMS — update dibatalkan demi keamanan")
        val c = get(sumsUrl)
        val sums = try { c.inputStream.bufferedReader().readText() } finally { c.disconnect() }
        val expected = sums.lines().map { it.trim().split(Regex("\\s+")) }
            .firstOrNull { it.size >= 2 && it.last().removePrefix("*") == rel.apkName }?.first()
            ?: throw Exception("SHA256SUMS tidak memuat ${rel.apkName}")
        if (!expected.equals(hash, ignoreCase = true)) { f.delete(); throw Exception("Checksum tidak cocok — file rusak atau dimodifikasi. Update dibatalkan.") }

        val pm = ctx.packageManager
        val mine = certs(pm.getPackageInfo(ctx.packageName, sigFlag()))
        val theirs = pm.getPackageArchiveInfo(f.absolutePath, sigFlag())?.let { certs(it) } ?: emptySet()
        val pkg = pm.getPackageArchiveInfo(f.absolutePath, 0)?.packageName
        if (pkg != ctx.packageName) { f.delete(); throw Exception("APK ini bukan Raja Browser — update dibatalkan.") }
        if (theirs.isEmpty() || theirs != mine) {
            f.delete()
            throw Exception("Tanda tangan APK baru berbeda dari aplikasi terpasang, jadi Android tidak akan bisa memperbaruinya. " +
                "Jika Anda memasang versi lama (sebelum kunci rilis permanen), sinkronkan data, uninstall, lalu pasang versi baru dari GitHub.")
        }
    }

    @Suppress("DEPRECATION")
    private fun sigFlag() = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES

    @Suppress("DEPRECATION")
    private fun certs(info: PackageInfo): Set<String> {
        val sigs = if (Build.VERSION.SDK_INT >= 28) info.signingInfo?.apkContentsSigners else info.signatures
        return sigs?.map { s -> MessageDigest.getInstance("SHA-256").digest(s.toByteArray()).joinToString("") { "%02x".format(it) } }?.toSet() ?: emptySet()
    }

    private fun install(act: Activity) {
        val f = pendingApk?.takeIf { it.exists() } ?: return
        if (!act.packageManager.canRequestPackageInstalls()) {
            AlertDialog.Builder(act).setTitle("Izinkan pemasangan update")
                .setMessage("Android perlu izin agar Raja Browser bisa memasang update-nya sendiri. Aktifkan \"Izinkan dari sumber ini\", lalu kembali ke Raja Browser.")
                .setPositiveButton("Buka pengaturan") { _, _ ->
                    act.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${act.packageName}")))
                }.setNegativeButton("Batal") { _, _ -> pendingApk = null }.show()
            return
        }
        pendingApk = null
        val uri = FileProvider.getUriForFile(act, "${act.packageName}.files", f)
        act.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /** Dipanggil di onResume: lanjutkan pemasangan setelah pengguna memberi izin. */
    fun resumePending(act: Activity) {
        if (pendingApk != null && act.packageManager.canRequestPackageInstalls()) install(act)
    }

    private fun toast(c: Context, m: String) = Toast.makeText(c, m, Toast.LENGTH_SHORT).show()
}
