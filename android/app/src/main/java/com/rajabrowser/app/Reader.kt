package com.rajabrowser.app

import org.json.JSONObject

/** Halaman mode baca (versi seluler dari reader desktop). */
object Reader {
    private fun esc(s: String) = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;")

    fun html(d: JSONObject, dark: Boolean): String {
        val bg = if (dark) "#1b1c20" else "#fbf8f1"
        val fg = if (dark) "#e4e4e7" else "#1f1f1f"
        val muted = if (dark) "#9a9aa3" else "#6b6b6b"
        val title = esc(d.optString("title"))
        val byline = esc(d.optString("byline"))
        val site = esc(d.optString("site"))
        val url = esc(d.optString("url"))
        val body = d.optString("html")
        return """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>📖 $title</title>
<style>
:root{--bg:$bg;--fg:$fg;--muted:$muted;--accent:#8b6cff;--size:19px}
body{background:var(--bg);color:var(--fg);margin:0;font:var(--size)/1.7 Georgia,'Noto Serif',serif}
main{max-width:720px;margin:0 auto;padding:24px 18px 120px}
h1{font:700 1.6em/1.25 system-ui,sans-serif;margin:0 0 .3em}
.meta{color:var(--muted);font:14px system-ui,sans-serif;margin-bottom:1.6em}
.meta a,a{color:var(--accent)}
img,video,figure{max-width:100%;height:auto;border-radius:8px}
pre,code{font-size:.8em;overflow:auto;background:rgba(127,127,127,.15);border-radius:6px}
pre{padding:12px} blockquote{border-left:3px solid var(--accent);margin-left:0;padding-left:1em;color:var(--muted)}
table{border-collapse:collapse;max-width:100%;font-size:.85em;display:block;overflow:auto}
td,th{border:1px solid rgba(127,127,127,.3);padding:4px 8px}
#bar{position:fixed;bottom:16px;right:16px;display:flex;gap:8px;font:15px system-ui}
#bar button{background:rgba(127,127,127,.25);color:var(--fg);border:0;border-radius:10px;padding:10px 14px}
</style></head><body>
<div id="bar"><button onclick="z(-2)">A−</button><button onclick="z(2)">A+</button><button onclick="speak()">🔊</button></div>
<main><h1>$title</h1>
<div class="meta">$byline${if (byline.isNotEmpty()) " · " else ""}<a href="$url">$site</a></div>
$body
</main>
<script>
const r=document.documentElement.style;let size=19;
function z(d){size=Math.max(14,Math.min(30,size+d));r.setProperty('--size',size+'px')}
function speak(){if(speechSynthesis.speaking){speechSynthesis.cancel();return}
 const u=new SpeechSynthesisUtterance(document.querySelector('main').innerText);u.lang='id-ID';speechSynthesis.speak(u)}
</script></body></html>"""
    }
}
