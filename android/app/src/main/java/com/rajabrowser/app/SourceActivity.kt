package com.rajabrowser.app

import android.content.ClipData
import android.content.ClipboardManager
import android.graphics.Typeface
import android.os.Bundle
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.google.android.material.appbar.MaterialToolbar
import java.io.File

/** Tampilkan sumber HTML halaman (DOM saat ini). */
class SourceActivity : AppCompatActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val src = intent.getStringExtra("path")?.let { File(it).takeIf { f -> f.exists() }?.readText() } ?: ""
        val shown = if (src.length > 400_000) src.take(400_000) + "\n\n… (dipotong, ${src.length} karakter)" else src
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; fitsSystemWindows = true
            setBackgroundColor(ContextCompat.getColor(context, R.color.surface)) }
        root.addView(MaterialToolbar(this).apply {
            title = "Sumber halaman"; subtitle = intent.getStringExtra("url")
            setNavigationIcon(R.drawable.ic_back); setNavigationOnClickListener { finish() }
            setBackgroundColor(ContextCompat.getColor(context, R.color.toolbar))
            setTitleTextColor(ContextCompat.getColor(context, R.color.text))
            setSubtitleTextColor(ContextCompat.getColor(context, R.color.muted))
            menu.add(0, 1, 0, "Salin").setShowAsAction(1)
            setOnMenuItemClickListener {
                (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("html", src))
                Toast.makeText(this@SourceActivity, "Sumber disalin", Toast.LENGTH_SHORT).show(); true
            }
        }, LinearLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        val tv = TextView(this).apply {
            text = shown; typeface = Typeface.MONOSPACE; textSize = 11f; setTextIsSelectable(true)
            setTextColor(ContextCompat.getColor(context, R.color.text)); setPadding(24, 16, 24, 48)
        }
        root.addView(ScrollView(this).apply { addView(HorizontalScrollView(context).apply { addView(tv) }) },
            LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
        setContentView(root)
    }
}
