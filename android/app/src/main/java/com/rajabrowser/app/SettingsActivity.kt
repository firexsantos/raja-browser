package com.rajabrowser.app

import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import androidx.core.content.ContextCompat
import com.google.android.material.appbar.MaterialToolbar
import com.google.android.material.button.MaterialButton

/** Layar pengaturan fitur. */
class SettingsActivity : AppCompatActivity() {

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Prefs.init(applicationContext)
        Store.init(applicationContext)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            fitsSystemWindows = true
            setBackgroundColor(ContextCompat.getColor(context, R.color.bg))
        }
        val bar = MaterialToolbar(this).apply {
            title = "Pengaturan"
            setNavigationIcon(R.drawable.ic_back)
            setNavigationOnClickListener { finish() }
            setBackgroundColor(ContextCompat.getColor(context, R.color.toolbar))
            setTitleTextColor(ContextCompat.getColor(context, R.color.text))
        }
        root.addView(bar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(8), dp(8), dp(8), dp(24)) }
        root.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))

        fun header(text: String) = list.addView(TextView(this).apply {
            this.text = text
            setTextColor(ContextCompat.getColor(context, R.color.accent))
            textSize = 13f
            setPadding(dp(12), dp(18), dp(12), dp(6))
        })

        fun toggle(title: String, sub: String, get: () -> Boolean, set: (Boolean) -> Unit) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
                setPadding(dp(12), dp(10), dp(12), dp(10))
            }
            val texts = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            texts.addView(TextView(this).apply {
                text = title; textSize = 16f; setTextColor(ContextCompat.getColor(context, R.color.text))
            })
            texts.addView(TextView(this).apply {
                text = sub; textSize = 13f; setTextColor(ContextCompat.getColor(context, R.color.muted))
            })
            row.addView(texts, LinearLayout.LayoutParams(0, WRAP_CONTENT, 1f))
            val sw = SwitchCompat(this).apply { isChecked = get(); setOnCheckedChangeListener { _, v -> set(v) } }
            row.addView(sw)
            row.setOnClickListener { sw.toggle() }
            list.addView(row)
        }

        header("PEMBLOKIRAN")
        toggle("Pemblokir iklan & pelacak", "Blokir ±125 rb domain iklan/pelacak", { Prefs.adblock }, { Prefs.adblock = it })
        toggle("Pemblokir popup", "Blokir jendela/tab iklan yang terbuka sendiri saat mengetuk halaman", { Prefs.popupBlock }, { Prefs.popupBlock = it })
        toggle("Iklan YouTube", "Hapus iklan video di YouTube", { Prefs.ytAdblock }, { Prefs.ytAdblock = it })
        toggle("Penghilang banner cookie", "Tolak/tutup pop-up persetujuan cookie otomatis", { Prefs.cookieBanners }, { Prefs.cookieBanners = it })

        header("VIDEO")
        toggle("SponsorBlock", "Lewati sponsor, intro, ajakan subscribe di YouTube", { Prefs.sponsorBlock }, { Prefs.sponsorBlock = it })
        toggle("Pengatur kecepatan video", "Ingat kecepatan per situs (atur lewat menu)", { Prefs.videoSpeed }, { Prefs.videoSpeed = it })

        header("PENCARIAN")
        val engineRow = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(10), dp(12), dp(10)) }
        engineRow.addView(TextView(this).apply { text = "Mesin pencari"; textSize = 16f; setTextColor(ContextCompat.getColor(context, R.color.text)) })
        val engineSub = TextView(this).apply { text = Prefs.searchEngine; textSize = 13f; setTextColor(ContextCompat.getColor(context, R.color.muted)) }
        engineRow.addView(engineSub)
        engineRow.setOnClickListener {
            val names = Prefs.engines.keys.toTypedArray()
            AlertDialog.Builder(this).setTitle("Mesin pencari")
                .setSingleChoiceItems(names, names.indexOf(Prefs.searchEngine)) { d, i ->
                    Prefs.searchEngine = names[i]; engineSub.text = names[i]; d.dismiss()
                }.setNegativeButton("Batal", null).show()
        }
        list.addView(engineRow)

        header("TAMPILAN")
        toggle("Tarik untuk muat ulang", "Tarik halaman ke bawah saat sudah di paling atas untuk memuat ulang",
            { Prefs.pullToRefresh }, { Prefs.pullToRefresh = it })

        header("UPDATE")
        toggle("Periksa update otomatis", "Cek rilis baru di GitHub saat aplikasi dibuka (maks. tiap 12 jam)",
            { Prefs.autoUpdate }, { Prefs.autoUpdate = it })
        list.addView(MaterialButton(this, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            text = "Periksa update sekarang"
            setOnClickListener { Updater.check(this@SettingsActivity, manual = true) }
        }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { setMargins(dp(12), dp(4), dp(12), 0) })

        header("PENGEMBANG")
        toggle("Debug jarak jauh (DevTools)", "Sambungkan HP lewat USB, lalu buka chrome://inspect di Chrome komputer",
            { Prefs.remoteDebug }, { Prefs.remoteDebug = it; android.webkit.WebView.setWebContentsDebuggingEnabled(it) })

        header("DATA")
        list.addView(MaterialButton(this, null, com.google.android.material.R.attr.materialButtonOutlinedStyle).apply {
            text = "Hapus semua riwayat"
            setOnClickListener {
                AlertDialog.Builder(this@SettingsActivity).setTitle("Hapus riwayat?")
                    .setMessage("Semua riwayat penjelajahan akan dihapus. Bookmark tidak terpengaruh.")
                    .setPositiveButton("Hapus") { _, _ -> Store.clearHistory() }
                    .setNegativeButton("Batal", null).show()
            }
        }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { setMargins(dp(12), dp(4), dp(12), 0) })

        list.addView(TextView(this).apply {
            text = "Raja Browser ${packageManager.getPackageInfo(packageName, 0).versionName}"
            setTextColor(ContextCompat.getColor(context, R.color.muted))
            textSize = 12f; gravity = Gravity.CENTER
            setPadding(0, dp(28), 0, 0)
        })

        setContentView(root)
    }
}
