// Beranda Raja di Firefox: kotak cari (mesin pencari bawaan Firefox) + pintasan situs teratas.
const COLORS = ['#7C5CFF','#E0573F','#2E9E6B','#2F7CF6','#C2408F','#D98A1C','#11A3A3','#6A6F86'];
function color(s){let h=0;for(const c of s)h=(h*31+c.charCodeAt(0))|0;return COLORS[Math.abs(h)%COLORS.length]}
function host(u){try{return new URL(u).hostname.replace(/^www\./,'')}catch(e){return u}}

function go(q) {
  q = q.trim(); if (!q) return;
  if (/^[a-z]+:\/\//i.test(q)) { location.href = q; return; }
  if (!/\s/.test(q) && /^[\w-]+(\.[\w-]+)+(:\d+)?(\/.*)?$/.test(q)) { location.href = 'https://' + q; return; }
  browser.search.query({ text: q, disposition: 'CURRENT_TAB' });
}
document.getElementById('f').addEventListener('submit', e => { e.preventDefault(); go(document.getElementById('q').value); });
document.getElementById('q').placeholder = 'Cari atau ketik alamat';

const priv = browser.extension.inIncognitoContext;
document.body.classList.toggle('private', priv);
document.title = priv ? 'Jendela privat' : 'Tab Baru';

if (!priv) browser.topSites.get({ limit: 8, onePerDomain: true, includeFavicon: true }).then(list => {
  const box = document.getElementById('tiles');
  if (!list.length) return;
  box.textContent = '';
  for (const t of list.slice(0, 8)) {
    const a = document.createElement('a'); a.className = 'tile'; a.href = t.url;
    const h = host(t.url);
    const av = document.createElement('div'); av.className = 'av';
    if (t.favicon) {
      const img = document.createElement('img'); img.src = t.favicon; img.alt = ''; img.style.cssText = 'width:28px;height:28px';
      av.style.background = 'var(--tile)'; av.append(img);
    } else { av.textContent = (h[0] || '?').toUpperCase(); av.style.background = color(h); }
    const s = document.createElement('span'); s.textContent = (t.title || h).trim();
    a.append(av, s); box.append(a);
  }
}).catch(() => {});
document.getElementById('q').focus();
