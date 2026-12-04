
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
