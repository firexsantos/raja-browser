package com.rajabrowser.gecko

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import org.mozilla.geckoview.GeckoRuntime
import org.mozilla.geckoview.GeckoSession
import org.mozilla.geckoview.GeckoSessionSettings
import org.mozilla.geckoview.GeckoView

/** Prototipe: satu tab GeckoView + bilah alamat, mode privat, dan tombol uji login Google. */
class GeckoActivity : AppCompatActivity() {

    companion object { private var runtime: GeckoRuntime? = null }

    private lateinit var view: GeckoView
    private lateinit var url: EditText
    private lateinit var progress: ProgressBar
    private lateinit var bar: LinearLayout
    private lateinit var modeBtn: Button
    private var session: GeckoSession? = null
    private var canGoBack = false
    private var privateMode = false
    private var currentUrl = ""

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val rt = runtime ?: GeckoRuntime.create(this).also { runtime = it }

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; fitsSystemWindows = true }
        view = GeckoView(this)
        root.addView(view, LinearLayout.LayoutParams(-1, 0, 1f))
        progress = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply { max = 100; visibility = View.GONE }
        root.addView(progress, LinearLayout.LayoutParams(-1, dp(3)))

        bar = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(8), dp(6), dp(4), dp(6)) }
        url = EditText(this).apply {
            hint = "Cari di Google atau ketik alamat"; textSize = 15f; setSingleLine()
            inputType = EditorInfo.TYPE_TEXT_VARIATION_URI; imeOptions = EditorInfo.IME_ACTION_GO
            setPadding(dp(14), dp(8), dp(14), dp(8))
            setOnEditorActionListener { _, _, _ -> go(text.toString()); true }
        }
        bar.addView(url, LinearLayout.LayoutParams(0, dp(42), 1f))
        fun btn(label: String, onClick: () -> Unit) = Button(this, null, android.R.attr.borderlessButtonStyle).apply {
            text = label; textSize = 13f; isAllCaps = false; minWidth = 0; setPadding(dp(10), 0, dp(10), 0); setOnClickListener { onClick() }
        }.also { bar.addView(it, LinearLayout.LayoutParams(-2, dp(42))) }
        btn("⟳") { session?.reload() }
        modeBtn = btn("Privat") { privateMode = !privateMode; openSession(rt, "https://www.google.com") }
        btn("Tes login") { go("https://accounts.google.com/ServiceLogin") }
        root.addView(bar)
        root.addView(TextView(this).apply {
            text = "Prototipe GeckoView (mesin Firefox ${org.mozilla.geckoview.BuildConfig.MOZILLA_VERSION}) — hanya untuk uji login Google"
            textSize = 11f; gravity = Gravity.CENTER; setPadding(0, 0, 0, dp(4))
        })
        setContentView(root)

        openSession(rt, intent?.dataString ?: "https://www.google.com")
    }

    private fun openSession(rt: GeckoRuntime, start: String) {
        session?.let { view.releaseSession(); it.close() }
        val s = GeckoSession(GeckoSessionSettings.Builder().usePrivateMode(privateMode).build())
        s.navigationDelegate = object : GeckoSession.NavigationDelegate {
            override fun onCanGoBack(session: GeckoSession, v: Boolean) { canGoBack = v }
            override fun onLocationChange(session: GeckoSession, u: String?, perms: MutableList<GeckoSession.PermissionDelegate.ContentPermission>, hasUserGesture: Boolean) {
                currentUrl = u ?: ""; if (!url.hasFocus()) url.setText(currentUrl)
            }
        }
        s.progressDelegate = object : GeckoSession.ProgressDelegate {
            override fun onProgressChange(session: GeckoSession, p: Int) { progress.progress = p; progress.visibility = if (p in 1..99) View.VISIBLE else View.GONE }
        }
        s.open(rt)
        view.setSession(s)
        session = s
        style()
        s.loadUri(start)
    }

    /** Warna ungu untuk mode privat, sama seperti Raja Browser. */
    private fun style() {
        val p = privateMode
        val dark = (resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES
        val barC = if (p) 0xFF2A1556.toInt() else if (dark) 0xFF2B2A33.toInt() else 0xFFF9F9FB.toInt()
        val fieldC = if (p) 0xFF45337F.toInt() else if (dark) 0xFF42414D.toInt() else 0xFFECECF1.toInt()
        val textC = if (p || dark) Color.WHITE else 0xFF15141A.toInt()
        (bar.parent as View).setBackgroundColor(barC); bar.setBackgroundColor(barC)
        url.background = GradientDrawable().apply { setColor(fieldC); cornerRadius = dp(10).toFloat() }
        url.setTextColor(textC); url.setHintTextColor(if (p) 0xFFCFC3FF.toInt() else 0xFF8F8F9D.toInt())
        for (i in 0 until bar.childCount) (bar.getChildAt(i) as? Button)?.setTextColor(textC)
        modeBtn.text = if (p) "Biasa" else "Privat"
        url.hint = if (p) "Tab privat · cari di Google" else "Cari di Google atau ketik alamat"
        @Suppress("DEPRECATION") run { window.statusBarColor = barC; window.navigationBarColor = barC }
    }

    private fun go(input: String) {
        val q = input.trim(); if (q.isEmpty()) return
        val target = when {
            q.startsWith("http://") || q.startsWith("https://") -> q
            !q.contains(' ') && Regex("^[\\w-]+(\\.[\\w-]+)+(:\\d+)?(/.*)?$").matches(q) -> "https://$q"
            else -> "https://www.google.com/search?q=" + android.net.Uri.encode(q)
        }
        session?.loadUri(target)
        url.clearFocus()
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(url.windowToken, 0)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (canGoBack) session?.goBack() else @Suppress("DEPRECATION") super.onBackPressed()
    }
}
