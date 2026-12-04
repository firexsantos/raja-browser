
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
})("__RAJA_TEXT__");
