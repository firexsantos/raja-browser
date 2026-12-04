package com.rajabrowser.app

import android.content.ContentValues
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import com.google.android.material.appbar.MaterialToolbar
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Editor screenshot: coret, stabilo, panah, kotak, teks, lalu simpan atau bagikan. */
class AnnotateActivity : AppCompatActivity() {

    private lateinit var canvas: AnnotateView
    private val toolViews = HashMap<AnnotateView.Tool, TextView>()
    private val colorViews = ArrayList<Pair<Int, TextView>>()
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val path = intent.getStringExtra("path")
        val bmp = path?.let { BitmapFactory.decodeFile(it) }
        if (bmp == null) { finish(); return }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; fitsSystemWindows = true
            setBackgroundColor(Color.parseColor("#111216"))
        }
        val bar = MaterialToolbar(this).apply {
            title = "Screenshot"
            setNavigationIcon(R.drawable.ic_back); setNavigationOnClickListener { finish() }
            setBackgroundColor(ContextCompat.getColor(context, R.color.toolbar))
            setTitleTextColor(ContextCompat.getColor(context, R.color.text))
            menu.add(0, 1, 0, "Urungkan").setShowAsAction(1)
            menu.add(0, 2, 0, "Bagikan").setShowAsAction(1)
            menu.add(0, 3, 0, "Simpan").setShowAsAction(1)
            setOnMenuItemClickListener {
                when (it.itemId) { 1 -> canvas.undo(); 2 -> share(); 3 -> save() }; true
            }
        }
        root.addView(bar, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        canvas = AnnotateView(this, bmp)
        canvas.onTextRequest = { x, y -> askText(x, y) }
        root.addView(canvas, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))

        val tools = row()
        listOf(AnnotateView.Tool.PEN to "✏ Pena", AnnotateView.Tool.MARKER to "🖍 Stabilo",
               AnnotateView.Tool.ARROW to "➜ Panah", AnnotateView.Tool.RECT to "▭ Kotak",
               AnnotateView.Tool.TEXT to "T Teks").forEach { (t, label) ->
            val v = chip(label) { canvas.tool = t; refresh() }
            toolViews[t] = v; tools.first.addView(v)
        }
        root.addView(tools.second)

        val colors = row()
        listOf("#FF3B30", "#FF9500", "#FFCC00", "#34C759", "#0A84FF", "#AF52DE", "#FFFFFF", "#000000").forEach { hex ->
            val c = Color.parseColor(hex)
            val v = TextView(this).apply {
                background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(c); setStroke(dp(2), Color.GRAY) }
                setOnClickListener { canvas.color = c; refresh() }
            }
            colorViews.add(c to v)
            colors.first.addView(v, LinearLayout.LayoutParams(dp(34), dp(34)).apply { setMargins(dp(6), dp(6), dp(6), dp(10)) })
        }
        root.addView(colors.second)
        setContentView(root)
        refresh()
    }

    private fun row(): Pair<LinearLayout, HorizontalScrollView> {
        val l = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(6), dp(4), dp(6), 0) }
        return l to HorizontalScrollView(this).apply { addView(l); isHorizontalScrollBarEnabled = false }
    }

    private fun chip(text: String, onClick: () -> Unit) = TextView(this).apply {
        this.text = text; textSize = 14f; setTextColor(Color.WHITE)
        setPadding(dp(14), dp(8), dp(14), dp(8))
        setOnClickListener { onClick() }
        layoutParams = LinearLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT).apply { setMargins(dp(4), dp(4), dp(4), dp(4)) }
    }

    private fun refresh() {
        toolViews.forEach { (t, v) ->
            v.background = GradientDrawable().apply {
                cornerRadius = dp(18).toFloat()
                setColor(if (t == canvas.tool) Color.parseColor("#8B6CFF") else Color.parseColor("#2A2B33"))
            }
        }
        colorViews.forEach { (c, v) ->
            (v.background as GradientDrawable).setStroke(dp(if (c == canvas.color) 4 else 2), if (c == canvas.color) Color.parseColor("#8B6CFF") else Color.GRAY)
        }
    }

    private fun askText(x: Float, y: Float) {
        val input = EditText(this).apply { hint = "Tulis teks" }
        AlertDialog.Builder(this).setTitle("Tambah teks").setView(input)
            .setPositiveButton("Tambah") { _, _ -> input.text.toString().trim().takeIf { it.isNotEmpty() }?.let { canvas.addText(x, y, it) } }
            .setNegativeButton("Batal", null).show()
    }

    private fun fileName() = "Raja-" + SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date()) + ".png"

    private fun save() {
        val bmp = canvas.export(); val name = fileName()
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                val values = ContentValues().apply {
                    put(MediaStore.Images.Media.DISPLAY_NAME, name)
                    put(MediaStore.Images.Media.MIME_TYPE, "image/png")
                    put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/Raja Browser")
                }
                val uri = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values) ?: throw Exception("MediaStore")
                contentResolver.openOutputStream(uri)!!.use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                toast("Tersimpan di Galeri › Pictures/Raja Browser")
            } else {
                val dir = getExternalFilesDir(Environment.DIRECTORY_PICTURES)!!.apply { mkdirs() }
                File(dir, name).outputStream().use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                toast("Tersimpan: ${dir.absolutePath}/$name")
            }
        } catch (e: Exception) { toast("Gagal menyimpan: ${e.message}") }
    }

    private fun share() {
        try {
            val dir = File(cacheDir, "shared").apply { mkdirs() }
            dir.listFiles()?.forEach { it.delete() }
            val f = File(dir, fileName())
            f.outputStream().use { canvas.export().compress(Bitmap.CompressFormat.PNG, 100, it) }
            val uri = FileProvider.getUriForFile(this, "$packageName.files", f)
            startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply {
                type = "image/png"; putExtra(Intent.EXTRA_STREAM, uri)
                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            }, "Bagikan screenshot"))
        } catch (e: Exception) { toast("Gagal membagikan: ${e.message}") }
    }

    private fun toast(m: String) = Toast.makeText(this, m, Toast.LENGTH_LONG).show()
}
