/* Comercial Planner v2.0 · 04 Historial: corridas, avisos, documentos por folio, archivos y bitácora (con su cadena de huellas). */
(function(){
  'use strict';
  const {$,$$,esc,fmt,ico,toast}=P;
  const API=window.LtxApi;
  const TYPES={OPE:'Operación',IMP:'Importación',OPT:'Optimización',A:'Asignación',HC:'Hoja de carga',HD:'Hoja de descarga',CFG:'Configuración',ED:'Edición de guías',ARC:'Archivo guardado'};
  P.TIPOS_DOC=TYPES;
  const SEV={alerta:['Alerta','bad'],aviso:['Aviso','warn'],info:['Info','info'],ok:['Correcto','ok']};
  const abrirTo=d=>({OPE:'#guias',ED:'#guias',OPT:'#optimizacion',A:'#carga'})[d.type];

  async function descargar(folio,btn){await P.ocupado(btn,async()=>{const r=await fetch(`/api/registro/archivos/${folio}`,{headers:{'X-LATTIMEX-Runtime-Token':(await API.get('/api/runtime')).runtime_token}});
    if(!r.ok)throw new Error('No se pudo descargar');const b=await r.blob(),name=(r.headers.get('Content-Disposition')||'').match(/filename="([^"]+)"/)?.[1]||folio;
    const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);P.audit('descargar_archivo','archivo',folio);});}

  function showDoc(f){const d=P.doc(f);if(!d)return;const chain=[];let p=d;while(p&&p.parent){p=P.doc(p.parent);if(p)chain.unshift(p);}
    const kids=P.DOCS.filter(x=>x.parent===f),fl=P.FILES.filter(x=>x.linked===f||x.folio===f),lg=P.AUDIT.filter(x=>x.folio===f);
    const node=(x,lvl,me)=>`<div style="padding:4px 0 4px ${lvl*18}px;font-size:13px">${lvl?'└ ':''}<a class="folio" href="#historial?sub=documentos&folio=${x.folio}" ${me?'style="text-decoration:underline"':''}>${x.folio}</a> <span class="muted">${TYPES[x.type]} · ${esc(x.title)}${x.status!=='vigente'?' · '+x.status:''}</span></div>`;
    $('#dv').innerHTML=`<div class="card-h"><span class="st mute">${d.type}</span><h2 class="num">${d.folio}</h2><span class="sp"></span>${abrirTo(d)?`<button class="btn sm" id="abrirDoc">Abrir</button>`:''}</div>
     <div class="card-b" style="display:flex;flex-direction:column;gap:var(--sp-4)">
      <div class="grid2" style="font-size:13px">${[['Clase',TYPES[d.type]],['Estado',d.status],['Creado',fmt.fecha(d.ts)],['Creado por',d.user_name||'—'],['Descripción',d.title],...Object.entries(d.summary||{}).slice(0,8).map(([k,v])=>[k,k==='costo'?fmt.mxn(v):typeof v==='number'?fmt.n(v,1):v??'—'])].map(([k,v])=>`<div><div class="lbl">${esc(k)}</div>${esc(v)}</div>`).join('')}</div>
      <div><div class="lbl" style="margin-bottom:6px">Flujo de documentos</div><div style="border:1px solid var(--line);padding:8px 12px">${chain.map((x,i)=>node(x,i)).join('')}${node(d,chain.length,true)}${kids.map(x=>node(x,chain.length+1)).join('')}</div></div>
      <div><div class="lbl" style="margin-bottom:6px">Archivos · ${fl.length}</div>${fl.map(x=>`<div style="font-size:13px"><span class="folio">${x.folio}</span> ${esc(x.name)} <span class="muted">· ${esc(x.user_name||'—')}</span></div>`).join('')||'<span class="muted" style="font-size:13px">Sin archivos</span>'}</div>
      <div><div class="lbl" style="margin-bottom:6px">Bitácora del folio · ${lg.length}</div>${lg.map(x=>`<div style="font-size:13px"><span class="num muted">${fmt.fecha(x.ts)}</span> · <b>${esc(x.user_name||'—')}</b> · ${esc(x.action)} · ${esc(x.detail)}</div>`).join('')||'<span class="muted" style="font-size:13px">Sin registros</span>'}</div></div>`;
    if($('#abrirDoc'))$('#abrirDoc').onclick=async()=>{await P.abrirFolio(d.folio);location.hash=abrirTo(d);};}

  P.VIEWS.historial=function(q){const sub=q.get('sub')||'ejecuciones',pre=q.get('folio')||'';
    $('#page').innerHTML=P.subtabs([['ejecuciones','Corridas'],['avisos','Avisos y alertas'],['documentos','Documentos'],['archivos','Archivos'],['bitacora','Bitácora']],sub)+'<div id="cq"></div>';P.bindSub('historial');
    if(sub==='ejecuciones'){const runs=P.DOCS.filter(d=>d.type==='OPT').slice().reverse();
      $('#cq').innerHTML=runs.length?`<div class="card"><div class="card-h"><h2>Corridas</h2><span class="muted">${runs.length} folios</span><span class="sp"></span><span class="muted" style="font-size:12px">Pulse una fila para abrirla</span></div>
       <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Folio</th><th>Fecha</th><th>Operación</th><th class="r">Rutas</th><th class="r">Km</th><th class="r">Costo</th><th class="r">No entregables</th><th>Núcleo</th><th>Estado</th></tr></thead><tbody>
       ${runs.map(d=>`<tr class="click" data-f="${d.folio}"><td><span class="folio">${d.folio}</span></td><td class="num">${fmt.fecha(d.ts)}</td><td class="trunc" title="${esc(d.title)}">${esc(d.title)}</td><td class="r num">${d.summary.rutas??'—'}</td><td class="r num">${fmt.km(d.summary.km||0)}</td><td class="r num">${fmt.mxn(d.summary.costo||0)}</td><td class="r num">${d.summary.no_entregables||0}</td><td class="muted">${esc(d.summary.nucleo||'')}</td>
        <td>${d.status==='vigente'?'<span class="st ok">Vigente</span>':'<span class="st mute">Reemplazada</span>'}</td></tr>`).join('')}</tbody></table></div></div>`:P.vacio('Sin corridas todavía','Cada vez que se optimiza queda una corrida con su folio OPT.','');
      $$('tr[data-f]').forEach(tr=>tr.onclick=async()=>{P.audit('consultar_folio','corrida',tr.dataset.f);await P.abrirFolio(tr.dataset.f);location.hash='#optimizacion';});
    }else if(sub==='avisos'){
      $('#cq').innerHTML=`<div class="card" style="margin-bottom:var(--sp-4)"><div class="card-b"><form id="af" class="row">
        <div class="field" style="width:150px"><label class="lbl" for="as">Severidad</label><select id="as"><option value="">Todas</option>${Object.entries(SEV).map(([k,[l]])=>`<option value="${k}">${l}</option>`).join('')}</select></div>
        <div class="field" style="flex:1;min-width:180px"><label class="lbl" for="ax">Texto o folio</label><input id="ax" placeholder="no entregable, OPT-…"></div>
        <label class="chk" style="align-self:center"><input type="checkbox" id="an"> Sólo sin leer</label>
        <button class="btn primary" type="submit">${ico('search')} Buscar</button><button class="btn" type="button" id="aread">Marcar todo leído</button></form></div></div>
       <div class="card"><div class="card-h"><h2 id="an2">Avisos</h2><span class="sp"></span><span class="muted" style="font-size:12px">Avisos de la aplicación. Las alertas en ruta llegan cuando se conecte el módulo GPS.</span></div>
        <div class="tbl-wrap" style="max-height:calc(100vh - 330px)"><table class="tbl" id="at"><thead><tr><th data-k="ts">Fecha</th><th data-k="sev">Severidad</th><th data-k="title">Aviso</th><th>Detalle</th><th>Folio</th></tr></thead><tbody></tbody></table></div></div>`;
      const draw=()=>{const s=$('#as').value,x=$('#ax').value.trim().toLowerCase(),nw=$('#an').checked;
        const rows=P.NOTES.filter(n=>(!s||n.sev===s)&&(!nw||n.nuevo)&&(!x||(n.title+' '+n.body+' '+(n.folio||'')).toLowerCase().includes(x)));$('#an2').textContent=`Avisos · ${rows.length}`;
        P.sortable($('#at'),rows,rs=>{$('#at tbody').innerHTML=rs.map(n=>`<tr class="${n.nuevo?'nuevo':''}"><td class="num">${fmt.fecha(n.ts)}</td><td><span class="st ${SEV[n.sev][1]}">${SEV[n.sev][0]}</span></td><td><b>${esc(n.title)}</b></td><td class="muted trunc" title="${esc(n.body)}">${esc(n.body)}</td><td>${n.folio?`<a class="folio" href="#historial?sub=documentos&folio=${n.folio}">${n.folio}</a>`:'—'}</td></tr>`).join('')||'<tr><td colspan="5" class="empty">Sin avisos con esos criterios.</td></tr>';});};
      $('#af').onsubmit=e=>{e.preventDefault();draw();};$('#as').onchange=draw;$('#an').onchange=draw;
      $('#aread').onclick=()=>P.ocupado($('#aread'),async()=>{await API.put('/api/registro/avisos-leidos',{});await P.recargar(true);P.route();});draw();
    }else if(sub==='documentos'){
      $('#cq').innerHTML=`<div class="card" style="margin-bottom:var(--sp-4)"><div class="card-b"><form id="qf" class="row">
        <div class="field" style="width:190px"><label class="lbl" for="qt">Clase de documento</label><select id="qt"><option value="">Todas</option>${Object.entries(TYPES).map(([k,l])=>`<option value="${k}">${k} · ${l}</option>`).join('')}</select></div>
        <div class="field" style="width:200px"><label class="lbl" for="qfo">Folio (admite *)</label><input id="qfo" class="num" value="${esc(pre)}" placeholder="OPT-*"></div>
        <div class="field" style="width:150px"><label class="lbl" for="qd1">Desde</label><input id="qd1" type="date"></div><div class="field" style="width:150px"><label class="lbl" for="qd2">Hasta</label><input id="qd2" type="date"></div>
        <div class="field" style="flex:1;min-width:160px"><label class="lbl" for="qx">Texto</label><input id="qx" placeholder="operación, unidad, ruta…"></div>
        <button class="btn primary" id="runQ" type="submit">${ico('search')} Ejecutar <span class="num" style="opacity:.7;font-size:11px">F8</span></button></form></div></div>
       <div style="display:grid;grid-template-columns:minmax(0,1fr) 460px;gap:var(--sp-4)" class="cons-g"><div class="card"><div class="card-h"><h2 id="qn">Resultados</h2></div><div class="tbl-wrap" style="max-height:calc(100vh - 380px)"><table class="tbl" id="qr"><thead><tr><th data-k="folio">Folio</th><th data-k="type">Clase</th><th data-k="title">Descripción</th><th data-k="ts">Fecha</th><th data-k="user_name">Creó</th><th data-k="status">Estado</th></tr></thead><tbody></tbody></table></div></div>
        <div class="card" id="dv"><div class="empty">Elija un documento para ver su flujo, archivos y bitácora.</div></div></div>`;
      const run=()=>{const t=$('#qt').value,fo=$('#qfo').value.trim().toUpperCase(),x=$('#qx').value.trim().toLowerCase(),d1=$('#qd1').value?Date.parse($('#qd1').value+'T00:00:00'):-Infinity,d2=$('#qd2').value?Date.parse($('#qd2').value+'T23:59:59'):Infinity;
        const re=fo?new RegExp('^'+fo.replace(/[.+?^${}()|[\]\\]/g,'\\$&').replace(/\*/g,'.*')+'$'):null;
        const rows=P.DOCS.filter(d=>(!t||d.type===t)&&(!re||re.test(d.folio))&&(!x||(d.title+' '+d.folio).toLowerCase().includes(x))&&Date.parse(d.ts)>=d1&&Date.parse(d.ts)<=d2).slice().reverse();
        $('#qn').textContent=`Resultados · ${rows.length}`;
        P.sortable($('#qr'),rows,rs=>{$('#qr tbody').innerHTML=rs.map(d=>`<tr class="click" data-f="${d.folio}"><td><span class="folio">${d.folio}</span></td><td><span class="st mute">${d.type}</span></td><td>${esc(d.title)}</td><td class="num">${fmt.fecha(d.ts)}</td><td class="trunc" title="${esc(d.user_name||'')}">${esc((d.user_name||'—').replace(/ \([^)]*\)$/,''))}</td><td>${d.status==='vigente'?'<span class="st ok">Vigente</span>':'<span class="st mute">'+d.status+'</span>'}</td></tr>`).join('')||'<tr><td colspan="6" class="empty">Sin resultados con esos criterios.</td></tr>';
          $$('#qr tr[data-f]').forEach(tr=>tr.onclick=()=>{$$('#qr tr').forEach(z=>z.removeAttribute('aria-selected'));tr.setAttribute('aria-selected','true');showDoc(tr.dataset.f);});});
        if(rows.length===1)showDoc(rows[0].folio);};
      $('#qf').onsubmit=e=>{e.preventDefault();run();};run();
      document.onkeydown=e=>{if(e.key==='F8'&&location.hash.startsWith('#historial')){e.preventDefault();$('#runQ')?.click();}};
    }else if(sub==='archivos'){const kinds={csv_importado:'CSV importado',hoja_carga:'Hoja de carga',hoja_descarga:'Hoja de descarga',resultado_json:'Resultado',respaldo:'Respaldo',adjunto:'Adjunto'};
      $('#cq').innerHTML=`<div class="card"><div class="card-h"><h2>${P.FILES.length} archivos</h2><span class="sp"></span><input id="fq" type="search" placeholder="Nombre o folio" aria-label="Buscar archivo" class="search"></div>
        <div class="tbl-wrap" style="max-height:calc(100vh - 300px)"><table class="tbl" id="ft"><thead><tr><th data-k="folio">Folio</th><th data-k="name">Archivo</th><th data-k="kind">Tipo</th><th class="r" data-k="size">Tamaño</th><th>SHA-256</th><th data-k="linked">Documento</th><th data-k="ts">Fecha</th><th data-k="user_name">Guardó</th><th></th></tr></thead><tbody></tbody></table></div>
        <div class="card-b"><div class="note"><b>ARC</b> es el folio de un archivo guardado: el CSV importado, cada hoja de carga o descarga, o un respaldo. El archivo se guarda tal cual en la carpeta de datos de esta computadora, con su huella SHA-256 para comprobar que nadie lo modificó, y queda ligado al documento que lo originó (IMP, HC, HD…). Las guías agregadas, cambiadas o quitadas a mano no generan ARC sino un folio <b>ED</b> (edición) ligado a la operación. Cada descarga queda en la bitácora.</div></div></div>`;
      const draw=()=>{const qq=$('#fq').value.toLowerCase();P.sortable($('#ft'),P.FILES.filter(f=>!qq||(f.name+f.folio+(f.linked||'')).toLowerCase().includes(qq)).slice().reverse(),rs=>{
        $('#ft tbody').innerHTML=rs.map(f=>`<tr><td><span class="folio">${f.folio}</span></td><td>${esc(f.name)}</td><td>${kinds[f.kind]||f.kind}</td><td class="r num">${(f.size/1024).toFixed(1)} KB</td><td class="num muted">${String(f.sha).slice(0,12)}…</td>
          <td>${f.linked?`<a class="folio" href="#historial?sub=documentos&folio=${f.linked}">${f.linked}</a>`:'—'}</td><td class="num">${fmt.fecha(f.ts)}</td><td>${esc(f.user_name||'—')}</td><td class="r"><button class="btn link sm" data-dl="${f.folio}">${ico('down')} Descargar</button></td></tr>`).join('')||'<tr><td colspan="9" class="empty">Sin archivos.</td></tr>';
        $$('[data-dl]').forEach(b=>b.onclick=()=>descargar(b.dataset.dl,b));});};$('#fq').oninput=draw;draw();
    }else{const acts=[...new Set(P.AUDIT.map(a=>a.action))].sort();
      $('#cq').innerHTML=`<div class="card"><div class="card-h"><h2>Bitácora</h2><span id="integ" class="st mute">Comprobando la cadena de huellas…</span><span class="sp"></span>
        <select id="ba" aria-label="Acción" class="search"><option value="">Todas las acciones</option>${acts.map(a=>`<option>${esc(a)}</option>`).join('')}</select></div>
        <div class="tbl-wrap" style="max-height:calc(100vh - 300px)"><table class="tbl" id="bt"><thead><tr><th>Fecha y hora</th><th>Usuario</th><th>Acción</th><th>Objeto</th><th>Folio</th><th>Detalle</th></tr></thead><tbody></tbody></table></div>
        <div class="card-b"><div class="note">Registro de sólo agregar: nadie, ni el administrador, puede editar o borrar una entrada. Cada fila guarda la huella de la anterior, así que una alteración rompe la cadena y se detecta.</div></div></div>`;
      const draw=()=>{const a=$('#ba').value;$('#bt tbody').innerHTML=P.AUDIT.filter(x=>!a||x.action===a).map(x=>`<tr><td class="num">${fmt.fecha(x.ts)}</td><td>${esc(x.user_name||'—')}</td><td><span class="st ${x.action==='optimizar'?'ok':'mute'}">${esc(x.action)}</span></td><td>${esc(x.entity)}</td><td>${x.folio?`<a class="folio" href="#historial?sub=documentos&folio=${x.folio}">${x.folio}</a>`:'—'}</td><td class="muted">${esc(x.detail)}</td></tr>`).join('')||'<tr><td colspan="6" class="empty">Sin registros.</td></tr>';};
      $('#ba').onchange=draw;draw();API.get('/api/registro/verificar').then(v=>{const el=$('#integ');if(!el)return;el.className='st '+(v.integra?'ok':'bad');el.textContent=v.integra?`Cadena íntegra · ${v.filas} registros`:`Cadena rota en el registro ${v.fila}`;}).catch(()=>{});}
  };
})();
