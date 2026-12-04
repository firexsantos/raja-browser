package com.rajabrowser.app

import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import androidx.core.content.ContextCompat
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.button.MaterialButton
import kotlin.concurrent.thread

/** Layar sinkronisasi: daftar/masuk ke server Raja (VPS sendiri atau Raja Cloud), pilih data, sinkron. */
class SyncActivity : AppCompatActivity() {

    private lateinit var body: LinearLayout
    private var registerMode = false
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun color(id: Int) = ContextCompat.getColor(this, id)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        SyncManager.init(applicationContext); Store.init(applicationContext); Vault.init(applicationContext)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; fitsSystemWindows = true; setBackgroundColor(color(R.color.bg)) }
        root.addView(MaterialToolbar(this).apply {
            title = "Sinkronisasi"; setNavigationIcon(R.drawable.ic_back); setNavigationOnClickListener { finish() }
            setBackgroundColor(color(R.color.toolbar)); setTitleTextColor(color(R.color.text))
        }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(18), dp(12), dp(18), dp(32)) }
        root.addView(ScrollView(this).apply { addView(body) }, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        setContentView(root)
        render()
    }

    private fun text(s: String, size: Float = 14f, c: Int = R.color.text, top: Int = 8) = TextView(this).apply {
        text = s; textSize = size; setTextColor(color(c)); setPadding(0, dp(top), 0, dp(4))
    }.also { body.addView(it) }

    private fun field(hint: String, password: Boolean = false, value: String = "") = EditText(this).apply {
        this.hint = hint; setText(value); setSingleLine()
        inputType = if (password) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
                    else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        setTextColor(color(R.color.text)); setHintTextColor(color(R.color.muted))
    }.also { body.addView(it, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT)) }

    private fun button(label: String, outlined: Boolean = false, onClick: (MaterialButton) -> Unit) =
        (if (outlined) MaterialButton(this, null, com.google.android.material.R.attr.materialButtonOutlinedStyle) else MaterialButton(this)).apply {
            text = label; setOnClickListener { onClick(this) }
        }.also { body.addView(it, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(8) }) }

    private fun render() {
        body.removeAllViews()
        val acc = SyncManager.account()
        if (acc == null || !SyncManager.enabled) renderLogin() else renderAccount(acc)
    }

    // ------------------------------------------------------------ belum masuk
    private fun renderLogin() {
        text("Sinkronkan bookmark, password, dan riwayat dengan Raja Browser di komputer.", 15f, top = 4)
        text("🔒 Terenkripsi end-to-end: data dikunci dengan password Anda di perangkat ini. Server hanya menyimpan " +
             "data terenkripsi dan tidak pernah menerima password Anda.", 13f, R.color.muted)
        val cloud = SyncManager.CLOUD_SERVER.isNotBlank()
        val server = field("Alamat server (mis. https://sync.domainanda.com)", value = SyncManager.CLOUD_SERVER)
        if (cloud) server.visibility = View.GONE
        val user = field("Username").apply { inputType = InputType.TYPE_CLASS_TEXT }
        val pw = field("Password", password = true)
        val pw2 = field("Ulangi password", password = true)
        val invite = field("Kode undangan (jika server meminta)").apply { inputType = InputType.TYPE_CLASS_TEXT }
        pw2.visibility = if (registerMode) View.VISIBLE else View.GONE
        invite.visibility = if (registerMode && !cloud) View.VISIBLE else View.GONE

        val status = text("", 13f, R.color.muted)
        button(if (registerMode) "Daftar akun baru" else "Masuk") { b ->
            var url = server.text.toString().trim().trimEnd('/')
            if (url.isNotEmpty() && !url.startsWith("http://") && !url.startsWith("https://")) url = "https://$url"
            val u = user.text.toString().trim(); val p = pw.text.toString()
            if (url.isEmpty() || u.isEmpty() || p.isEmpty()) { status.text = "Isi alamat server, username, dan password."; return@button }
            if (registerMode && p.length < 8) { status.text = "Password minimal 8 karakter."; return@button }
            if (registerMode && p != pw2.text.toString()) { status.text = "Ulangi password tidak sama."; return@button }
            val go = {
                b.isEnabled = false; status.text = "Menghubungi server… (menurunkan kunci, beberapa detik)"
                val inv = if (cloud) SyncManager.CLOUD_INVITE else invite.text.toString().trim()
                thread(isDaemon = true) {
                    val err = SyncManager.authenticate(url, u, p, registerMode, inv)
                    runOnUiThread {
                        b.isEnabled = true
                        if (err != null) status.text = "⚠ $err"
                        else { render(); syncNow() }
                    }
                }
            }
            val local = listOf("localhost", "127.0.0.1", "192.168.", "10.").any { url.contains(it) }
            if (url.startsWith("http://") && !local) {
                AlertDialog.Builder(this).setTitle("Koneksi tidak aman")
                    .setMessage("Server memakai http (tanpa HTTPS). Token login bisa disadap di jaringan. Lanjutkan?")
                    .setPositiveButton("Lanjutkan") { _, _ -> go() }.setNegativeButton("Batal", null).show()
            } else go()
        }
        button(if (registerMode) "Sudah punya akun? Masuk" else "Belum punya akun? Daftar", outlined = true) {
            registerMode = !registerMode; render()
        }
        text("Server sinkronisasi bisa Anda pasang sendiri di VPS — lihat folder server/ di repositori Raja Browser.", 12f, R.color.muted, top = 18)
    }

    // ------------------------------------------------------------ sudah masuk
    private lateinit var statusView: TextView

    private fun renderAccount(acc: SyncManager.Account) {
        text("👤 ${acc.username}", 18f, top = 4)
        text(acc.server, 13f, R.color.muted, top = 0)
        statusView = text(SyncManager.lastStatus.ifBlank { "Belum pernah sinkron" }, 14f, top = 14)
        if (Vault.broken) text("⚠ Brankas password tidak bisa dibuka — password tidak disinkronkan.", 13f, R.color.muted)

        text("DATA YANG DISINKRONKAN", 12f, R.color.accent, top = 20)
        toggle("Bookmark", { SyncManager.syncBookmarks }, { SyncManager.syncBookmarks = it })
        toggle("Password", { SyncManager.syncPasswords }, { SyncManager.syncPasswords = it })
        toggle("Riwayat", { SyncManager.syncHistory }, { SyncManager.syncHistory = it })
        text("Sinkron otomatis saat aplikasi dibuka dan ditutup.", 12f, R.color.muted)

        button("Sinkronkan sekarang") { syncNow() }
        button("Keluar", outlined = true) {
            AlertDialog.Builder(this).setTitle("Keluar dari sinkronisasi?")
                .setMessage("Data di perangkat ini tetap ada. Data di server tidak dihapus.")
                .setPositiveButton("Keluar") { _, _ -> SyncManager.logout(); render() }
                .setNegativeButton("Batal", null).show()
        }
        button("Hapus akun di server", outlined = true) {
            AlertDialog.Builder(this).setTitle("Hapus akun?")
                .setMessage("Akun dan SEMUA data Anda di server akan dihapus. Tidak bisa dibatalkan. Data di perangkat ini tetap ada.")
                .setPositiveButton("Hapus") { _, _ ->
                    thread(isDaemon = true) {
                        val err = SyncManager.deleteAccount()
                        runOnUiThread { if (err != null) statusView.text = "⚠ $err" else render() }
                    }
                }.setNegativeButton("Batal", null).show()
        }
    }

    private fun toggle(label: String, get: () -> Boolean, set: (Boolean) -> Unit) {
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(6), 0, dp(6)) }
        row.addView(TextView(this).apply { text = label; textSize = 16f; setTextColor(color(R.color.text)) }, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
        val sw = SwitchCompat(this).apply { isChecked = get(); setOnCheckedChangeListener { _, v -> set(v) } }
        row.addView(sw); row.setOnClickListener { sw.toggle() }
        body.addView(row)
    }

    private fun syncNow() {
        if (::statusView.isInitialized) statusView.text = "Menyinkronkan…"
        SyncManager.syncNow { msg -> if (::statusView.isInitialized) statusView.text = msg }
    }
}
