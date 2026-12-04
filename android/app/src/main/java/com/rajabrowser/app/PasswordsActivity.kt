package com.rajabrowser.app

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.os.Build
import android.os.Bundle
import android.os.PersistableBundle
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.view.WindowManager
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_WEAK
import androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.tabs.TabLayout

/** Pengelola password: dibuka setelah verifikasi kunci layar/biometrik perangkat. */
class PasswordsActivity : AppCompatActivity() {

    private lateinit var adapter: LibraryActivity.EntryAdapter
    private lateinit var search: EditText
    private var shown: List<Vault.Cred> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.setFlags(WindowManager.LayoutParams.FLAG_SECURE, WindowManager.LayoutParams.FLAG_SECURE)
        setContentView(R.layout.activity_library)
        Vault.init(applicationContext)

        findViewById<MaterialToolbar>(R.id.toolbar).apply {
            title = "Password tersimpan"
            setNavigationOnClickListener { finish() }
        }
        findViewById<TabLayout>(R.id.tabs).visibility = View.GONE
        search = findViewById(R.id.search)
        findViewById<View>(R.id.list).visibility = View.GONE
        findViewById<TextView>(R.id.empty).apply { text = "🔒 Terkunci"; visibility = View.VISIBLE }

        val list = findViewById<RecyclerView>(R.id.list)
        list.layoutManager = LinearLayoutManager(this)
        adapter = LibraryActivity.EntryAdapter(
            onClick = { e -> shown.firstOrNull { it.id == e.url }?.let { details(it) } },
            onDelete = { e -> shown.firstOrNull { it.id == e.url }?.let { confirmDelete(it) } })
        list.adapter = adapter
        search.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) = refresh()
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        unlock()
    }

    private fun unlock() {
        val auth = BIOMETRIC_WEAK or DEVICE_CREDENTIAL
        if (BiometricManager.from(this).canAuthenticate(auth) != BiometricManager.BIOMETRIC_SUCCESS) {
            Toast.makeText(this, "Perangkat tanpa kunci layar — password tidak terlindungi. Pasang kunci layar.", Toast.LENGTH_LONG).show()
            unlocked = true; refresh(); return
        }
        BiometricPrompt(this, ContextCompat.getMainExecutor(this), object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) { unlocked = true; refresh() }
            override fun onAuthenticationError(code: Int, msg: CharSequence) { finish() }
        }).authenticate(BiometricPrompt.PromptInfo.Builder()
            .setTitle("Buka password tersimpan")
            .setSubtitle("Verifikasi identitas Anda")
            .setAllowedAuthenticators(auth).build())
    }

    private var unlocked = false

    private fun refresh() {
        if (!unlocked) return
        val q = search.text.toString().lowercase()
        shown = Vault.entries.filter { q.isBlank() || it.host.contains(q) || it.username.lowercase().contains(q) }
            .sortedBy { it.host }
        // pakai ulang adapter bookmark: judul = situs, baris kedua = username, url = id entri
        adapter.submit(shown.map { Store.Entry(it.id, "${it.host}\n${it.username.ifBlank { "(tanpa username)" }}", 0) })
        val empty = findViewById<TextView>(R.id.empty)
        empty.text = if (Vault.broken) "⚠ Brankas password tidak bisa dibuka di perangkat ini.\nData tidak diubah; sinkronisasi password dinonaktifkan sementara."
            else if (Vault.entries.isEmpty()) "Belum ada password tersimpan.\nRaja Browser akan menawarkan menyimpan saat Anda login." else "Tidak ditemukan"
        empty.visibility = if (shown.isEmpty()) View.VISIBLE else View.GONE
        findViewById<View>(R.id.list).visibility = if (shown.isEmpty()) View.GONE else View.VISIBLE
    }

    private fun details(c: Vault.Cred) {
        var visible = false
        val tv = TextView(this).apply {
            textSize = 16f; setPadding(60, 30, 60, 10); setTextIsSelectable(false)
            text = "Situs: ${c.host}\nUsername: ${c.username}\nPassword: ••••••••••"
        }
        val dlg = AlertDialog.Builder(this).setTitle(c.host).setView(tv)
            .setPositiveButton("Salin password") { _, _ -> copy(c.password) }
            .setNeutralButton("Tampilkan", null)
            .setNegativeButton("Tutup", null).create()
        dlg.setOnShowListener {
            dlg.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { b ->
                visible = !visible
                tv.text = "Situs: ${c.host}\nUsername: ${c.username}\nPassword: ${if (visible) c.password else "••••••••••"}"
                (b as TextView).text = if (visible) "Sembunyikan" else "Tampilkan"
            }
        }
        dlg.show()
    }

    private fun copy(pass: String) {
        val clip = ClipData.newPlainText("password", pass)
        if (Build.VERSION.SDK_INT >= 33) clip.description.extras = PersistableBundle().apply {
            putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true)
        }
        (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(clip)
        Toast.makeText(this, "Password disalin", Toast.LENGTH_SHORT).show()
    }

    private fun confirmDelete(c: Vault.Cred) {
        AlertDialog.Builder(this).setTitle("Hapus password?")
            .setMessage("${c.username} di ${c.host}")
            .setPositiveButton("Hapus") { _, _ ->
                try { Vault.remove(c) } catch (e: Exception) { Toast.makeText(this, "Gagal menghapus: ${e.message}", Toast.LENGTH_LONG).show() }
                refresh()
            }
            .setNegativeButton("Batal", null).show()
    }
}
