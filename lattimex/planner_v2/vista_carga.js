/* Comercial Planner v2.0 · 03 Carga y despacho: asignación de operarios (folio A), acomodo 3D paso a paso y hojas HC/HD
   (una de cada una por ruta) con referencia de posición para el cargador: tramo (largo), carril (ancho) y nivel (alto). */
(function(){
  'use strict';
  const {$,$$,esc,fmt,ico,toast,hhmm,rid,DOORS}=P;
  const API=window.LtxApi,ISO=window.LtxIso;
  let PACK='paquete',VISTA=window.LtxIso.VIEW0.slice();const CAMBIOS=new Map();

  /* Cuadrícula de referencia: tramos de ~50 cm desde la cabina (1) hacia la puerta, carriles de ~50 cm (A = izquierda vista
     desde la puerta; 2.0.9: en la planta, vista desde arriba con la cabina a la izquierda, A va abajo, igual que en el 3D) y niveles de ~40 cm desde el piso (1). La posición de cada caja es la de su centro en planta y su base en alto. */
  function rejilla(cargo){const [L,W,H]=cargo,nT=Math.max(1,Math.round(L/50)),nC=Math.max(2,Math.min(6,Math.round(W/50))),nN=Math.max(1,Math.round(H/40));
    return {L,W,H,nT,nC,nN,tL:L/nT,cW:W/nC,nH:H/nN};}
  const letra=i=>String.fromCharCode(65+i);
  function refDe(p,R){const t=Math.min(R.nT,Math.floor((+p.x+ +p.lengthCm/2)/R.tL)+1),c=Math.min(R.nC-1,Math.floor((+p.y+ +p.widthCm/2)/R.cW)),n=Math.min(R.nN,Math.floor((+p.z+0.5)/R.nH)+1);
    return {t,c:letra(c),n,txt:`T${t} · ${letra(c)} · N${n}`};}
  /* Planta y corte con la rejilla, en un solo ancho fijo (700 unidades) para que se lean igual en pantalla, impresión y archivo. */
  function dibujos(R){const W=700,pad=34,der=40,s=(W-pad-der)/R.L,h=R.W*s,hz=R.H*s,TX='font-family:monospace;font-size:15px;font-weight:700;fill:#222',
      CL='stroke:#888;stroke-width:1;stroke-dasharray:4 4',CJ='fill:#f5f1e8;stroke:#222;stroke-width:2.5',LB='font-family:sans-serif;font-size:12px;fill:#666';
    const lin=(x1,y1,x2,y2)=>`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" style="${CL}"/>`,tx=(x,y,t,a='middle',st=TX)=>`<text x="${x}" y="${y}" text-anchor="${a}" style="${st}">${t}</text>`;
    const tramos=(alto)=>Array.from({length:R.nT-1},(_,i)=>lin(pad+(i+1)*R.tL*s,pad,pad+(i+1)*R.tL*s,pad+alto)).join('')+Array.from({length:R.nT},(_,i)=>tx(pad+(i+.5)*R.tL*s,pad-10,'T'+(i+1))).join('');
    const planta=`<svg viewBox="0 -20 ${W} ${h+pad+50}" class="rej" role="img" aria-label="Planta de la caja con tramos y carriles"><rect x="${pad}" y="${pad}" width="${R.L*s}" height="${h}" style="${CJ}"/>
      ${tramos(h)}${Array.from({length:R.nC-1},(_,i)=>lin(pad,pad+(i+1)*R.cW*s,pad+R.L*s,pad+(i+1)*R.cW*s)).join('')}${Array.from({length:R.nC},(_,i)=>tx(pad-12,pad+h-(i+.5)*R.cW*s+5,letra(i))).join('')}
      ${tx(pad,pad+h+20,'◀ CABINA','start',LB)}${tx(pad+R.L*s/2,pad+h+20,'lado izquierdo (A)','middle',LB)}${tx(pad+R.L*s/2,pad-30,'lado derecho','middle',LB)}${tx(pad+R.L*s,pad+h+20,'PUERTA TRASERA ▶','end',LB)}</svg>`;
    const corte=`<svg viewBox="0 0 ${W} ${hz+pad+30}" class="rej" role="img" aria-label="Corte de la caja con tramos y niveles"><rect x="${pad}" y="${pad}" width="${R.L*s}" height="${hz}" style="${CJ}"/>
      ${tramos(hz)}${Array.from({length:R.nN-1},(_,i)=>lin(pad,pad+hz-(i+1)*R.nH*s,pad+R.L*s,pad+hz-(i+1)*R.nH*s)).join('')}${Array.from({length:R.nN},(_,i)=>tx(pad+R.L*s+20,pad+hz-(i+.5)*R.nH*s+5,'N'+(i+1))).join('')}
      ${tx(pad,pad+hz+20,'◀ CABINA · piso','start',LB)}${tx(pad+R.L*s,pad+hz+20,'PUERTA TRASERA ▶','end',LB)}</svg>`;
    return {planta,corte};}
  /* Paquete k de la guía (ids <guía>#<k>, en el orden de sus paquetes y cantidades): «G-… · 2/5 Tubo PTR». */
  const etiqueta=(p,g)=>{if(!g)return String(p.guideId);if(!(g.npk>1))return g.id;const k=+String(p.guideId).split('#')[1]||1;
    const desc=g.pk.flatMap(x=>Array(x.qty).fill(x.desc))[k-1]||'';return `${g.id} · ${k}/${g.npk}${desc?' '+desc:''}`;};
  /* 2.0.5 · Orden de carga para personas: el motor entrega las cajas en el orden de las entregas (la primera entrega va junto a
     la puerta), no en el que se suben. Aquí se ordenan de la cabina hacia la puerta (franjas de 10 cm), del piso hacia arriba y de
     un costado al otro, sin subir nunca una caja antes de las que la sostienen. Las posiciones no cambian. */
  function ordenCarga(pl){const B=pl.map(p=>({x:+p.x,y:+p.y,z:+p.z,l:+p.lengthCm,w:+p.widthCm,h:+p.heightCm})),n=B.length,e=.5;
    const bajo=B.map(a=>B.map((b,j)=>j).filter(j=>{const b=B[j];return b!==a&&a.z>e&&Math.abs(b.z+b.h-a.z)<e&&Math.min(a.x+a.l,b.x+b.l)-Math.max(a.x,b.x)>e&&Math.min(a.y+a.w,b.y+b.w)-Math.max(a.y,b.y)>e;}));
    const clave=i=>[Math.floor(B[i].x/10+1e-6),B[i].z,B[i].y,B[i].x],menor=(i,j)=>{const a=clave(i),b=clave(j);for(let k=0;k<4;k++)if(a[k]!==b[k])return a[k]<b[k];return i<j;};
    const hecho=new Array(n).fill(false),orden=[];
    while(orden.length<n){let mejor=-1;for(let i=0;i<n;i++)if(!hecho[i]&&bajo[i].every(j=>hecho[j])&&(mejor<0||menor(i,mejor)))mejor=i;
      if(mejor<0)mejor=hecho.indexOf(false);hecho[mejor]=true;orden.push(mejor);}
    return orden.map(i=>pl[i]);}
  P.ordenCarga=ordenCarga;
  function cajas(r){const G=P.OPE.guides,byDb=new Map(G.map(g=>[String(g.db),g])),R=rejilla(r.vehicle?r.vehicle.cargo:[300,170,170]);
    return ordenCarga(r.placements).map((p,k)=>{const g=byDb.get(String(p.guideId).split('#')[0]),ref=refDe(p,R);return {k,x:+p.x,y:+p.y,z:+p.z,l:+p.lengthCm,w:+p.widthCm,h:+p.heightCm,rank:+p.deliveryRank||1,fragile:!!p.fragile,
      ref,guia:g?g.id:p.guideId,tip:`Caja ${k+1} de ${r.placements.length} · ${etiqueta(p,g)} · ${ref.txt} · ${fmt.n(p.lengthCm)}×${fmt.n(p.widthCm)}×${fmt.n(p.heightCm)} cm · ${fmt.n(p.weightKg||0,1)} kg${p.fragile?' · FRÁGIL':''}`};});}
  const opActual=r=>CAMBIOS.has(r.id)?P.OPS.find(o=>o.id===CAMBIOS.get(r.id))||null:P.opDeRuta(r);
  const hojaDe=(kind,a,r)=>a&&P.DOCS.find(d=>d.type===kind&&d.parent===a.folio&&d.route===r.id);

  async function emitir(btn){const RUN=P.RUN,prev=P.asigVigente();
    if(RUN.routes.some(r=>!r.packing))return toast('Falta verificar el acomodo de una ruta.');
    if(RUN.result.despachable===false&&!confirm('El plan requiere revisión. ¿Emitir la asignación sólo para las rutas mostradas?'))return;
    if(prev&&!CAMBIOS.size)return toast(`La asignación vigente es ${prev.folio}`);
    await P.ocupado(btn,async()=>{const filas=RUN.routes.map(r=>({route_no:r.id,vehicle_id:r.vehicle?r.vehicle.id:null,operator_id:opActual(r)?.id||null}));
      const sinOp=filas.filter(f=>!f.operator_id).length;
      const a=await P.nuevoDoc('A',{parent:RUN.doc.folio,run_id:RUN.doc.run_id,title:prev?`Cambio de operario (${[...CAMBIOS.keys()].map(x=>'R-'+String(x).padStart(2,'0')).join(', ')})`:'Asignación de operarios',
        replaces:prev?[prev.folio]:[],summary:{rutas:filas.length,sin_operario:sinOp,reemplaza:prev?prev.folio:null}});
      await API.post('/api/registro/asignaciones',{folio:a.folio,run_id:RUN.doc.run_id,routes:filas});
      P.audit('asignar','ruta',a.folio,prev?`reemplaza ${prev.folio}`:`${filas.length} rutas`);
      if(prev)P.aviso({ch:'app',sev:'info',title:'Operario reasignado',body:`${a.folio} reemplaza ${prev.folio}`,folio:a.folio});
      CAMBIOS.clear();await P.recargar(true);P.CTX.a=a.folio;P.route();toast(`Asignación emitida · ${a.folio}${sinOp?` · ${sinOp} ruta(s) sin operario`:''}`);});}

  /* Hoja de carga o de descarga: una por ruta y asignación; volver a imprimir conserva el folio. */
  async function hoja(kind,r,btn){if(!r.packing)return toast('Falta verificar el acomodo de una ruta.');const a=P.asigVigente();if(!a)return toast('Primero emita la asignación: las hojas cuelgan de su folio A');
    const v=r.vehicle,op=P.opDeRuta(r),G=P.OPE.guides,h=r.horario,R=rejilla(v?v.cargo:[300,170,170]),byDb=new Map(G.map(g=>[String(g.db),g]));
    await P.ocupado(btn,async()=>{let d=hojaDe(kind,a,r),nueva=false;
      if(!d){d=await P.nuevoDoc(kind,{parent:a.folio,run_id:P.RUN.doc.run_id,route_no:r.id,title:`${kind==='HC'?'Hoja de carga':'Hoja de descarga'} · R-${String(r.id).padStart(2,'0')}`,summary:{ruta:r.id,cajas:r.placements.length,entregas:r.stops.length}});nueva=true;}
      P.audit(nueva?'imprimir':'reimprimir','hoja',d.folio,`R-${String(r.id).padStart(2,'0')}`);
      const cab=[['No. de operación',P.CTX.ope||'—'],['No. de optimización',P.RUN.doc.folio],['No. de asignación',a.folio],[kind==='HC'?'No. de hoja de carga':'No. de hoja de descarga',d.folio],
        ['Ruta',`R-${String(r.id).padStart(2,'0')}`],['Unidad',v?`${v.name}${v.plate?' · '+v.plate:''}`:'—'],['Operario',op?op.name:'sin operario'],['Fecha',fmt.fecha(new Date())]];
      let cuerpo;
      if(kind==='HC'){const g=dibujos(R);
        const filas=ordenCarga(r.placements).map((p,k)=>{const ref=refDe(p,R),gg=byDb.get(String(p.guideId).split('#')[0]);return [k+1,etiqueta(p,gg),`${fmt.n(p.lengthCm)}×${fmt.n(p.widthCm)}×${fmt.n(p.heightCm)}`,fmt.n(p.weightKg||0,1)+' kg',`T${ref.t}`,ref.c,`N${ref.n}`,p.fragile?'Frágil':''];});
        cuerpo=`<p class="hoja-nota">Orden de carga: siga el número (#), de la cabina hacia la puerta y del piso hacia arriba. <b>Tramo</b> = franja de ${fmt.n(R.tL,0)} cm a lo largo, desde la cabina (T1) · <b>Carril</b> = franja de ${fmt.n(R.cW,0)} cm a lo ancho, A a la izquierda vista desde la puerta (en la planta, abajo; de la cabina hacia la puerta, A queda a la derecha) · <b>Nivel</b> = franja de ${fmt.n(R.nH,0)} cm de alto desde el piso (N1).</p>
          <div class="hoja-rej"><figure><figcaption>Planta · vista desde arriba (tramo y carril)</figcaption>${g.planta}</figure><figure><figcaption>Corte · vista lateral izquierda (tramo y nivel)</figcaption>${g.corte}</figure></div>
          <table class="tbl"><thead><tr>${['#','Guía','Medidas (cm)','Peso','Tramo','Carril','Nivel','Nota'].map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${filas.map(f=>`<tr>${f.map(c=>`<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;}
      else{const filas=r.stops.map((i,k)=>{const g=G[i],p=h&&h.paradas[k];return [k+1,g.id,g.name,g.addr,g.phone||'',g.tw?`${hhmm(g.tw[0])}–${hhmm(g.tw[1])}`:'',p?hhmm(p.llegada_min):''];});
        cuerpo=`<table class="tbl"><thead><tr>${['#','Guía','Destinatario','Dirección','Teléfono','Ventana','Llegada'].map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${filas.map(f=>`<tr>${f.map(c=>`<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;}
      const html=`<div class="hoja"><h2>${kind==='HC'?'Hoja de carga':'Hoja de descarga'}</h2><ul class="hoja-cab">${cab.map(([k,x])=>`<li><span>${k}</span><b class="num">${esc(x)}</b></li>`).join('')}</ul>${cuerpo}</div>`;
      const nombre=`${d.folio}_R-${String(r.id).padStart(2,'0')}.html`;
      if(nueva)await API.post('/api/registro/archivos',{kind:kind==='HC'?'hoja_carga':'hoja_descarga',filename:nombre,linked:d.folio,
        content:`<!doctype html><meta charset="utf-8"><title>${d.folio}</title><style>body{font:13px system-ui;margin:24px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:4px 6px;text-align:left}.hoja-cab{list-style:none;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:4px 16px}.hoja-cab span{display:block;color:#666;font-size:11px}svg line{stroke:#999}svg rect{fill:none;stroke:#333}svg text{font:11px system-ui}</style>${html}`});
      const tituloPrevio=document.title;
      const dd=P.drawer(`${kind==='HC'?'Hoja de carga':'Hoja de descarga'} · ${d.folio}`,html,
        `<span class="muted" style="font-size:12px;margin-right:auto">${nueva?`Archivo ${esc(nombre)}`:'Reimpresión del mismo folio'}</span><button class="btn" type="button" data-x>Cerrar</button><button class="btn primary" type="button" id="imprimir">${ico('print')} Imprimir</button>`);
      dd.q('#imprimir').onclick=()=>{document.title=`${d.folio}_R-${String(r.id).padStart(2,'0')}`;window.print();document.title=tituloPrevio;};
      await P.recargar(true);actualizarHojas();});}
  function actualizarHojas(){const a=P.asigVigente();if(!a||!P.RUN)return;P.RUN.routes.forEach(r=>{const cel=$(`[data-hojas="${r.id}"]`);if(!cel)return;
    const hc=hojaDe('HC',a,r),hd=hojaDe('HD',a,r);cel.innerHTML=`${hc?`<span class="st ok">${hc.folio}</span>`:'<span class="st mute">HC pendiente</span>'} ${hd?`<span class="st ok">${hd.folio}</span>`:'<span class="st mute">HD pendiente</span>'}`;});}

  P.VIEWS.carga=function(q){if(P.ANIM){P.ANIM.pause();P.ANIM=null;}
    const RUN=P.RUN;if(!RUN){$('#page').innerHTML=P.ctxLine('a')+P.vacio('Todavía no hay corrida','Optimice la operación para ver la asignación, el acomodo 3D y las hojas.',`<a class="btn primary" href="#optimizacion">Ir a Optimización</a>`);return;}
    const R=RUN.routes,cur=P.isCur(),aDoc=P.asigVigente(),puede=P.puede('admin','despacho');P.CTX.a=aDoc?aDoc.folio:null;
    let r=R.find(x=>x.id===+(q.get('r')||1))||R[0];
    if(!r){$('#page').innerHTML=P.ctxLine('a')+P.vacio('La corrida no tiene rutas','Ninguna guía se pudo asignar a una unidad.','');return;}
    const v=r.vehicle,op=opActual(r);
    $('#page').innerHTML=P.ctxLine('a',cur&&puede?`<button class="btn ${aDoc&&!CAMBIOS.size?'':'primary'}" id="saveA" title="Confirma unidad y operario de cada ruta y emite el folio de asignación (A); las hojas cuelgan de él">${aDoc?(CAMBIOS.size?`Emitir ${CAMBIOS.size} cambio${CAMBIOS.size>1?'s':''} · folio A nuevo`:'Asignación emitida'):'Emitir asignación · folio A'}</button>`:'')+
     `${RUN.result.despachable===false?'<div class="note warn-note">Revisar antes de despachar</div>':''}<div class="card" style="margin-bottom:var(--sp-4)"><div class="card-h"><h2>Asignación de la corrida</h2><span class="sp"></span><span class="muted" style="font-size:12px">La unidad la fija el optimizador; aquí se elige el operario de cada ruta.</span></div><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Ruta</th><th class="r">Entregas</th><th class="r">Recorrido</th><th>Unidad (del optimizador)</th><th>Operario</th><th class="r">Ocupación</th><th>Hojas</th></tr></thead><tbody>
      ${R.map(x=>{const ox=opActual(x),chg=CAMBIOS.has(x.id);
        return `<tr class="click" data-r="${x.id}" aria-selected="${x.id===r.id}"><td>${rid(x.id)}</td><td class="r num">${x.stops.length}</td><td class="r num">${fmt.km(x.km)} km</td>
        <td><span class="fixed">${P.unidad(x.vehicle)}</span></td>
        <td>${cur&&puede?`<select data-o="${x.id}" aria-label="Operario de R-${x.id}" class="${chg?'chg':''}"><option value="">— sin operario —</option>${P.OPS.map(o=>`<option value="${o.id}" ${ox&&o.id===ox.id?'selected':''}>${esc(o.name)}</option>`).join('')}</select>`:esc(ox?ox.name:'—')}${chg?' <span class="st warn">cambiado</span>':''}</td>
        <td class="r num">${x.volume_pct}%</td><td data-hojas="${x.id}"></td></tr>`;}).join('')}</tbody></table></div></div>
     <div style="display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:var(--sp-4)" class="carga-g">
      <div class="card"><div class="card-h">${rid(r.id)}<h2>Acomodo 3D · ${esc(v?v.name:'')}</h2><span class="sp"></span>
        <div class="seg" role="group" aria-label="Vista de las cajas"><button type="button" data-ps="paquete" aria-pressed="${PACK==='paquete'}">Paquetes</button><button type="button" data-ps="color" aria-pressed="${PACK==='color'}">Color por parada</button></div>
        <div class="pack-legend"><span>1.ª entrega · puerta</span><span class="grad"></span><span>última · cabina</span></div></div>
       <div class="muted" style="font-size:12px;padding:8px var(--sp-4) 0" id="rcargo"></div>
       ${P.vistaCtl('carga')}<div class="pack-stage" id="rstage" aria-label="Acomodo 3D de la ruta"></div>
       <div class="row no-print paso" style="align-items:center;padding:var(--sp-3) var(--sp-4);border-top:1px solid var(--line)">
        <button class="btn sm" id="rprev" type="button" aria-label="Caja anterior">◀ Anterior</button><button class="icon-btn" id="rplay" aria-label="Reproducir o pausar">${ico('pause')}</button><button class="btn sm" id="rnext" type="button" aria-label="Caja siguiente">Siguiente ▶</button>
        <input type="range" id="rscrub" min="0" value="0" style="flex:1" aria-label="Cajas colocadas"><span class="num" id="rprog" style="font-size:12px"></span></div>
       <div class="card-b" style="padding-top:0"><div class="paso-info" id="rpick">Use «Siguiente» para revisar el acomodo caja por caja, en el orden en que se cargan.</div></div></div>
      <div class="card" style="display:flex;flex-direction:column"><div class="card-h"><h2>Hojas de la ruta</h2></div>
       <div class="card-b" style="display:flex;flex-direction:column;gap:var(--sp-2)"><div class="row" style="align-items:center;gap:10px">${op?P.avatar(op,44):''}<div>${P.unidad(v)} · ${esc(op?op.name:'sin operario')}<div class="muted" style="font-size:12px">Puertas: ${v?v.doors.map(d=>DOORS[d]).join(' · '):'—'}${r.lifo?'':' · <b style="color:var(--warn)">orden de descarga relajado</b>'}</div></div></div>
        <div class="row"><button class="btn" id="hc">${ico('print')} Hoja de carga</button><button class="btn" id="hd">${ico('print')} Hoja de descarga</button></div></div>
       <div class="lbl" style="padding:0 var(--sp-4) 6px">Descarga · parada</div>
       <ol class="list" id="rstops" style="overflow:auto;max-height:360px;border-top:1px solid var(--line)">${r.stops.map((i,k)=>`<li data-stop="${k+1}" style="display:grid;grid-template-columns:28px 18px 1fr auto;gap:8px;align-items:center;padding:6px var(--sp-4);font-size:12.5px;cursor:pointer"><span class="num muted">${k+1}</span><i style="width:12px;height:12px;border-radius:3px;background:${ISO.color(r.stops.length>1?k/(r.stops.length-1):0)}"></i><b class="num">${esc(P.OPE.guides[i].id)}</b><span class="muted">${P.OPE.guides[i].tw?P.twTxt(P.OPE.guides[i]):''}</span></li>`).join('')}</ol></div></div>`;
    actualizarHojas();
    if($('#saveA'))$('#saveA').onclick=()=>emitir($('#saveA'));
    const boxes=cajas(r),cargo=v?v.cargo:[300,170,170],stage=$('#rstage');
    if(!boxes.length){stage.innerHTML='<p class="empty">Esta ruta no tiene acomodo 3D.</p>';}
    else{const ver=ISO.verify(boxes,cargo),Rj=rejilla(cargo);
      $('#rcargo').innerHTML=`Caja ${cargo.map(x=>fmt.n(x,1)).join('×')} cm · ${Rj.nT} tramos × ${Rj.nC} carriles × ${Rj.nN} niveles · apoyo mín. ${fmt.n(ver.minSup*100)} % · ${ver.over} traslapes · ${boxes.length} cajas · ${boxes.filter(b=>b.fragile).length} frágiles · acomodo ${r.packing?'verificado':'sin resolver'}`;
      const ropt=hid=>({stops:r.stops.length,hidden:hid,dark:P.isDark(),style:PACK,label:'Acomodo de la ruta '+r.id,view:VISTA,cotas:true});
      stage.innerHTML=ISO.render(boxes,cargo,ropt(true));
      const sc=$('#rscrub');sc.max=boxes.length;sc.value=0;
      const marcar=k=>{const svg=stage.querySelector('svg');if(!svg)return;svg.querySelectorAll('.bx').forEach(g=>g.classList.toggle('actual',+g.dataset.k===k-1));
        const b=boxes[k-1];$('#rpick').innerHTML=b?`<b>Caja ${k} de ${boxes.length}</b> · <span class="num">${esc(b.guia)}</span> · <b class="num">${b.ref.txt}</b> · ${fmt.n(b.l)}×${fmt.n(b.w)}×${fmt.n(b.h)} cm${b.fragile?' · <b style="color:var(--warn)">FRÁGIL</b>':''}`:'Caja vacía: pulse «Siguiente».';};
      const prog=k=>{$('#rprog').textContent=`${k} / ${boxes.length} cajas`;sc.value=k;marcar(k);};
      P.ANIM=ISO.loader(stage,boxes.length,prog,()=>{$('#rplay').innerHTML=ico('play');});$('#rplay').innerHTML=ico('pause');P.ANIM.play(0);
      const paso=d=>{P.ANIM.pause();$('#rplay').innerHTML=ico('play');P.ANIM.set(Math.max(0,Math.min(boxes.length,P.ANIM.k+d)));};
      $('#rprev').onclick=()=>paso(-1);$('#rnext').onclick=()=>paso(1);
      $('#rplay').onclick=()=>{if(P.ANIM.playing){P.ANIM.pause();$('#rplay').innerHTML=ico('play');}else{$('#rplay').innerHTML=ico('pause');P.ANIM.play(P.ANIM.k>=boxes.length?0:undefined);}};
      sc.oninput=e=>{P.ANIM.set(+e.target.value);$('#rplay').innerHTML=ico('play');};
      stage.onmouseover=e=>{const g=e.target.closest('.bx');if(g)$('#rpick').textContent=g.querySelector('title').textContent;};
      const hl=(rank,text)=>{const svg=stage.querySelector('svg');if(!svg)return;svg.classList.toggle('dimmed',rank!=null);svg.querySelectorAll('.bx').forEach(g=>g.classList.toggle('hl',rank!=null&&+g.dataset.rank===rank));if(text!=null)$('#rpick').textContent=text;};
      P.girable(stage,$('.vctl'),'carga',()=>VISTA,x=>{VISTA=x;},()=>{stage.innerHTML=ISO.render(boxes,cargo,ropt(false));
        stage.querySelectorAll('.bx').forEach(g=>g.classList.toggle('off',+g.dataset.k>=P.ANIM.k));marcar(P.ANIM.k);const s=$('#rstops [aria-selected="true"]');if(s)hl(+s.dataset.stop);});
      $$('#rstops [data-stop]').forEach(li=>li.onclick=()=>{const on=li.getAttribute('aria-selected')!=='true';$$('#rstops [data-stop]').forEach(x=>{x.removeAttribute('aria-selected');x.style.background='';});
        if(on){li.setAttribute('aria-selected','true');li.style.background='var(--accent-soft)';}P.ANIM.set(boxes.length);hl(on?+li.dataset.stop:null,on?`Parada ${li.dataset.stop} resaltada en el acomodo.`:'');});}
    $$('[data-ps]').forEach(b=>b.onclick=()=>{PACK=b.dataset.ps;P.route();});
    $$('tr[data-r]').forEach(tr=>tr.onclick=e=>{if(e.target.closest('select'))return;location.hash=`#carga?r=${tr.dataset.r}`;});
    $$('[data-o]').forEach(s=>s.onchange=()=>{const id=+s.dataset.o,base=P.opDeRuta(R.find(x=>x.id===id)),nuevo=s.value?+s.value:null;
      if((base?base.id:null)===nuevo)CAMBIOS.delete(id);else CAMBIOS.set(id,nuevo);P.route();});
    $('#hc').onclick=()=>hoja('HC',r,$('#hc'));$('#hd').onclick=()=>hoja('HD',r,$('#hd'));};
})();
