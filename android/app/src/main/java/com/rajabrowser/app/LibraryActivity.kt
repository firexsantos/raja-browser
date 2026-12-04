package com.rajabrowser.app

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.ImageButton
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.tabs.TabLayout
import com.google.android.material.appbar.MaterialToolbar

/** Layar Bookmark & Riwayat. Mengembalikan URL terpilih lewat setResult. */
class LibraryActivity : AppCompatActivity() {

    private var showingBookmarks = true
    private lateinit var adapter: EntryAdapter
    private lateinit var search: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_library)
        Store.init(applicationContext)

        findViewById<MaterialToolbar>(R.id.toolbar).setNavigationOnClickListener { finish() }
        search = findViewById(R.id.search)
        val list = findViewById<RecyclerView>(R.id.list)
        list.layoutManager = LinearLayoutManager(this)
        adapter = EntryAdapter(
            onClick = { e -> setResult(Activity.RESULT_OK, Intent().putExtra("url", e.url)); finish() },
            onDelete = { e ->
                if (showingBookmarks) Store.removeBookmark(e.url) else Store.removeHistory(e.url)
                refresh()
            })
        list.adapter = adapter

        val tabs = findViewById<TabLayout>(R.id.tabs)
        // dibuka dari tab privat: riwayat (dari tab biasa) tidak ditampilkan
        if (intent.getBooleanExtra("private", false)) {
            tabs.visibility = android.view.View.GONE
            findViewById<MaterialToolbar>(R.id.toolbar).title = "Bookmark"
        }
        tabs.addOnTabSelectedListener(object : TabLayout.OnTabSelectedListener {
            override fun onTabSelected(tab: TabLayout.Tab) { showingBookmarks = tab.position == 0; refresh() }
            override fun onTabUnselected(tab: TabLayout.Tab) {}
            override fun onTabReselected(tab: TabLayout.Tab) {}
        })
        search.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) = refresh()
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        refresh()
    }

    private fun refresh() {
        val base = if (showingBookmarks) Store.bookmarks else Store.history
        val items = Store.search(base, search.text.toString())
        adapter.submit(items)
        findViewById<View>(R.id.empty).visibility = if (items.isEmpty()) View.VISIBLE else View.GONE
        findViewById<View>(R.id.list).visibility = if (items.isEmpty()) View.GONE else View.VISIBLE
    }

    class EntryAdapter(
        val onClick: (Store.Entry) -> Unit,
        val onDelete: (Store.Entry) -> Unit
    ) : RecyclerView.Adapter<EntryAdapter.VH>() {
        private var items: List<Store.Entry> = emptyList()
        fun submit(list: List<Store.Entry>) { items = list; notifyDataSetChanged() }

        class VH(v: View) : RecyclerView.ViewHolder(v) {
            val title: TextView = v.findViewById(R.id.title)
            val url: TextView = v.findViewById(R.id.url)
            val delete: ImageButton = v.findViewById(R.id.delete)
        }

        override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH =
            VH(LayoutInflater.from(parent.context).inflate(R.layout.item_entry, parent, false))

        override fun getItemCount() = items.size

        override fun onBindViewHolder(h: VH, pos: Int) {
            val e = items[pos]
            h.title.text = e.title
            h.url.text = e.url
            h.itemView.setOnClickListener { onClick(e) }
            h.delete.setOnClickListener { onDelete(e) }
        }
    }
}
