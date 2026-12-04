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

    private val searchTpl = "https://www.google.com/search?q=%s"
    private val home = "https://www.google.com"

    class Tab(val view: WebView, var incognito: Boolean, val container: String? = null) {
        var title: String = "Tab Baru"
        var pageHost: String? = null
        var ytHandler: ScriptHandler? = null
        var pwPromptedUrl: String? = null
        @Volatile var ptrAtTop = true          // dilaporkan pull_refresh.js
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
        Vault.init(applicationContext)
        SyncManager.init(applicationContext)
        WebView.setWebContentsDebuggingEnabled(Prefs.remoteDebug)

        ui.btnBack.setOnClickListener { val w = web(); if (w != null && w.canGoBack()) w.goBack() }
        ui.btnReload.setOnClickListener { web()?.let { if (it.progress < 100) it.stopLoading() else it.reload() } }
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
            if (!has) web()?.url?.let { ui.urlBar.setText(it) }
        }

        // sisa tab privat dari sesi sebelumnya (mis. aplikasi dimatikan paksa) dibuang
        if (profilesSupported) try { ProfileStore.getInstance().deleteProfile(privateProfile) } catch (_: Exception) { }

        if (Prefs.autoUpdate) ui.root.postDelayed({ if (!isFinishing) Updater.check(this, manual = false) }, 4000)

        val startUrl = intent?.dataString ?: home
        newTab(startUrl, false)
    }

    private fun web(): WebView? = if (current in tabs.indices) tabs[current].view else null

    // ---------------------------------------------------------------- tab
    @SuppressLint("SetJavaScriptEnabled")
    private fun containerProfile(name: String) = "Container-$name"

    private fun newTab(url: String?, incognito: Boolean, container: String? = null) {
        val wv = WebView(this)
        // container: profil terpisah (cookie & penyimpanan sendiri), seperti container di desktop
        var cont = container
        if (cont != null && !incognito) {
            if (profilesSupported) { try { WebViewCompat.setProfile(wv, containerProfile(cont)) } catch (_: Exception) { cont = null } }
            else { toast("Container butuh WebView versi baru (perbarui Android System WebView)"); cont = null }
        }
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
        switchTo(tabs.size - 1)
        if (!url.isNullOrEmpty()) go(url) else { ui.urlBar.setText(""); ui.urlBar.requestFocus() }
    }

    private fun switchTo(i: Int) {
        if (i !in tabs.indices) return
        ui.webContainer.removeAllViews()
        current = i
        ui.webContainer.addView(tabs[i].view)
        updateTabCount()
        applyTabStyle(tabs[i])
        ui.swipe.isEnabled = Prefs.pullToRefresh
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
        ui.urlBar.setHint(if (p) R.string.url_hint_private else R.string.url_hint)
        ui.privateIcon.visibility = if (p) View.VISIBLE else View.GONE
        val tint = android.content.res.ColorStateList.valueOf(text)
        ui.btnBack.imageTintList = tint; ui.btnMenu.imageTintList = tint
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

    private fun showTabs() {
        val names = tabs.mapIndexed { _, t ->
            (if (t.incognito) "🕶 " else "") + (t.container?.let { "[$it] " } ?: "") + t.title.ifBlank { "Tab" } }.toTypedArray()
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
        m.add(0, 17, 0, "📸 Screenshot")
        m.add(0, 18, 0, "✨ Panel AI")
        m.add(0, 19, 0, "✨ Kirim halaman ke AI")
        m.add(0, 1, 0, "Tab baru")
        m.add(0, 2, 0, "Tab privat")
        m.add(0, 21, 0, "🗂 Tab baru di container…")
        m.add(0, 3, 0, "Bagikan")
        m.add(0, 4, 0, "Cari di halaman")
        m.add(0, 22, 0, "</> Sumber halaman")
        val desktop = m.add(0, 5, 0, "Situs versi desktop"); desktop.isCheckable = true
        desktop.isChecked = web()?.settings?.userAgentString?.contains("Mobile") == false
        val ad = m.add(0, 6, 0, "Pemblokir iklan (${AdBlocker.count()} domain)"); ad.isCheckable = true
        ad.isChecked = AdBlocker.enabled
        m.add(0, 7, 0, "Buka di Chrome")
        m.add(0, 20, 0, "☁ Sinkronisasi")
        m.add(0, 15, 0, "🔑 Password tersimpan")
        if (Vault.forHost(web()?.url?.let { Uri.parse(it).host }).isNotEmpty()) m.add(0, 16, 0, "🔑 Isi password di halaman ini")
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
                17 -> web()?.let { screenshot(it) }
                18 -> startActivity(Intent(this, AiActivity::class.java))
                19 -> web()?.let { sendToAi(it) }
                15 -> startActivity(Intent(this, PasswordsActivity::class.java))
                20 -> startActivity(Intent(this, SyncActivity::class.java))
                16 -> tabs.getOrNull(current)?.let { t ->
                    val h = t.view.url?.let { Uri.parse(it) }
                    if (h != null) offerAccounts(t, h.host ?: "", false, manual = true)
                }
                14 -> settingsLauncher.launch(Intent(this, SettingsActivity::class.java))
                1 -> newTab(home, false)
                2 -> newTab(home, true)
                21 -> containerDialog()
                22 -> web()?.let { viewSource(it) }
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
        ui.swipe.isEnabled = Prefs.pullToRefresh
        for (t in tabs) {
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
                    in list.indices -> newTab(home, false, list[i])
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
            tab.ptrAtTop = true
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
            view.evaluateJavascript(Addons.script("passwords"), null)
            view.evaluateJavascript(Addons.script("pull_refresh"), null)   // cadangan bila document-start tidak didukung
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
        override fun onShowFileChooser(v: WebView, cb: android.webkit.ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
            fileCallback?.onReceiveValue(null); fileCallback = cb
            return try { pickFiles.launch(p.acceptTypes.firstOrNull { it.isNotBlank() } ?: "*/*"); true }
            catch (_: Exception) { fileCallback = null; false }
        }
        override fun onShowCustomView(v: View, cb: CustomViewCallback) = enterFullscreen(v, cb)
        override fun onHideCustomView() = exitFullscreen()
        override fun onCreateWindow(view: WebView, dialog: Boolean, gesture: Boolean, msg: android.os.Message): Boolean {
            // tautan "buka di tab baru"
            newTab(null, tab.incognito, tab.container)
            val transport = msg.obj as WebView.WebViewTransport
            transport.webView = web()
            msg.sendToTarget()
            return true
        }
    }
}
