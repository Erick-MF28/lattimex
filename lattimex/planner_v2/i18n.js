/* Comercial Planner v2.0 · idioma de la interfaz (español / English).
   El Planner se escribe en español; este módulo traduce lo que se muestra cuando el idioma es inglés.
   - El idioma sale de localStorage («ltx_lang») o, la primera vez, del idioma del navegador / Windows.
   - El catálogo (i18n_en.js) va de texto en español a texto en inglés. {} es un comodín: lo que ocupa
     se traduce a su vez (p. ej. «Hoja de carga · R-{}»).
   - Un MutationObserver traduce nodos de texto, atributos para personas (placeholder, title, aria-label, alt),
     el título de la página y los cuadros confirm/alert. Los datos del usuario (nombres, direcciones, notas)
     no están en el catálogo, así que se quedan como se capturaron.
   - Para que un elemento no se traduzca nunca: atributo data-sin-traducir.
   Añadir un texto nuevo al Planner = añadir su par en i18n_en.js (ver docs/en/TRANSLATING.md). */
window.I18N=(function(){
  'use strict';
  const LS='ltx_lang';
  let lang='es';
  try{lang=localStorage.getItem(LS)||'';}catch(e){}
  /* ?lang=es|en (lo usa el lanzador la primera vez, con el idioma de Windows) fija el idioma y se recuerda */
  const pedido=new URLSearchParams(location.search).get('lang');
  if(pedido==='es'||pedido==='en'){lang=pedido;try{localStorage.setItem(LS,lang);}catch(e){}}
  if(lang!=='es'&&lang!=='en')lang=/^es\b/i.test(navigator.language||'es')?'es':'en';
  document.documentElement.lang=lang;
  const loc=lang==='en'?'en-US':'es-MX';
  const EXACT=new Map(),PATS=[],cache=new Map();
  const norm=s=>s.replace(/\s+/g,' ').trim();
  /* Agrega pares es→en. Las claves con {} se vuelven expresiones; se prueban de la más larga a la más corta. */
  function add(obj){
    for(const [es,en] of Object.entries(obj)){const k=norm(es);
      if(!/\{n?\}/.test(k)){EXACT.set(k,en);continue;}
      /* {} = cualquier texto (no vacío); {n} = sólo una cifra (con $, %, comas o puntos), para no tocar datos del usuario */
      const piezas=k.split(/(\{n?\})/),lits=piezas.filter((x,i)=>i%2===0);
      const re=new RegExp('^'+piezas.map((x,i)=>i%2?(x==='{n}'?'([-+−]?\\$?\\d[\\d.,]*)':'(.+?)'):x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('')+'$','s');
      PATS.push({re,en,larga:lits.reduce((a,b)=>b.length>a.length?b:a,'').trim(),peso:lits.join('').length});}
    PATS.sort((a,b)=>b.peso-a.peso);cache.clear();
  }
  function rellenar(en,grupos){let i=0;return en.replace(/\{\}/g,()=>tr(grupos[i++]??''));}
  /* Traduce una cadena completa; devuelve la misma si no la conoce. */
  function tr(s){
    if(lang==='es'||s==null)return s;s=String(s);
    const k=norm(s);if(!k||!/[A-Za-zÁÉÍÓÚáéíóúÑñ¿¡]/.test(k))return s;
    if(cache.has(k))return conBordes(s,cache.get(k));
    let r=EXACT.get(k);
    if(r===undefined)for(const p of PATS){if(p.larga&&!k.includes(p.larga))continue;const m=p.re.exec(k);if(m){r=rellenar(p.en,m.slice(1));break;}}
    if(r===undefined&&k.includes(' · ')){const partes=k.split(' · '),t=partes.map(x=>tr(x));if(t.some((x,i)=>x!==partes[i]))r=t.join(' · ');}
    /* lista separada por comas: sólo si TODAS las partes se traducen (así no se tocan direcciones) */
    if(r===undefined&&k.includes(', ')){const partes=k.split(', '),t=partes.map(x=>tr(x));if(t.every((x,i)=>x!==partes[i]))r=t.join(', ');}
    if(r===undefined){const m=/^(.*?)(\s*[:*…]+)$/.exec(k);if(m&&m[1]){const t=tr(m[1]);if(t!==m[1])r=t+m[2];}}
    /* código al frente («03 Carga y despacho», «CFG Flota», «R-01 …»): se conserva y se traduce el resto */
    if(r===undefined){const m=/^([0-9]{2}|[A-Z]{2,4}|[A-Z]+-[0-9]+)\s+(.+)$/.exec(k);if(m){const t=tr(m[2]);if(t!==m[2])r=m[1]+' '+t;}}
    if(r===undefined)r=k;
    if(cache.size>5000)cache.clear();cache.set(k,r);return conBordes(s,r);
  }
  const conBordes=(orig,t)=>{const a=/^\s*/.exec(orig)[0],b=/\s*$/.exec(orig)[0];return a+t+b;};
  /* ---- DOM */
  const ATR=['placeholder','title','aria-label','alt'];
  const saltar=el=>!el||el.closest&&el.closest('[data-sin-traducir],textarea,script,style,[contenteditable="true"]');
  function textoNodo(n){const p=n.parentElement;if(saltar(p))return;const v=n.nodeValue,t=tr(v);if(t===v)return;
    /* <option> sin value toma su texto como valor: se guarda el original para que los filtros sigan funcionando */
    if(p.tagName==='OPTION'&&!p.hasAttribute('value'))p.setAttribute('value',p.text);
    n.nodeValue=t;}
  function atributos(el){if(saltar(el))return;
    for(const a of ATR){const v=el.getAttribute(a);if(v){const t=tr(v);if(t!==v)el.setAttribute(a,t);}}
    if(el.tagName==='INPUT'&&/^(button|submit)$/i.test(el.type)&&el.value){const t=tr(el.value);if(t!==el.value)el.value=t;}}
  function recorrer(raiz){
    if(raiz.nodeType===3){textoNodo(raiz);return;}
    if(raiz.nodeType!==1&&raiz.nodeType!==9&&raiz.nodeType!==11)return;
    if(raiz.nodeType===1){if(saltar(raiz))return;atributos(raiz);}
    const w=document.createTreeWalker(raiz,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT);
    while(w.nextNode()){const n=w.currentNode;if(n.nodeType===3)textoNodo(n);else atributos(n);}
  }
  function arrancar(){
    if(lang==='es')return;
    recorrer(document.documentElement);
    new MutationObserver(ms=>{for(const m of ms){
      if(m.type==='childList')m.addedNodes.forEach(recorrer);
      else if(m.type==='characterData')textoNodo(m.target);
      else if(m.type==='attributes')atributos(m.target);}})
      .observe(document.documentElement,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:ATR});
    const c=window.confirm.bind(window),a=window.alert.bind(window);
    window.confirm=m=>c(tr(m));window.alert=m=>a(tr(m));
  }
  /* Cambiar de idioma recarga la página: el texto original es el español. */
  function cambiar(nuevo){try{localStorage.setItem(LS,nuevo);}catch(e){}location.reload();}
  /* Botón ES | EN para la barra superior y la pantalla de acceso. */
  const boton=()=>`<span class="lang-sw" data-sin-traducir role="group" aria-label="${lang==='en'?'Language':'Idioma'}">`+
    ['es','en'].map(l=>`<button type="button" class="btn link sm" data-lang="${l}" aria-pressed="${l===lang}" lang="${l}" title="${l==='es'?'Español':'English'}">${l.toUpperCase()}</button>`).join('<span aria-hidden="true">|</span>')+'</span>';
  document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('[data-lang]');if(b&&b.dataset.lang!==lang)cambiar(b.dataset.lang);});
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',arrancar);else arrancar();
  return {lang,loc,tr,add,cambiar,boton};
})();
