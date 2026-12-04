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
import android.widget.PopupMenu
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

class MainActivity : AppCompatActivity() {

    private lateinit var ui: ActivityMainBinding
    private val tabs = ArrayList<Tab>()
    private var current = -1

    private val searchTpl = "https://duckduckgo.com/?q=%s"
    private val home = "https://duckduckgo.com"

    class Tab(val view: WebView, var incognito: Boolean) {
        var title: String = "Tab Baru"
        var pageHost: String? = null
        var ytHandler: ScriptHandler? = null
    }

    private val privateProfile = "Privat"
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

        ui.btnBack.setOnClickListener { val w = web(); if (w != null && w.canGoBack()) w.goBack() }
        ui.btnReload.setOnClickListener { web()?.let { if (it.progress < 100) it.stopLoading() else it.reload() } }
        ui.btnTabs.setOnClickListener { showTabs() }
        ui.btnMenu.setOnClickListener { showMenu() }
        ui.swipe.setOnRefreshListener { web()?.reload() }
        ui.urlBar.setOnEditorActionListener { _, _, _ -> go(ui.urlBar.text.toString()); true }
        ui.urlBar.setOnFocusChangeListener { _, has ->
            if (!has) web()?.url?.let { ui.urlBar.setText(it) }
        }

        // sisa tab privat dari sesi sebelumnya (mis. aplikasi dimatikan paksa) dibuang
        if (profilesSupported) try { ProfileStore.getInstance().deleteProfile(privateProfile) } catch (_: Exception) { }

        val startUrl = intent?.dataString ?: home
        newTab(startUrl, false)
    }

    private fun web(): WebView? = if (current in tabs.indices) tabs[current].view else null

    // ---------------------------------------------------------------- tab
    @SuppressLint("SetJavaScriptEnabled")
    private fun newTab(url: String?, incognito: Boolean) {
        val wv = WebView(this)
        // tab privat: profil terpisah (cookie, storage, cache sendiri) bila WebView mendukung
        if (incognito && profilesSupported) {
            try { WebViewCompat.setProfile(wv, privateProfile) } catch (_: Exception) { }
        }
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
        s.javaScriptCanOpenWindowsAutomatically = true
        s.mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        s.cacheMode = WebSettings.LOAD_DEFAULT

        val cm = CookieManager.getInstance()
        cm.setAcceptThirdPartyCookies(wv, !incognito)
        if (incognito) cm.setAcceptCookie(true)

        if (incognito && !profilesSupported) s.cacheMode = WebSettings.LOAD_NO_CACHE

        val tab = Tab(wv, incognito)
        wv.addJavascriptInterface(Addons.Bridge(wv), "__rajaBridge")
        tab.ytHandler = Addons.installDocumentStart(wv)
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
        switchTo(tabs.size - 1)
        if (!url.isNullOrEmpty()) go(url) else { ui.urlBar.setText(""); ui.urlBar.requestFocus() }
    }

    private fun switchTo(i: Int) {
        if (i !in tabs.indices) return
        ui.webContainer.removeAllViews()
        current = i
        ui.webContainer.addView(tabs[i].view)
        updateTabCount()
        val w = tabs[i].view
        ui.urlBar.setText(w.url ?: "")
        ui.progress.visibility = if (w.progress in 1..99) View.VISIBLE else View.GONE
    }

    private fun closeTab(i: Int) {
        if (i !in tabs.indices) return
        val t = tabs.removeAt(i)
        t.view.loadUrl("about:blank"); t.view.removeAllViews(); t.view.destroy()
        if (t.incognito && tabs.none { it.incognito }) wipePrivate()
        if (tabs.isEmpty()) { newTab(home, false); return }
        switchTo(if (current >= tabs.size) tabs.size - 1 else current.coerceAtMost(tabs.size - 1))
    }

    /** Hapus seluruh jejak tab privat setelah tab privat terakhir ditutup. */
    private fun wipePrivate() {
        if (!profilesSupported) return
        ui.webContainer.post {
            try { ProfileStore.getInstance().deleteProfile(privateProfile) } catch (_: Exception) { }
        }
    }

    private fun updateTabCount() { ui.tabCount.text = tabs.size.toString() }

    private fun showTabs() {
        val names = tabs.mapIndexed { i, t -> (if (t.incognito) "🕶 " else "") + (t.title.ifBlank { "Tab" }) }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle("Tab (${tabs.size})")
            .setItems(names) { _, i -> switchTo(i) }
            .setPositiveButton("Tab baru") { _, _ -> newTab(home, false) }
            .setNeutralButton("Tutup tab ini") { _, _ -> closeTab(current) }
            .show()
    }

    // ---------------------------------------------------------------- navigasi
    private fun go(input: String) {
        val q = input.trim()
        if (q.isEmpty()) return
        val url = when {
            q.startsWith("http://") || q.startsWith("https://") || q.startsWith("about:") -> q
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

    override fun onBackPressed() {
        val w = web()
        if (w != null && w.canGoBack()) w.goBack()
        else if (tabs.size > 1) closeTab(current)
        else super.onBackPressed()
    }

    // ---------------------------------------------------------------- menu
    private fun showMenu() {
        val pm = PopupMenu(this, ui.btnMenu)
        val m = pm.menu
        val cur = web()?.url
        val marked = cur != null && Store.isBookmarked(cur)
        m.add(0, 10, 0, if (marked) "★ Hapus bookmark" else "☆ Bookmark halaman ini")
        m.add(0, 11, 0, "Bookmark & Riwayat")
        m.add(0, 12, 0, "📖 Mode baca")
        m.add(0, 13, 0, "⏩ Kecepatan video")
        m.add(0, 1, 0, "Tab baru")
        m.add(0, 2, 0, "Tab privat")
        m.add(0, 3, 0, "Bagikan")
        m.add(0, 4, 0, "Cari di halaman")
        val desktop = m.add(0, 5, 0, "Situs versi desktop"); desktop.isCheckable = true
        desktop.isChecked = web()?.settings?.userAgentString?.contains("Mobile") == false
        val ad = m.add(0, 6, 0, "Pemblokir iklan (${AdBlocker.count()} domain)"); ad.isCheckable = true
        ad.isChecked = AdBlocker.enabled
        m.add(0, 7, 0, "Buka di Chrome")
        m.add(0, 14, 0, "⚙ Pengaturan")
        pm.setOnMenuItemClickListener { item ->
            when (item.itemId) {
                10 -> web()?.url?.let { u ->
                    val added = Store.toggleBookmark(u, web()?.title ?: "")
                    toast(if (added) "★ Ditambahkan ke bookmark" else "Bookmark dihapus")
                    updateBookmarkIcon(u)
                }
                11 -> openLibrary()
                12 -> web()?.let { readerMode(it) }
                13 -> web()?.let { speedDialog(it) }
                14 -> settingsLauncher.launch(Intent(this, SettingsActivity::class.java))
                1 -> newTab(home, false)
                2 -> newTab(home, true)
                3 -> web()?.url?.let {
                    startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"; putExtra(Intent.EXTRA_TEXT, it)
                    }, "Bagikan"))
                }
                4 -> web()?.let { showFind(it) }
                5 -> toggleDesktop()
                6 -> { AdBlocker.enabled = !AdBlocker.enabled; Prefs.adblock = AdBlocker.enabled; web()?.reload()
                       toast(if (AdBlocker.enabled) "Pemblokir aktif" else "Pemblokir mati") }
                7 -> web()?.url?.let {
                    try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(it)).setPackage("com.android.chrome")) }
                    catch (e: Exception) { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(it))) }
                }
            }
            true
        }
        pm.show()
    }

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
        for (t in tabs) {
            t.ytHandler?.remove()
            t.ytHandler = Addons.installDocumentStart(t.view)
        }
        web()?.reload()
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

    private fun isDark() = (resources.configuration.uiMode and
        android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES

    private fun openLibrary() {
        libraryLauncher.launch(Intent(this, LibraryActivity::class.java))
    }

    private fun updateBookmarkIcon(url: String?) {
        // ikon gembok tetap; status bookmark ditampilkan di menu (hemat ruang toolbar)
    }

    // ---------------------------------------------------------------- client
    inner class RajaWebClient(val tab: Tab) : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, req: WebResourceRequest): WebResourceResponse? {
            val reqHost = req.url.host
            return AdBlocker.intercept(tab.pageHost, reqHost)
        }

        override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
            val url = req.url.toString()
            if (url.startsWith("http://") || url.startsWith("https://")) return false
            // skema non-web (intent:, tel:, mailto:, dsb.) → serahkan ke aplikasi lain
            return try {
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))); true
            } catch (e: Exception) { true }
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            tab.pageHost = url?.let { Uri.parse(it).host }
            Addons.injectOnLoad(view, true)
            if (tab === tabs.getOrNull(current)) {
                if (ui.urlBar.hasFocus().not()) ui.urlBar.setText(url ?: "")
                ui.lockIcon.setImageResource(
                    if (url?.startsWith("https://") == true) R.drawable.ic_lock else R.drawable.ic_lock_open)
            }
        }

        override fun onPageFinished(view: WebView, url: String?) {
            if (!tab.incognito && url != null) Store.addHistory(url, view.title ?: "")
            Addons.injectOnLoad(view, false)
            if (tab === tabs.getOrNull(current)) {
                ui.swipe.isRefreshing = false; ui.progress.visibility = View.GONE
                updateBookmarkIcon(url)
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
        override fun onCreateWindow(view: WebView, dialog: Boolean, gesture: Boolean, msg: android.os.Message): Boolean {
            // tautan "buka di tab baru"
            newTab(null, tab.incognito)
            val transport = msg.obj as WebView.WebViewTransport
            transport.webView = web()
            msg.sendToTarget()
            return true
        }
    }
}
