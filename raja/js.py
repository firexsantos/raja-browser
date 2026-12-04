"""Potongan JavaScript yang disuntikkan ke halaman."""
import html
import json

# Ambil konten utama halaman (dipakai Reader Mode dan konteks AI).
EXTRACT = r"""
(function(){
  function score(el){
    let s=0; el.querySelectorAll('p').forEach(p=>{ s += Math.min(p.innerText.length, 1000); });
    return s;
  }
  let best = document.querySelector('article') || document.querySelector('main') ||
             document.querySelector('[role=main]');
  if(!best || score(best) < 400){
    let max=0;
    document.querySelectorAll('div,section,article,main').forEach(el=>{
      const sc=score(el) - el.querySelectorAll('a').length*20;
      if(sc>max){max=sc;best=el;}
    });
  }
  best = best || document.body;
  const clone = best.cloneNode(true);
  clone.querySelectorAll('script,style,noscript,iframe,form,nav,footer,header,aside,button,input,svg,[aria-hidden=true],.ad,.ads,.advert,.share,.social,.comments')
       .forEach(e=>e.remove());
  clone.querySelectorAll('*').forEach(e=>{
    [...e.attributes].forEach(a=>{
      if(!['href','src','alt','title','colspan','rowspan'].includes(a.name)) e.removeAttribute(a.name);
    });
    if(e.tagName==='IMG' && e.getAttribute('src')) e.setAttribute('src', new URL(e.getAttribute('src'), location.href).href);
    if(e.tagName==='A' && e.getAttribute('href')) e.setAttribute('href', new URL(e.getAttribute('href'), location.href).href);
  });
  const meta = n => (document.querySelector(`meta[name="${n}"],meta[property="${n}"]`)||{}).content||'';
  return JSON.stringify({
    title: document.title,
    url: location.href,
    byline: meta('author') || meta('article:author'),
    site: meta('og:site_name') || location.hostname,
    html: clone.innerHTML,
    text: (clone.innerText || best.innerText || '').replace(/\n{3,}/g,'\n\n').trim(),
    selection: String(window.getSelection() || '')
  });
})();
"""


def inject_text(text):
    """Masukkan teks ke kotak chat AI (ProseMirror/contenteditable/textarea)."""
    return r"""
(function(text){
  const sels = ['div.ProseMirror[contenteditable=true]', '#prompt-textarea',
    'rich-textarea .ql-editor', 'div[contenteditable=true][role=textbox]',
    'div[contenteditable=true]', 'textarea'];
  let el=null;
  for(const s of sels){ const c=document.querySelector(s); if(c && c.offsetParent!==null){el=c;break;} }
  if(!el) return false;
  el.focus();
  if(el.tagName==='TEXTAREA'){
    const setter=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;
    setter.call(el, (el.value? el.value+'\n':'') + text);
    el.dispatchEvent(new Event('input',{bubbles:true}));
    return true;
  }
  const r=document.createRange(); r.selectNodeContents(el); r.collapse(false);
  const s=window.getSelection(); s.removeAllRanges(); s.addRange(r);
  const ok = document.execCommand('insertText', false, text);
  if(!ok){
    const dt=new DataTransfer(); dt.setData('text/plain', text);
    el.dispatchEvent(new ClipboardEvent('paste',{clipboardData:dt,bubbles:true,cancelable:true}));
  }
  return true;
})(%s);
""" % json.dumps(text)


def reader_html(data, dark, accent):
    bg, fg, muted = ("#1b1c20", "#e4e4e7", "#9a9aa3") if dark else ("#fbf8f1", "#1f1f1f", "#6b6b6b")
    esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>📖 {esc(data.get('title'))}</title>
<style>
:root{{--bg:{bg};--fg:{fg};--muted:{muted};--accent:{accent};--size:20px;--width:720px}}
body{{background:var(--bg);color:var(--fg);margin:0;font:var(--size)/1.7 Georgia,'Noto Serif',serif}}
main{{max-width:var(--width);margin:0 auto;padding:48px 24px 120px}}
h1{{font:700 2em/1.25 system-ui,sans-serif;margin:0 0 .3em}}
.meta{{color:var(--muted);font:15px system-ui,sans-serif;margin-bottom:2em}}
.meta a{{color:var(--accent)}}
img,video,figure{{max-width:100%;height:auto;border-radius:8px}}
a{{color:var(--accent)}} pre,code{{font-size:.8em;overflow:auto;background:rgba(127,127,127,.15);border-radius:6px}}
pre{{padding:12px}} blockquote{{border-left:3px solid var(--accent);margin-left:0;padding-left:1em;color:var(--muted)}}
table{{border-collapse:collapse;max-width:100%;font-size:.85em}} td,th{{border:1px solid rgba(127,127,127,.3);padding:4px 8px}}
#bar{{position:fixed;top:12px;right:12px;display:flex;gap:6px;font:14px system-ui}}
#bar button{{background:rgba(127,127,127,.18);color:var(--fg);border:0;border-radius:8px;padding:6px 10px;cursor:pointer}}
</style></head><body>
<div id="bar">
 <button onclick="z(-2)">A−</button><button onclick="z(2)">A+</button>
 <button onclick="w(-80)">⇥⇤</button><button onclick="w(80)">⇤⇥</button>
 <button onclick="speak()">🔊 Baca</button>
</div>
<main><h1>{esc(data.get('title'))}</h1>
<div class="meta">{esc(data.get('byline'))} · <a href="{esc(data.get('url'))}">{esc(data.get('site'))}</a></div>
{data.get('html','')}
</main>
<script>
const r=document.documentElement.style;let size=20,width=720;
function z(d){{size=Math.max(14,Math.min(32,size+d));r.setProperty('--size',size+'px')}}
function w(d){{width=Math.max(480,Math.min(1200,width+d));r.setProperty('--width',width+'px')}}
function speak(){{if(speechSynthesis.speaking){{speechSynthesis.cancel();return}}
 const u=new SpeechSynthesisUtterance(document.querySelector('main').innerText);u.lang='id-ID';speechSynthesis.speak(u)}}
</script></body></html>"""


def newtab_html(cfg):
    dark = cfg.get("theme.mode") == "dark"
    accent = cfg.get("theme.accent", "#7c5cff")
    bg, fg, card = ("#16171b", "#e6e6ea", "#22232a") if dark else ("#f4f4f7", "#1f1f24", "#ffffff")
    engine = cfg["search_engines"].get(cfg["search_engine"], "https://www.google.com/search?q={}")
    sc = cfg["shortcuts"]
    tips = [("Tab baru", sc["new_tab"]), ("Tab privat", sc["new_private_tab"]),
            ("Panel AI", sc["ai_panel"]), ("Kirim halaman ke AI", sc["ai_send_page"]),
            ("Reader mode", sc["reader"]), ("DevTools", sc["devtools"]),
            ("Pengaturan", sc["settings"]), ("Sembunyikan sidebar", sc["toggle_sidebar"])]
    try:
        from . import resource_path
        crown = resource_path("assets", "raja.svg").read_text("utf-8")
    except OSError:
        crown = ""
    gold = "#e6c46e" if dark else "#9a6f22"
    tips_html = "".join(f"<div><span>{t}</span><kbd>{k}</kbd></div>" for t, k in tips)
    return rf"""<!doctype html><html><head><meta charset="utf-8"><title>Tab Baru</title>
<style>
body{{margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;
 background:radial-gradient(circle at 30% 20%, {accent}33, transparent 50%),{bg};color:{fg};font-family:system-ui,sans-serif}}
.brand{{display:flex;align-items:center;gap:18px;margin:0 0 28px}}
.brand svg{{width:76px;height:76px;filter:drop-shadow(0 8px 20px #0005)}}
h1{{font:600 64px/1 'EB Garamond','Cormorant Garamond',Georgia,'Times New Roman',serif;margin:0;letter-spacing:.5px}}
h1 small{{display:block;font:500 13px/1 system-ui,sans-serif;letter-spacing:7px;color:{gold};margin-top:8px}}
form{{width:min(640px,90vw)}}
input{{width:100%;box-sizing:border-box;padding:16px 22px;font-size:18px;border-radius:999px;border:2px solid transparent;
 background:{card};color:{fg};outline:none;box-shadow:0 6px 30px #0003}}
input:focus{{border-color:{accent}}}
.tips{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 32px;margin-top:40px;font-size:13px;opacity:.75;width:min(520px,90vw)}}
.tips div{{display:flex;justify-content:space-between}}
kbd{{background:{card};padding:2px 8px;border-radius:6px;font-family:inherit}}
</style></head><body>
<div class="brand">{crown}<h1>Raja<small>BROWSER</small></h1></div>
<form id="f" autocomplete="off">
<input name="q" id="q" autofocus placeholder="Cari di {html.escape(cfg['search_engine'])} atau ketik URL…"></form>
<script>
const ENGINE = {json.dumps(engine)};
document.getElementById('f').addEventListener('submit', e => {{
  e.preventDefault();
  const q = document.getElementById('q').value.trim();
  if (!q) return;
  if (/^[a-z][\w+.-]*:\/\//i.test(q)) location.href = q;
  else if (!/\s/.test(q) && /^(localhost|\d{{1,3}}(\.\d{{1,3}}){{3}}|[\w-]+(\.[\w-]+)+)(:\d+)?([/?#].*)?$/.test(q))
    location.href = 'https://' + q;
  else location.href = ENGINE.replace('{{}}', encodeURIComponent(q));
}});
</script>
<div class="tips">{tips_html}</div>
</body></html>"""
