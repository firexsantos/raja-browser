package com.rajabrowser.app

import android.annotation.SuppressLint
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.webkit.ProfileStore
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONObject
import org.json.JSONTokener
import com.rajabrowser.app.databinding.ActivityMainBinding
import androidx.webkit.WebViewAssetLoader

class MainActivity : AppCompatActivity() {

    private lateinit var ui: ActivityMainBinding
    private val tabs = ArrayList<Tab>()
    private var current = -1

    private val searchTpl get() = Prefs.searchTemplate
    private val home get() = HOME

    companion object {
        /** Beranda bawaan (assets/home/home.html), disajikan lewat WebViewAssetLoader. */
        const val HOME = "https://appassets.androidplatform.net/assets/home/home.html"
        fun isHome(url: String?) = url != null && url.startsWith(HOME)
    }
    private fun homeFor(incognito: Boolean) = if (incognito) "$HOME?private=1" else HOME
    private val assetLoader by lazy {
        WebViewAssetLoader.Builder().addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this)).build()
    }

    class Tab(val view: WebView, var incognito: Boolean, val container: String? = null) {
        var title: String = "Tab Baru"
        var pageHost: String? = null
        var ytHandler: ScriptHandler? = null
        var pwPromptedUrl: String? = null
        @Volatile var ptrAtTop = true          // dilaporkan pull_refresh.js
        var thumb: Bitmap? = null              // pratinjau untuk daftar tab
        // popup yang belum diputuskan: tab dibuat di latar, baru ditampilkan bila lolos pemblokir popup
        @Volatile var popupPending = false
        var popupOpener: Tab? = null
        var popupOpenerHost: String? = null
        var popupTappedLink = false
    }

    /** Setiap sesi privat memakai profil baru (nama unik), jadi sisa sesi lama tidak mungkin terbawa
     *  walau penghapusan profil tertunda karena WebView belum benar-benar dilepas. */
    private var privateProfile = newPrivateName()
    private fun newPrivateName() = "Privat-" + System.currentTimeMillis().toString(36)
    private val profilesSupported get() = WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityMainBinding.inflate(layoutInflater)
        setContentView(ui.root)
        Prefs.init(applicationContext)
        AdBlocker.load(applicationContext)
        AdBlocker.enabled = Prefs.adblock
        Addons.load(applicationContext)
        Store.init(applicationContext)
        Vault.init(applicationContext)
        SyncManager.init(applicationContext)
        WebView.setWebContentsDebuggingEnabled(Prefs.remoteDebug)

        ui.btnReload.setOnClickListener { ui.urlBar.setText("") }      // tombol × saat mengetik
        ui.btnTabs.setOnClickListener { showTabs() }
        ui.btnMenu.setOnClickListener { showMenu() }
        ui.swipe.setOnRefreshListener { web()?.reload() }
        // Tanyakan ke WebView aktif (bukan wadahnya) + laporan skrip halaman untuk kotak gulir di dalam halaman
        ui.swipe.setOnChildScrollUpCallback { _, _ ->
            val t = tabs.getOrNull(current) ?: return@setOnChildScrollUpCallback true
            t.view.scrollY > 0 || t.view.canScrollVertically(-1) || !t.ptrAtTop
        }
        ui.urlBar.setOnEditorActionListener { _, _, _ -> go(ui.urlBar.text.toString()); true }
        ui.urlBar.setOnFocusChangeListener { _, has ->
            val u = web()?.url
            ui.urlBar.setText(if (has) (if (isHome(u) || u == null) "" else u) else displayUrl(u))
            if (has) ui.urlBar.post { ui.urlBar.selectAll() } else hideKeyboard()
            updateOmniboxIcons()
        }
        ui.urlBar.addTextChangedListener(object : android.text.TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun afterTextChanged(s: android.text.Editable?) { updateOmniboxIcons() }
        })
        Updater.onStateChanged = { refreshBadge() }
        refreshBadge()

        // sisa tab privat dari sesi sebelumnya (mis. aplikasi dimatikan paksa) dibuang
        if (profilesSupported) deleteOldPrivateProfiles()

        if (Prefs.autoUpdate) ui.root.postDelayed({ if (!isFinishing) Updater.check(this, manual = false) }, 4000)

        val startUrl = intent?.dataString ?: home
        newTab(startUrl, false)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.dataString?.let { newTab(it, false) }
    }

    override fun onDestroy() {
        if (Updater.onStateChanged != null) Updater.onStateChanged = null
        super.onDestroy()
    }

    // ---------------------------------------------------------------- bilah alamat
    /** Saat tidak diedit hanya domain yang ditampilkan (seperti Firefox); alamat lengkap muncul saat diketuk. */
    private fun displayUrl(url: String?): String = when {
        url == null || isHome(url) || url == "about:blank" -> ""
        else -> Uri.parse(url).host?.removePrefix("www.") ?: url
    }

    private fun refreshUrlBar() {
        if (!ui.urlBar.hasFocus()) ui.urlBar.setText(displayUrl(web()?.url))
        updateOmniboxIcons()
    }

    private fun updateOmniboxIcons() {
        val editing = ui.urlBar.hasFocus()
        ui.btnReload.visibility = if (editing && ui.urlBar.text.isNotEmpty()) View.VISIBLE else View.GONE
        val u = web()?.url
        ui.lockIcon.setImageResource(when {
            editing || u == null || isHome(u) -> R.drawable.ic_search
            u.startsWith("https://") -> R.drawable.ic_lock
            else -> R.drawable.ic_lock_open
        })
    }

    private fun refreshBadge() {
        ui.menuBadge.visibility = if (Updater.availableVersion(this) != null) View.VISIBLE else View.GONE
    }

    private fun web(): WebView? = if (current in tabs.indices) tabs[current].view else null

    // ---------------------------------------------------------------- tab
    @SuppressLint("SetJavaScriptEnabled")
    private fun containerProfile(name: String) = "Container-$name"

    private fun newTab(url: String?, incognito: Boolean, container: String? = null, background: Boolean = false): Tab {
        val wv = WebView(this)
        // container: profil terpisah (cookie & penyimpanan sendiri), seperti container di desktop
        var cont = container
        if (cont != null && !incognito) {
            if (profilesSupported) { try { WebViewCompat.setProfile(wv, containerProfile(cont)) } catch (_: Exception) { cont = null } }
            else { toast("Container butuh WebView versi baru (perbarui Android System WebView)"); cont = null }
        }
        // tab privat: profil terpisah (cookie, storage, cache sendiri) bila WebView mendukung
        if (incognito && profilesSupported) {
            if (tabs.none { it.incognito }) privateProfile = newPrivateName()      // sesi privat baru
            try { WebViewCompat.setProfile(wv, privateProfile) } catch (_: Exception) { warnNoIsolation() }
        } else if (incognito) warnNoIsolation()
        wv.layoutParams = android.view.ViewGroup.LayoutParams(-1, -1)
        val s = wv.settings
        s.javaScriptEnabled = true
        s.domStorageEnabled = true
        s.loadWithOverviewMode = true
        s.useWideViewPort = true
        s.builtInZoomControls = true
        s.displayZoomControls = false
        s.setSupportZoom(true)
        s.mediaPlaybackRequiresUserGesture = true
        s.setSupportMultipleWindows(true)
        s.javaScriptCanOpenWindowsAutomatically = !Prefs.popupBlock   // window.open tanpa ketukan diblokir WebView
        s.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        s.cacheMode = WebSettings.LOAD_DEFAULT

        val cm = CookieManager.getInstance()
        cm.setAcceptThirdPartyCookies(wv, !incognito)
        if (incognito) cm.setAcceptCookie(true)

        if (incognito && !profilesSupported) s.cacheMode = WebSettings.LOAD_NO_CACHE

        val tab = Tab(wv, incognito, cont)
        wv.addJavascriptInterface(Addons.Bridge(wv), "__rajaBridge")
        tab.ytHandler = Addons.installDocumentStart(wv)
        // posisi gulir dari halaman (untuk tarik-untuk-muat-ulang)
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(wv, "__rajaPtr", setOf("*")) { _, msg, _, isMainFrame, _ ->
                if (isMainFrame) tab.ptrAtTop = msg.data == "1"
            }
            if (Addons.documentStartSupported) try {
                WebViewCompat.addDocumentStartJavaScript(wv, Addons.script("pull_refresh"), setOf("*"))
            } catch (_: Exception) { }
        }
        // pesan formulir login: origin asli & frame utama diketahui, jadi iframe pihak ketiga diabaikan
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(wv, "__rajaPw", setOf("*")) { _, msg, origin, isMainFrame, _ ->
                if (isMainFrame) onFormMessage(tab, msg.data ?: "", origin)
            }
        }
        wv.webViewClient = RajaWebClient(tab)
        wv.webChromeClient = RajaChromeClient(tab)
        wv.setDownloadListener { dl, ua, cd, mime, _ ->
            try {
                val req = DownloadManager.Request(Uri.parse(dl))
                req.setMimeType(mime)
                val name = URLUtil.guessFileName(dl, cd, mime)
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
                (getSystemService(DOWNLOAD_SERVICE) as DownloadManager).enqueue(req)
                toast("⬇ Mengunduh $name")
            } catch (e: Exception) { toast("Unduhan gagal: ${e.message}") }
        }

        tabs.add(tab)
        if (background) return tab
        switchTo(tabs.size - 1)
        if (!url.isNullOrEmpty()) go(url) else { ui.urlBar.setText(""); ui.urlBar.requestFocus() }
        return tab
    }

    private fun switchTo(i: Int) {
        if (i !in tabs.indices) return
        tabs.getOrNull(current)?.let { capture(it) }
        ui.webContainer.removeAllViews()
        current = i
        ui.webContainer.addView(tabs[i].view)
        updateTabCount()
        applyTabStyle(tabs[i])
        ui.swipe.isEnabled = Prefs.pullToRefresh
        val w = tabs[i].view
        ui.urlBar.clearFocus(); refreshUrlBar()
        ui.progress.visibility = if (w.progress in 1..99) View.VISIBLE else View.GONE
    }

    private fun closeTab(i: Int) {
        if (i !in tabs.indices) return
        val t = tabs.removeAt(i)
        t.view.loadUrl("about:blank"); t.view.removeAllViews(); t.view.destroy()
        if (t.incognito && tabs.none { it.incognito }) wipePrivate()
        if (tabs.isEmpty()) { newTab(homeFor(false), false); return }
        switchTo(if (current >= tabs.size) tabs.size - 1 else current.coerceAtMost(tabs.size - 1))
    }

    /** WebView lama tidak bisa memisahkan cookie tab privat — beri tahu, jangan diam-diam. */
    private var warnedIsolation = false
    private fun warnNoIsolation() {
        if (warnedIsolation) return
        warnedIsolation = true
        ui.root.post {
            AlertDialog.Builder(this).setTitle("Tab privat terbatas")
                .setMessage("Android System WebView di HP ini belum mendukung profil terpisah, sehingga cookie dan login " +
                    "di tab privat masih bercampur dengan tab biasa (riwayat Raja Browser tetap tidak dicatat).\n\n" +
                    "Perbarui \"Android System WebView\" dan \"Chrome\" di Play Store agar tab privat benar-benar terpisah.")
                .setPositiveButton("Buka Play Store") { _, _ ->
                    try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=com.google.android.webview"))) }
                    catch (_: Exception) { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=com.google.android.webview"))) }
                }.setNegativeButton("Mengerti", null).show()
        }
    }

    /** Hapus seluruh jejak tab privat setelah tab privat terakhir ditutup. */
    private fun wipePrivate() {
        if (!profilesSupported) return
        val name = privateProfile
        // kosongkan isinya SEKARANG (cookie, localStorage, IndexedDB, dll.) …
        try {
            val prof = ProfileStore.getInstance().getProfile(name)
            prof?.cookieManager?.removeAllCookies(null)
            prof?.cookieManager?.flush()
            prof?.webStorage?.deleteAllData()
            prof?.geolocationPermissions?.clearAll()
        } catch (_: Exception) { }
        // … lalu hapus profilnya setelah WebView benar-benar dilepas (dicoba beberapa kali)
        fun tryDelete(attempt: Int) {
            val ok = try { ProfileStore.getInstance().deleteProfile(name) } catch (_: Exception) { false }
            if (!ok && attempt < 5) ui.root.postDelayed({ tryDelete(attempt + 1) }, 1500L * (attempt + 1))
        }
        ui.root.postDelayed({ tryDelete(0) }, 500)
    }

    /** Hapus semua profil privat sisa sesi sebelumnya (mis. aplikasi ditutup paksa). */
    private fun deleteOldPrivateProfiles() {
        try {
            val store = ProfileStore.getInstance()
            store.allProfileNames.filter { (it == "Privat" || it.startsWith("Privat-")) && it != privateProfile }
                .forEach { n -> try { store.deleteProfile(n) } catch (_: Exception) { } }
        } catch (_: Exception) { }
    }

    /** Tab privat diberi warna ungu gelap + ikon, supaya langsung terlihat bedanya. */
    private fun applyTabStyle(t: Tab) {
        val p = t.incognito
        fun c(id: Int) = androidx.core.content.ContextCompat.getColor(this, id)
        val bar = c(if (p) R.color.private_bar else R.color.toolbar)
        val text = c(if (p) R.color.private_text else R.color.text)
        val muted = c(if (p) R.color.private_muted else R.color.muted)
        ui.root.setBackgroundColor(bar)                 // juga mewarnai area status bar (edge-to-edge)
        ui.bottomBar.setBackgroundColor(bar)
        (ui.omnibox.background.mutate() as android.graphics.drawable.GradientDrawable)
            .setColor(c(if (p) R.color.private_field else R.color.field))
        ui.urlBar.setTextColor(text); ui.urlBar.setHintTextColor(muted)
        ui.urlBar.hint = if (p) "Tab privat · cari di ${Prefs.searchEngine}" else "Cari di ${Prefs.searchEngine} atau ketik alamat"
        ui.privateIcon.visibility = if (p) View.VISIBLE else View.GONE
        // keyboard (Gboard dll.) tidak boleh mengingat ketikan di tab privat
        val noLearn = android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
        val ime = if (p) ui.urlBar.imeOptions or noLearn else ui.urlBar.imeOptions and noLearn.inv()
        if (ime != ui.urlBar.imeOptions) { ui.urlBar.imeOptions = ime; (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager).restartInput(ui.urlBar) }
        val tint = android.content.res.ColorStateList.valueOf(text)
        ui.btnMenu.imageTintList = tint
        ui.lockIcon.imageTintList = android.content.res.ColorStateList.valueOf(muted)
        ui.btnReload.imageTintList = android.content.res.ColorStateList.valueOf(muted)
        ui.tabCount.setTextColor(text)
        (ui.tabCount.background.mutate() as android.graphics.drawable.GradientDrawable).setStroke(
            (2 * resources.displayMetrics.density).toInt(), muted)
        @Suppress("DEPRECATION")
        run { window.statusBarColor = bar; window.navigationBarColor = bar }
        androidx.core.view.WindowCompat.getInsetsController(window, window.decorView).apply {
            val light = !p && !isDark()
            isAppearanceLightStatusBars = light; isAppearanceLightNavigationBars = light
        }
    }

    private fun updateTabCount() { ui.tabCount.text = tabs.size.toString() }

    /** Pratinjau kecil tab untuk daftar tab. */
    private fun capture(t: Tab) {
        val w = t.view
        if (w.width <= 0 || w.height <= 0 || w.parent == null) return
        try {
            val scale = 0.35f
            val h = minOf(w.height, (w.width * 0.9f).toInt())
            val bmp = Bitmap.createBitmap((w.width * scale).toInt().coerceAtLeast(1), (h * scale).toInt().coerceAtLeast(1), Bitmap.Config.RGB_565)
            val cv = android.graphics.Canvas(bmp); cv.scale(scale, scale); w.draw(cv)
            t.thumb = bmp
        } catch (_: Throwable) { }
    }

    // ---------------------------------------------------------------- lembar bawah (bottom sheet)
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun col(id: Int) = androidx.core.content.ContextCompat.getColor(this, id)

    private class Pal(val sheet: Int, val card: Int, val text: Int, val muted: Int, val line: Int, val accent: Int, val dark: Boolean)
    private fun palette(p: Boolean) =
        if (p) Pal(col(R.color.private_sheet), col(R.color.private_card), col(R.color.private_text), col(R.color.private_muted),
                   col(R.color.private_field), 0xFFC9B8FF.toInt(), true)
        else Pal(col(R.color.sheet), col(R.color.card), col(R.color.text), col(R.color.muted), col(R.color.divider), col(R.color.accent), isDark())

    private fun rounded(color: Int, r: Float, top: Boolean = false) = android.graphics.drawable.GradientDrawable().apply {
        setColor(color)
        if (top) cornerRadii = floatArrayOf(r, r, r, r, 0f, 0f, 0f, 0f) else cornerRadius = r
    }

    private fun sheet(pal: Pal, build: (android.widget.LinearLayout, com.google.android.material.bottomsheet.BottomSheetDialog) -> Unit) {
        val d = com.google.android.material.bottomsheet.BottomSheetDialog(this)
        val root = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            background = rounded(pal.sheet, dp(18).toFloat(), top = true)
            setPadding(0, 0, 0, dp(12))
        }
        root.addView(View(this).apply { background = rounded(pal.muted, dp(2).toFloat()); alpha = 0.45f },
            android.widget.LinearLayout.LayoutParams(dp(36), dp(4)).apply {
                gravity = android.view.Gravity.CENTER_HORIZONTAL; topMargin = dp(10); bottomMargin = dp(8) })
        build(root, d)
        d.setContentView(root)
        d.setOnShowListener {
            d.findViewById<View>(com.google.android.material.R.id.design_bottom_sheet)?.setBackgroundColor(android.graphics.Color.TRANSPARENT)
            d.window?.let { w ->
                @Suppress("DEPRECATION") run { w.navigationBarColor = pal.sheet }
                androidx.core.view.WindowCompat.getInsetsController(w, w.decorView).isAppearanceLightNavigationBars = !pal.dark
            }
        }
        d.behavior.skipCollapsed = true
        d.behavior.state = com.google.android.material.bottomsheet.BottomSheetBehavior.STATE_EXPANDED
        d.show()
    }

    private fun tint(v: android.widget.ImageView, c: Int) { v.imageTintList = android.content.res.ColorStateList.valueOf(c) }

    // ---------------------------------------------------------------- daftar tab
    private fun showTabs() {
        tabs.getOrNull(current)?.let { capture(it) }
        showTabTray(tabs.getOrNull(current)?.incognito == true)
    }

    private fun showTabTray(privateMode: Boolean) {
        val pal = palette(privateMode)
        sheet(pal) { root, d ->
            // ---- kepala: segmen Tab | Privat, tombol tambah
            val head = android.widget.LinearLayout(this).apply {
                orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL
                setPadding(dp(16), dp(4), dp(8), dp(8))
            }
            val seg = android.widget.LinearLayout(this).apply {
                orientation = android.widget.LinearLayout.HORIZONTAL
                background = rounded(pal.card, dp(20).toFloat()); setPadding(dp(3), dp(3), dp(3), dp(3))
            }
            fun segBtn(label: String, icon: Int, active: Boolean, onClick: () -> Unit) {
                val b = android.widget.TextView(this).apply {
                    text = label; textSize = 14f; gravity = android.view.Gravity.CENTER
                    setPadding(dp(14), dp(7), dp(16), dp(7)); compoundDrawablePadding = dp(6)
                    val dr = androidx.core.content.ContextCompat.getDrawable(context, icon)!!.mutate()
                    dr.setBounds(0, 0, dp(18), dp(18))
                    val fg = if (active) (if (privateMode) 0xFF1A0B3D.toInt() else android.graphics.Color.WHITE) else pal.text
                    dr.setTint(fg); setCompoundDrawables(dr, null, null, null); setTextColor(fg)
                    typeface = android.graphics.Typeface.DEFAULT_BOLD
                    if (active) background = rounded(pal.accent, dp(17).toFloat())
                    setOnClickListener { onClick() }
                }
                seg.addView(b)
            }
            val nNormal = tabs.count { !it.incognito }; val nPriv = tabs.count { it.incognito }
            segBtn("Tab $nNormal", R.drawable.ic_tab, !privateMode) { if (privateMode) { d.dismiss(); showTabTray(false) } }
            segBtn("Privat $nPriv", R.drawable.ic_incognito, privateMode) { if (!privateMode) { d.dismiss(); showTabTray(true) } }
            head.addView(seg)
            head.addView(View(this), android.widget.LinearLayout.LayoutParams(0, 1, 1f))
            val closeAll = android.widget.TextView(this).apply {
                text = "Tutup semua"; textSize = 14f; setTextColor(pal.muted); setPadding(dp(10), dp(10), dp(10), dp(10))
                setOnClickListener {
                    val idx = tabs.indices.filter { tabs[it].incognito == privateMode }.reversed()
                    if (idx.isEmpty()) return@setOnClickListener
                    d.dismiss(); idx.forEach { closeTabQuiet(it) }; afterClose()
                }
            }
            head.addView(closeAll)
            root.addView(head)

            // ---- isi: kisi 2 kolom
            val list = tabs.withIndex().filter { it.value.incognito == privateMode && !it.value.popupPending }
            val grid = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(12), dp(8)) }
            if (list.isEmpty()) {
                grid.addView(android.widget.LinearLayout(this).apply {
                    orientation = android.widget.LinearLayout.VERTICAL; gravity = android.view.Gravity.CENTER_HORIZONTAL
                    setPadding(dp(24), dp(36), dp(24), dp(36))
                    addView(android.widget.ImageView(context).apply { setImageResource(if (privateMode) R.drawable.ic_incognito else R.drawable.ic_home); tint(this, pal.muted) },
                        android.widget.LinearLayout.LayoutParams(dp(48), dp(48)))
                    addView(android.widget.TextView(context).apply {
                        text = if (privateMode) "Belum ada tab privat" else "Belum ada tab"; textSize = 17f; setTextColor(pal.text)
                        typeface = android.graphics.Typeface.DEFAULT_BOLD; setPadding(0, dp(12), 0, dp(4)); gravity = android.view.Gravity.CENTER
                    })
                    addView(android.widget.TextView(context).apply {
                        text = if (privateMode) "Riwayat, cookie, dan data situs dari tab privat dihapus otomatis saat tab privat terakhir ditutup."
                               else "Ketuk + untuk membuka tab baru."
                        textSize = 13f; setTextColor(pal.muted); gravity = android.view.Gravity.CENTER
                    })
                })
            }
            var row: android.widget.LinearLayout? = null
            list.forEachIndexed { n, (i, t) ->
                if (n % 2 == 0) {
                    row = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL }
                    grid.addView(row)
                }
                row!!.addView(tabCard(t, i == current, pal, d), android.widget.LinearLayout.LayoutParams(0, -2, 1f).apply { setMargins(dp(4), dp(4), dp(4), dp(4)) })
            }
            if (list.size % 2 == 1) row!!.addView(View(this), android.widget.LinearLayout.LayoutParams(0, 1, 1f).apply { setMargins(dp(4), 0, dp(4), 0) })
            root.addView(androidx.core.widget.NestedScrollView(this).apply { addView(grid) },
                android.widget.LinearLayout.LayoutParams(-1, 0, 1f))

            // ---- tombol tab baru (lebar penuh, seperti FAB Firefox)
            root.addView(com.google.android.material.button.MaterialButton(this).apply {
                text = if (privateMode) "Tab privat baru" else "Tab baru"
                setIconResource(R.drawable.ic_add); iconGravity = com.google.android.material.button.MaterialButton.ICON_GRAVITY_TEXT_START
                backgroundTintList = android.content.res.ColorStateList.valueOf(pal.accent)
                val fg = if (privateMode) 0xFF1A0B3D.toInt() else android.graphics.Color.WHITE
                setTextColor(fg); iconTint = android.content.res.ColorStateList.valueOf(fg)
                cornerRadius = dp(24); insetTop = 0; insetBottom = 0
                setOnClickListener { d.dismiss(); newTab(homeFor(privateMode), privateMode) }
            }, android.widget.LinearLayout.LayoutParams(-1, dp(48)).apply { setMargins(dp(16), dp(8), dp(16), dp(4)) })
        }
    }

    private fun tabCard(t: Tab, active: Boolean, pal: Pal, d: android.app.Dialog): View {
        val card = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            background = rounded(pal.card, dp(14).toFloat()).apply { if (active) setStroke(dp(2), pal.accent) }
            setPadding(dp(2), dp(2), dp(2), dp(2)); clipToOutline = true
            setOnClickListener { d.dismiss(); tabs.indexOf(t).takeIf { it >= 0 }?.let { switchTo(it) } }
        }
        val top = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL
            setPadding(dp(10), 0, 0, 0)
        }
        val u = t.view.url
        top.addView(android.widget.TextView(this).apply {
            text = (t.container?.let { "[$it] " } ?: "") + when { isHome(u) -> "Beranda"; else -> t.title.ifBlank { displayUrl(u).ifBlank { "Tab Baru" } } }
            textSize = 13f; setTextColor(pal.text); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END
        }, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
        top.addView(android.widget.ImageButton(this).apply {
            setImageResource(R.drawable.ic_close); tint(this, pal.muted)
            background = null; contentDescription = "Tutup tab"
            setOnClickListener {
                val i = tabs.indexOf(t); if (i < 0) return@setOnClickListener
                val wasPrivate = t.incognito
                d.dismiss(); closeTabQuiet(i); afterClose()
                if (tabs.any { it.incognito == wasPrivate }) showTabTray(wasPrivate)
            }
        }, android.widget.LinearLayout.LayoutParams(dp(36), dp(36)))
        card.addView(top)
        val img = android.widget.ImageView(this).apply {
            scaleType = android.widget.ImageView.ScaleType.CENTER_CROP
            background = rounded(if (pal.dark) 0xFF1C1B22.toInt() else android.graphics.Color.WHITE, dp(12).toFloat()); clipToOutline = true
            t.thumb?.let { setImageBitmap(it) } ?: run {
                setImageResource(if (t.incognito) R.drawable.ic_incognito else R.drawable.ic_home)
                scaleType = android.widget.ImageView.ScaleType.CENTER; tint(this, pal.muted)
            }
        }
        card.addView(img, android.widget.LinearLayout.LayoutParams(-1, dp(150)))
        return card
    }

    /** Tutup tab tanpa langsung berpindah (dipakai daftar tab). */
    private fun closeTabQuiet(i: Int) {
        if (i !in tabs.indices) return
        val t = tabs.removeAt(i)
        if (i < current) current-- else if (i == current) current = -1
        ui.webContainer.removeView(t.view)
        t.view.loadUrl("about:blank"); t.view.removeAllViews(); t.view.destroy()
        if (t.incognito && tabs.none { it.incognito }) wipePrivate()
    }

    private fun afterClose() {
        if (tabs.isEmpty()) { current = -1; newTab(homeFor(false), false); return }
        if (current !in tabs.indices) {
            current = -1
            ui.webContainer.removeAllViews()
            switchTo(tabs.size - 1)
        } else updateTabCount()
    }

    // ---------------------------------------------------------------- navigasi
    private fun go(input: String) {
        val q = input.trim()
        if (q.isEmpty()) return
        val url = when {
            q.startsWith("http://") || q.startsWith("https://") || q.startsWith("about:") -> q
            q.equals("beranda", true) || q.equals("home", true) -> homeFor(tabs.getOrNull(current)?.incognito == true)
            !q.contains(" ") && q.contains(".") && !q.contains("..") ->
                if (Regex("^[\\w-]+(\\.[\\w-]+)+(:\\d+)?(/.*)?$").matches(q)) "https://$q"
                else String.format(searchTpl, Uri.encode(q))
            else -> String.format(searchTpl, Uri.encode(q))
        }
        web()?.loadUrl(url)
        hideKeyboard()
        ui.urlBar.clearFocus()
    }

    private fun hideKeyboard() {
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
            .hideSoftInputFromWindow(ui.urlBar.windowToken, 0)
    }

    private fun toast(m: String) = Toast.makeText(this, m, Toast.LENGTH_SHORT).show()

    // ---------------------------------------------------------------- sinkron otomatis
    private fun localRev() = Store.bookmarksRev + Vault.rev + (if (SyncManager.syncHistory) Store.historyRev else 0)
    private var syncedRev = -1L

    override fun onResume() {
        super.onResume()
        Updater.resumePending(this)
        val now = System.currentTimeMillis() / 1000
        if (SyncManager.enabled && now - SyncManager.lastSync > 600) {
            val rev = localRev(); SyncManager.syncNow { msg -> if (msg.startsWith("✔")) syncedRev = rev }
        }
    }

    override fun onStop() {
        super.onStop()
        // saat aplikasi ditinggalkan: kirim perubahan (bila ada) — tidak setiap membuka sub-layar
        if (SyncManager.enabled && localRev() != syncedRev && !SyncManager.isRunning) {
            val rev = localRev(); SyncManager.syncNow { msg -> if (msg.startsWith("✔")) syncedRev = rev }
        }
    }

    override fun onBackPressed() {
        if (fullView != null) { exitFullscreen(); return }
        val w = web()
        if (w != null && w.canGoBack()) w.goBack()
        else if (tabs.size > 1) closeTab(current)
        else super.onBackPressed()
    }

    // ---------------------------------------------------------------- menu (lembar bawah ala Firefox)
    private fun showMenu() {
        val t = tabs.getOrNull(current)
        val w = t?.view
        val url = w?.url?.takeIf { !isHome(it) }
        val pal = palette(t?.incognito == true)
        sheet(pal) { root, d ->
            fun act(f: () -> Unit) { d.dismiss(); f() }
            // ---- baris ikon atas: kembali, maju, bagikan, bookmark, muat ulang
            val bar = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.HORIZONTAL; setPadding(dp(8), 0, dp(8), dp(6)) }
            fun icon(res: Int, desc: String, enabled: Boolean = true, color: Int = pal.text, onClick: () -> Unit) {
                bar.addView(android.widget.ImageButton(this).apply {
                    setImageResource(res); tint(this, color); contentDescription = desc
                    background = android.util.TypedValue().let { tv ->
                        theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true)
                        androidx.core.content.ContextCompat.getDrawable(context, tv.resourceId) }
                    isEnabled = enabled; alpha = if (enabled) 1f else 0.35f
                    setOnClickListener { onClick() }
                }, android.widget.LinearLayout.LayoutParams(0, dp(52), 1f))
            }
            icon(R.drawable.ic_back, "Kembali", w?.canGoBack() == true) { act { w?.goBack() } }
            icon(R.drawable.ic_forward, "Maju", w?.canGoForward() == true) { act { w?.goForward() } }
            icon(R.drawable.ic_share, "Bagikan", url != null) { act { url?.let { share(it) } } }
            val marked = url != null && Store.isBookmarked(url)
            icon(if (marked) R.drawable.ic_star else R.drawable.ic_star_border, if (marked) "Hapus bookmark" else "Bookmark",
                url != null, if (marked) col(R.color.gold) else pal.text) {
                act { url?.let { u -> val added = Store.toggleBookmark(u, w.title ?: ""); toast(if (added) "★ Ditambahkan ke bookmark" else "Bookmark dihapus") } }
            }
            val loading = w != null && w.progress < 100
            icon(if (loading) R.drawable.ic_close else R.drawable.ic_reload, if (loading) "Berhenti" else "Muat ulang") {
                act { if (loading) w?.stopLoading() else w?.reload() }
            }
            root.addView(bar)
            root.addView(View(this).apply { setBackgroundColor(pal.line) }, android.widget.LinearLayout.LayoutParams(-1, dp(1)))

            val items = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; setPadding(0, dp(6), 0, dp(6)) }
            fun row(res: Int, label: String, sub: String? = null, checked: Boolean? = null, highlight: Boolean = false, onClick: () -> Unit) {
                val r = android.widget.LinearLayout(this).apply {
                    orientation = android.widget.LinearLayout.HORIZONTAL; gravity = android.view.Gravity.CENTER_VERTICAL
                    setPadding(dp(20), dp(if (sub != null) 9 else 13), dp(16), dp(if (sub != null) 9 else 13))
                    if (highlight) background = rounded(if (t?.incognito == true) 0x33E6C46E else 0x22E6C46E, dp(14).toFloat())
                    else background = android.util.TypedValue().let { tv ->
                        theme.resolveAttribute(android.R.attr.selectableItemBackground, tv, true)
                        androidx.core.content.ContextCompat.getDrawable(context, tv.resourceId) }
                }
                r.addView(android.widget.ImageView(this).apply { setImageResource(res); tint(this, if (highlight) col(R.color.gold) else pal.text) },
                    android.widget.LinearLayout.LayoutParams(dp(22), dp(22)))
                val texts = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; setPadding(dp(20), 0, 0, 0) }
                texts.addView(android.widget.TextView(this).apply {
                    text = label; textSize = 15.5f; setTextColor(pal.text); if (highlight) typeface = android.graphics.Typeface.DEFAULT_BOLD })
                sub?.let { texts.addView(android.widget.TextView(this).apply { text = it; textSize = 12.5f; setTextColor(pal.muted) }) }
                r.addView(texts, android.widget.LinearLayout.LayoutParams(0, -2, 1f))
                if (checked != null) {
                    val sw = androidx.appcompat.widget.SwitchCompat(this).apply { isChecked = checked; isClickable = false; isFocusable = false }
                    r.addView(sw)
                }
                r.setOnClickListener { onClick() }
                items.addView(r, android.widget.LinearLayout.LayoutParams(-1, -2).apply { if (highlight) setMargins(dp(10), dp(2), dp(10), dp(6)) })
            }
            fun divider() = items.addView(View(this).apply { setBackgroundColor(pal.line) },
                android.widget.LinearLayout.LayoutParams(-1, dp(1)).apply { setMargins(dp(62), dp(4), 0, dp(4)) })

            val upd = Updater.availableVersion(this)
            if (upd != null) row(R.drawable.ic_update, "Update ke v$upd", "Versi Anda ${BuildConfig.VERSION_NAME} · ketuk untuk memasang", highlight = true) {
                act { Updater.check(this, manual = true) } }

            row(R.drawable.ic_add, "Tab baru") { act { newTab(homeFor(false), false) } }
            row(R.drawable.ic_incognito, "Tab privat baru") { act { newTab(homeFor(true), true) } }
            row(R.drawable.ic_folder, "Tab baru di container…") { act { containerDialog() } }
            divider()
            row(R.drawable.ic_history, if (t?.incognito == true) "Bookmark" else "Bookmark & riwayat") { act { openLibrary() } }
            row(R.drawable.ic_key, "Password tersimpan") { act { startActivity(Intent(this, PasswordsActivity::class.java)) } }
            if (t != null && url != null && Vault.forHost(Uri.parse(url).host).isNotEmpty())
                row(R.drawable.ic_key, "Isi password di halaman ini") { act { offerAccounts(t, Uri.parse(url).host ?: "", false, manual = true) } }
            row(R.drawable.ic_download, "Unduhan") { act {
                try { startActivity(Intent(DownloadManager.ACTION_VIEW_DOWNLOADS)) } catch (_: Exception) { toast("Aplikasi unduhan tidak ditemukan") } } }
            row(R.drawable.ic_sync, "Sinkronisasi", SyncManager.account()?.username?.let { "Masuk sebagai $it" } ?: "Sinkronkan dengan komputer") {
                act { startActivity(Intent(this, SyncActivity::class.java)) } }
            divider()
            if (w != null) {
                row(R.drawable.ic_search, "Cari di halaman") { act { showFind(w) } }
                row(R.drawable.ic_desktop, "Situs versi desktop", checked = !w.settings.userAgentString.contains("Mobile")) { act { toggleDesktop() } }
                row(R.drawable.ic_book, "Mode baca") { act { readerMode(w) } }
                row(R.drawable.ic_speed, "Kecepatan video") { act { speedDialog(w) } }
                row(R.drawable.ic_camera, "Screenshot & coret") { act { screenshot(w) } }
                row(R.drawable.ic_sparkle, "Panel AI") { act { startActivity(Intent(this, AiActivity::class.java)) } }
                if (url != null) row(R.drawable.ic_sparkle, "Ringkas halaman dengan AI") { act { sendToAi(w) } }
                if (url != null) row(R.drawable.ic_code, "Sumber halaman") { act { viewSource(w) } }
                if (url != null) row(R.drawable.ic_share, "Buka di aplikasi lain") { act {
                    try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage("com.android.chrome")) }
                    catch (_: Exception) { startActivity(Intent.createChooser(Intent(Intent.ACTION_VIEW, Uri.parse(url)), "Buka dengan")) } } }
                divider()
            }
            row(R.drawable.ic_shield, "Pemblokir iklan & pelacak", "${AdBlocker.count()} domain diblokir", checked = AdBlocker.enabled) { act {
                AdBlocker.enabled = !AdBlocker.enabled; Prefs.adblock = AdBlocker.enabled; w?.reload()
                toast(if (AdBlocker.enabled) "Pemblokir aktif" else "Pemblokir mati") } }
            row(R.drawable.ic_home, "Beranda") { act { go(homeFor(t?.incognito == true)) } }
            row(R.drawable.ic_settings, "Pengaturan") { act { settingsLauncher.launch(Intent(this, SettingsActivity::class.java)) } }
            if (upd == null) row(R.drawable.ic_update, "Periksa update", "Raja Browser ${BuildConfig.VERSION_NAME}") { act { Updater.check(this, manual = true) } }

            root.addView(androidx.core.widget.NestedScrollView(this).apply { addView(items) })
        }
    }

    private fun share(u: String) = startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"; putExtra(Intent.EXTRA_TEXT, u) }, "Bagikan"))

    private fun toggleDesktop() {
        val w = web() ?: return
        val s = w.settings
        if (s.userAgentString.contains("Mobile")) {
            s.userAgentString = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 " +
                "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
            s.useWideViewPort = true; s.loadWithOverviewMode = true
        } else {
            s.userAgentString = null
        }
        w.reload()
    }

    private fun showFind(w: WebView) {
        val input = android.widget.EditText(this)
        input.hint = "Cari di halaman"
        AlertDialog.Builder(this).setTitle("Cari di halaman").setView(input)
            .setPositiveButton("Cari") { _, _ -> w.findAllAsync(input.text.toString()) }
            .setNegativeButton("Tutup") { _, _ -> w.clearMatches() }
            .show()
    }

    private val libraryLauncher = registerForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) result.data?.getStringExtra("url")?.let { go(it) }
    }

    private val settingsLauncher = registerForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.StartActivityForResult()
    ) { applySettings() }

    /** Terapkan pengaturan baru ke semua tab yang terbuka. */
    private fun applySettings() {
        AdBlocker.enabled = Prefs.adblock
        ui.swipe.isEnabled = Prefs.pullToRefresh
        for (t in tabs) {
            t.view.settings.javaScriptCanOpenWindowsAutomatically = !Prefs.popupBlock
            t.ytHandler?.remove()
            t.ytHandler = Addons.installDocumentStart(t.view)
        }
        web()?.reload()
    }

    private fun screenshot(w: WebView) {
        try {
            val bmp = android.graphics.Bitmap.createBitmap(w.width, w.height, android.graphics.Bitmap.Config.ARGB_8888)
            w.draw(android.graphics.Canvas(bmp))
            val f = java.io.File(cacheDir, "shot.png")
            f.outputStream().use { bmp.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
            startActivity(Intent(this, AnnotateActivity::class.java).putExtra("path", f.absolutePath))
        } catch (e: Exception) { toast("Screenshot gagal: ${e.message}") }
    }

    private fun sendToAi(w: WebView) {
        w.evaluateJavascript(Addons.script("reader_extract")) { result ->
            try {
                val d = JSONObject(JSONTokener(result).nextValue() as String)
                val sel = d.optString("selection").trim()
                val body = (if (sel.isNotEmpty()) sel else d.optString("text")).take(15000)
                val prompt = (if (sel.isNotEmpty()) "Tolong jelaskan teks berikut" else "Tolong ringkas halaman berikut") +
                    ":\n\nJudul: ${d.optString("title")}\nURL: ${d.optString("url")}\n\n$body"
                startActivity(Intent(this, AiActivity::class.java).putExtra("text", prompt))
            } catch (e: Exception) { toast("Gagal mengambil isi halaman") }
        }
    }

    // ---------------------------------------------------------------- unggah file & layar penuh
    private var fileCallback: android.webkit.ValueCallback<Array<Uri>>? = null
    private val pickFiles = registerForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.GetMultipleContents()
    ) { uris -> fileCallback?.onReceiveValue(uris.toTypedArray()); fileCallback = null }

    private var fullView: View? = null
    private var fullCallback: WebChromeClient.CustomViewCallback? = null

    private fun enterFullscreen(v: View, cb: WebChromeClient.CustomViewCallback) {
        if (fullView != null) { cb.onCustomViewHidden(); return }
        fullView = v; fullCallback = cb
        (window.decorView as android.widget.FrameLayout).addView(v, android.widget.FrameLayout.LayoutParams(-1, -1))
        androidx.core.view.WindowCompat.getInsetsController(window, window.decorView).apply {
            hide(androidx.core.view.WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = androidx.core.view.WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
    }

    private fun exitFullscreen() {
        val v = fullView ?: return
        (window.decorView as android.widget.FrameLayout).removeView(v)
        androidx.core.view.WindowCompat.getInsetsController(window, window.decorView)
            .show(androidx.core.view.WindowInsetsCompat.Type.systemBars())
        fullView = null; fullCallback?.onCustomViewHidden(); fullCallback = null
    }

    private fun containerDialog() {
        if (!profilesSupported) { toast("Container butuh WebView versi baru (perbarui Android System WebView)"); return }
        val list = Prefs.containers
        AlertDialog.Builder(this).setTitle("Tab baru di container")
            .setItems((list.map { "🗂 $it" } + "➕ Tambah container" + "✕ Hapus container").toTypedArray()) { _, i ->
                when (i) {
                    in list.indices -> newTab(homeFor(false), false, list[i])
                    list.size -> {
                        val input = android.widget.EditText(this).apply { hint = "Nama container" }
                        AlertDialog.Builder(this).setTitle("Container baru").setView(input)
                            .setPositiveButton("Tambah") { _, _ ->
                                val n = input.text.toString().trim().take(30)
                                if (n.isNotEmpty() && n !in list) Prefs.containers = list + n
                            }.setNegativeButton("Batal", null).show()
                    }
                    else -> AlertDialog.Builder(this).setTitle("Hapus container")
                        .setItems(list.toTypedArray()) { _, j ->
                            val n = list[j]
                            if (tabs.any { it.container == n }) { toast("Tutup dulu tab di container $n"); return@setItems }
                            Prefs.containers = list - n
                            try { ProfileStore.getInstance().deleteProfile(containerProfile(n)) } catch (_: Exception) { }
                            toast("Container $n dan datanya dihapus")
                        }.setNegativeButton("Batal", null).show()
                }
            }.setNegativeButton("Tutup", null).show()
    }

    private fun viewSource(w: WebView) {
        w.evaluateJavascript("document.documentElement.outerHTML") { result ->
            try {
                val html = JSONTokener(result).nextValue() as String
                val f = java.io.File(cacheDir, "source.html").apply { writeText("<!DOCTYPE html>\n$html") }
                startActivity(Intent(this, SourceActivity::class.java).putExtra("path", f.absolutePath).putExtra("url", w.url))
            } catch (e: Exception) { toast("Gagal mengambil sumber halaman") }
        }
    }

    private fun speedDialog(w: WebView) {
        val rates = arrayOf(0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0)
        AlertDialog.Builder(this).setTitle("Kecepatan video")
            .setItems(rates.map { "${it}×" }.toTypedArray()) { _, i -> Addons.setSpeed(w, rates[i]) }
            .setNegativeButton("Tutup", null).show()
    }

    private fun readerMode(w: WebView) {
        val src = w.url ?: return
        w.evaluateJavascript(Addons.script("reader_extract")) { result ->
            try {
                val data = JSONObject(JSONTokener(result).nextValue() as String)
                if (data.optString("text").length < 200) { toast("Halaman ini tidak cocok untuk mode baca"); return@evaluateJavascript }
                w.loadDataWithBaseURL(src, Reader.html(data, isDark()), "text/html", "utf-8", src)
            } catch (e: Exception) { toast("Mode baca gagal") }
        }
    }

    // ---------------------------------------------------------------- password
    /** Hanya HTTPS (atau localhost) yang boleh menyimpan/mengisi password. */
    private fun secureOrigin(u: Uri) = u.scheme == "https" ||
        (u.scheme == "http" && (u.host == "localhost" || u.host == "127.0.0.1"))

    private fun onFormMessage(tab: Tab, data: String, origin: Uri) {
        if (!secureOrigin(origin)) return
        val host = origin.host ?: return
        val o = try { JSONObject(data) } catch (_: Exception) { return }
        when (o.optString("t")) {
            "submit" -> {
                val user = o.optString("u").take(256); val pass = o.optString("p")
                if (tab.incognito || pass.isEmpty() || pass.length > 1024) return
                val existing = Vault.find(host, user)
                if (existing?.password == pass) return
                AlertDialog.Builder(this)
                    .setTitle(if (existing != null) "Perbarui password?" else "Simpan password?")
                    .setMessage("${user.ifBlank { "(tanpa username)" }} di ${Vault.hostKey(host)}\n\nDisimpan terenkripsi di perangkat ini.")
                    .setPositiveButton(if (existing != null) "Perbarui" else "Simpan") { _, _ ->
                        try { Vault.put(host, user, pass); toast("🔑 Password disimpan") }
                        catch (e: Exception) { toast("Gagal menyimpan password") }
                    }
                    .setNegativeButton("Jangan", null).show()
            }
            "focus" -> {
                if (tab !== tabs.getOrNull(current)) return
                val url = tab.view.url ?: return
                if (tab.pwPromptedUrl == url) return          // sekali per halaman; selebihnya lewat menu
                tab.pwPromptedUrl = url
                offerAccounts(tab, host, o.optBoolean("isNew"))
            }
        }
    }

    private fun offerAccounts(tab: Tab, host: String, isNew: Boolean, manual: Boolean = false) {
        val accounts = Vault.forHost(host)
        if (accounts.isEmpty() && !isNew) { if (manual) toast("Tidak ada password untuk ${Vault.hostKey(host)}"); return }
        val labels = accounts.map { "👤 " + it.username.ifBlank { "(tanpa username)" } }.toMutableList()
        if (isNew) labels.add("🔑 Buat password kuat")
        AlertDialog.Builder(this).setTitle(Vault.hostKey(host))
            .setItems(labels.toTypedArray()) { _, i ->
                if (i < accounts.size) fill(tab, host, accounts[i].username, accounts[i].password)
                else suggestPassword(tab, host)
            }
            .setNegativeButton("Tutup", null).show()
    }

    private fun suggestPassword(tab: Tab, host: String) {
        val pw = Vault.generate()
        AlertDialog.Builder(this).setTitle("Password kuat")
            .setMessage("$pw\n\nAkan diisi ke kolom password. Raja Browser menawarkan menyimpannya setelah Anda mendaftar.")
            .setPositiveButton("Pakai") { _, _ -> fill(tab, host, null, pw) }
            .setNegativeButton("Batal", null).show()
    }

    /** Isi formulir — hanya bila halaman yang terbuka SEKARANG masih di host yang sama. */
    private fun fill(tab: Tab, host: String, user: String?, pass: String) {
        val now = tab.view.url?.let { Uri.parse(it) } ?: return
        if (!secureOrigin(now) || Vault.hostKey(now.host) != Vault.hostKey(host)) { toast("Halaman sudah berubah — batal mengisi"); return }
        val js = """(function(u,p,all){
  function vis(e){return !!(e.offsetWidth||e.offsetHeight||e.getClientRects().length)}
  function set(el,v){const s=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el),'value').set;s.call(el,v);
    el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))}
  const pws=[...document.querySelectorAll('input[type=password]')].filter(vis); if(!pws.length) return 0;
  if(all){pws.forEach(x=>set(x,p));return pws.length}
  const sc=pws[0].form||document;
  const ins=[...sc.querySelectorAll('input')].filter(i=>vis(i)&&/^(text|email|tel|)$/i.test(i.type));
  let b=null; for(const i of ins){ if(i.compareDocumentPosition(pws[0])&Node.DOCUMENT_POSITION_FOLLOWING) b=i }
  b=b||ins[0]; if(b&&u) set(b,u); set(pws[0],p); return 1;
})(${JSONObject.quote(user ?: "")}, ${JSONObject.quote(pass)}, ${user == null});"""
        tab.view.evaluateJavascript(js, null)
    }

    private fun isDark() = (resources.configuration.uiMode and
        android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES

    private fun openLibrary() {
        libraryLauncher.launch(Intent(this, LibraryActivity::class.java)
            .putExtra("private", tabs.getOrNull(current)?.incognito == true))
    }

    /** Isi beranda: mesin pencari, mode privat, dan pintasan situs yang sering dibuka. */
    private fun fillHome(tab: Tab) {
        val score = LinkedHashMap<String, Int>()
        fun host(u: String) = try { Uri.parse(u).host?.removePrefix("www.") } catch (_: Exception) { null }
        Store.bookmarks.forEach { b -> host(b.url)?.let { score[it] = (score[it] ?: 0) + 3 } }
        Store.history.take(800).forEach { e -> host(e.url)?.let { score[it] = (score[it] ?: 0) + 1 } }
        val tiles = org.json.JSONArray()
        val top = score.entries.filter { it.key.isNotBlank() && !it.key.startsWith("appassets.") }
            .sortedByDescending { it.value }.map { it.key }.ifEmpty { listOf("google.com", "youtube.com", "id.wikipedia.org", "github.com") }
        top.take(8).forEach { h -> tiles.put(JSONObject().put("url", "https://$h/").put("title", h.substringBeforeLast('.').substringAfterLast('.').replaceFirstChar { it.uppercase() })) }
        val data = JSONObject().put("private", tab.incognito).put("engine", searchTpl.substringBefore("%s"))
            .put("placeholder", "Cari di ${Prefs.searchEngine} atau ketik alamat").put("tiles", if (tab.incognito) org.json.JSONArray() else tiles)
        tab.view.evaluateJavascript("window.rajaHome && window.rajaHome($data)", null)
    }

    private fun updateBookmarkIcon(url: String?) {
        // ikon gembok tetap; status bookmark ditampilkan di menu (hemat ruang toolbar)
    }

    // ---------------------------------------------------------------- pemblokir popup
    private fun blankResponse() = WebResourceResponse("text/plain", "utf-8", java.io.ByteArrayInputStream(ByteArray(0)))

    private fun popupAllowed(t: Tab, host: String) =
        Popups.allow(t.popupOpenerHost, host, t.popupTappedLink, AdBlocker.isBlocked(host))

    private fun approvePopup(t: Tab) {
        if (!t.popupPending) return
        t.popupPending = false
        val i = tabs.indexOf(t); if (i >= 0) switchTo(i)
    }

    private fun rejectPopup(t: Tab, url: String?) {
        if (!t.popupPending) return
        t.popupPending = false
        val i = tabs.indexOf(t)
        if (i >= 0) { closeTabQuiet(i); afterClose() }
        popupBlocked(t.popupOpener ?: t, url)
    }

    private fun popupBlocked(opener: Tab, url: String?) {
        if (opener !== tabs.getOrNull(current)) return
        val host = url?.let { Uri.parse(it).host?.removePrefix("www.") }
        val sb = com.google.android.material.snackbar.Snackbar.make(ui.webContainer,
            if (host != null) "Popup diblokir · $host" else "Popup diblokir", com.google.android.material.snackbar.Snackbar.LENGTH_LONG)
        if (url != null && !AdBlocker.isBlocked(Uri.parse(url).host))
            sb.setAction("Buka") { newTab(url, opener.incognito, opener.container) }
        sb.show()
    }

    // ---------------------------------------------------------------- client
    inner class RajaWebClient(val tab: Tab) : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? {
            val reqHost = req.url.host
            if (reqHost == "appassets.androidplatform.net") return assetLoader.shouldInterceptRequest(req.url)
            if (tab.popupPending && req.isForMainFrame && reqHost != null) {
                val u = req.url.toString()
                if (!popupAllowed(tab, reqHost)) { view.post { rejectPopup(tab, u) }; return blankResponse() }
                view.post { approvePopup(tab) }
            }
            return AdBlocker.intercept(tab.pageHost, reqHost)
        }

        override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
            val url = req.url.toString()
            if (url.startsWith("http://") || url.startsWith("https://")) {
                val host = req.url.host
                if (tab.popupPending && req.isForMainFrame && host != null) {
                    if (!popupAllowed(tab, host)) { rejectPopup(tab, url); return true }
                    approvePopup(tab); return false
                }
                // halaman diam-diam dialihkan ke domain iklan (redirect iklan) → batalkan
                if (req.isForMainFrame && AdBlocker.isBlocked(host) && !Popups.sameSite(tab.pageHost, host)) {
                    toast("Iklan diblokir: $host"); return true
                }
                return false
            }
            if (tab.popupPending) { rejectPopup(tab, null); return true }
            // skema non-web (intent:, tel:, mailto:, dsb.) → serahkan ke aplikasi lain
            return try {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))); true
            } catch (e: Exception) { true }
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            if (tab.popupPending && url != null && url != "about:blank") {
                val host = Uri.parse(url).host
                if (host == null || !popupAllowed(tab, host)) { view.stopLoading(); rejectPopup(tab, url); return }
                approvePopup(tab)
            }
            tab.pageHost = url?.takeIf { !isHome(it) }?.let { Uri.parse(it).host }
            tab.ptrAtTop = true
            if (!isHome(url)) Addons.injectOnLoad(view, true)
            if (tab === tabs.getOrNull(current)) refreshUrlBar()
        }

        override fun onPageFinished(view: WebView, url: String?) {
            if (isHome(url)) fillHome(tab)
            else {
                if (!tab.incognito && url != null) Store.addHistory(url, view.title ?: "")
                Addons.injectOnLoad(view, false)
                view.evaluateJavascript(Addons.script("passwords"), null)
            }
            view.evaluateJavascript(Addons.script("pull_refresh"), null)   // cadangan bila document-start tidak didukung
            if (tab === tabs.getOrNull(current)) {
                ui.swipe.isRefreshing = false; ui.progress.visibility = View.GONE
                refreshUrlBar()
            }
        }
    }

    inner class RajaChromeClient(val tab: Tab) : WebChromeClient() {
        override fun onProgressChanged(view: WebView, p: Int) {
            if (tab === tabs.getOrNull(current)) {
                ui.progress.progress = p
                ui.progress.visibility = if (p in 1..99) View.VISIBLE else View.GONE
            }
        }
        override fun onReceivedTitle(view: WebView, title: String?) { tab.title = title ?: tab.title }
        override fun onShowFileChooser(v: WebView, cb: android.webkit.ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
            fileCallback?.onReceiveValue(null); fileCallback = cb
            return try { pickFiles.launch(p.acceptTypes.firstOrNull { it.isNotBlank() } ?: "*/*"); true }
            catch (_: Exception) { fileCallback = null; false }
        }
        override fun onShowCustomView(v: View, cb: CustomViewCallback) = enterFullscreen(v, cb)
        override fun onHideCustomView() = exitFullscreen()
        override fun onCreateWindow(view: WebView, dialog: Boolean, gesture: Boolean, msg: android.os.Message): Boolean {
            val transport = msg.obj as WebView.WebViewTransport
            if (!Prefs.popupBlock) {
                newTab(null, tab.incognito, tab.container)
                transport.webView = web(); msg.sendToTarget(); return true
            }
            if (!gesture) { popupBlocked(tab, null); return false }
            // tab baru dibuat di latar dan baru ditampilkan setelah tujuannya diketahui & lolos aturan
            val hit = view.hitTestResult.type
            val p = newTab(null, tab.incognito, tab.container, background = true)
            p.popupPending = true; p.popupOpener = tab; p.popupOpenerHost = tab.pageHost
            p.popupTappedLink = hit == WebView.HitTestResult.SRC_ANCHOR_TYPE || hit == WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE
            transport.webView = p.view; msg.sendToTarget()
            // popup yang tidak pernah membuka alamat (ditulis skrip): putuskan setelah 2,5 detik
            ui.root.postDelayed({ if (p.popupPending && p in tabs) { if (p.popupTappedLink) approvePopup(p) else rejectPopup(p, null) } }, 2500)
            return true
        }
    }
}
