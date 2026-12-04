package com.rajabrowser.app

import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.google.android.material.appbar.MaterialToolbar
import org.json.JSONObject

/** Panel AI: Claude / ChatGPT / Gemini dalam profil terpisah, bisa menerima isi halaman. */
class AiActivity : AppCompatActivity() {

    private val providers = linkedMapOf(
        "Claude" to "https://claude.ai/new",
        "ChatGPT" to "https://chatgpt.com/",
        "Gemini" to "https://gemini.google.com/app")
    private lateinit var web: WebView
    private lateinit var bar: MaterialToolbar
    private var pending: String? = null
    private var tries = 0
    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private val pickFiles = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
        fileCallback?.onReceiveValue(uris.toTypedArray()); fileCallback = null
    }

    private val prefs get() = getSharedPreferences("raja", Context.MODE_PRIVATE)
    private var provider: String
        get() = prefs.getString("ai_provider", "Claude")!!.takeIf { it in providers } ?: "Claude"
        set(v) = prefs.edit().putString("ai_provider", v).apply()

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; fitsSystemWindows = true }
        bar = MaterialToolbar(this).apply {
            setNavigationIcon(R.drawable.ic_back); setNavigationOnClickListener { finish() }
            setBackgroundColor(ContextCompat.getColor(context, R.color.toolbar))
            setTitleTextColor(ContextCompat.getColor(context, R.color.text))
            providers.keys.forEachIndexed { i, name -> menu.add(0, 100 + i, i, name) }
            menu.add(0, 1, 50, "Muat ulang")
            setOnMenuItemClickListener { item ->
                if (item.itemId == 1) web.reload()
                else { provider = providers.keys.elementAt(item.itemId - 100); open() }
                true
            }
        }
        root.addView(bar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        web = WebView(this)
        // profil sendiri: login AI terpisah dari penjelajahan biasa
        if (WebViewFeature.isFeatureSupported(WebViewFeature.MULTI_PROFILE)) {
            try { WebViewCompat.setProfile(web, "AI") } catch (_: Exception) { }
        }
        web.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; mediaPlaybackRequiresUserGesture = true }
        web.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, url: String?) { tries = 0; tryInject() }
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url
                if (u.scheme == "http" || u.scheme == "https") return false
                return try { startActivity(Intent(Intent.ACTION_VIEW, u)); true } catch (_: Exception) { true }
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(v: WebView, cb: ValueCallback<Array<Uri>>, p: FileChooserParams): Boolean {
                fileCallback?.onReceiveValue(null); fileCallback = cb
                return try { pickFiles.launch(p.acceptTypes.firstOrNull { it.isNotBlank() } ?: "*/*"); true }
                catch (_: Exception) { fileCallback = null; false }
            }
        }
        root.addView(web, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        setContentView(root)
        pending = intent.getStringExtra("text")
        open()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra("text")?.let { pending = it; tries = 0; tryInject() }
    }

    private fun open() {
        bar.title = "Panel AI · $provider"
        web.loadUrl(providers[provider]!!)
    }

    /** Kotak chat dimuat belakangan oleh aplikasi web AI, jadi coba berulang sebentar. */
    private fun tryInject() {
        val text = pending ?: return
        val js = Addons.script("ai_inject").replace("\"__RAJA_TEXT__\"", JSONObject.quote(text))
        web.evaluateJavascript(js) { ok ->
            if (ok == "true") { pending = null; Toast.makeText(this, "Isi halaman dimasukkan — tinggal kirim", Toast.LENGTH_SHORT).show() }
            else if (++tries < 15) web.postDelayed({ tryInject() }, 1000)
            else { pending = null; Toast.makeText(this, "Kotak chat tidak ditemukan (sudah login?)", Toast.LENGTH_LONG).show() }
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() { if (web.canGoBack()) web.goBack() else super.onBackPressed() }

    override fun onDestroy() { web.destroy(); super.onDestroy() }
}
