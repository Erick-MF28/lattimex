/* Comercial Planner v2.0 · 02 Optimización: corre el motor local (SENDA5 sin ventanas; SENDA-TW si alguna guía trae
   ventana), guarda la corrida con su folio OPT y muestra rutas, horarios y guías no entregables con sus sugerencias. */
(function(){
  'use strict';
  const {$,$$,esc,fmt,ico,toast,hhmm,toMin,twTxt,rid,van}=P;
  const API=window.LtxApi;
  let SEL=null,SELV=null,SELO=null,ESFUERZO='normal',FLOTA='exact',ORDEN=false;const SALIDAS=new Map();
  /* 2.0.8: hora de salida de las rutas, elegida al seleccionar las unidades; por omisión, el inicio de la jornada. */
  /* 2.0.9: hora de salida de cada unidad (por omisión, el inicio de la jornada); la ruta de esa unidad parte a esa hora. */
  const salidaDe=id=>{const J=P.JORNADA,m=SALIDAS.get(id);return m==null||m<J.depart_min||m>=J.return_min?J.depart_min:m;};
  const rangoSalidas=ids=>{const ms=[...ids].map(salidaDe);if(!ms.length)return hhmm(P.JORNADA.depart_min);const a=Math.min(...ms),b=Math.max(...ms);return a===b?hhmm(a):`${hhmm(a)}–${hhmm(b)}`;};
  const selV=()=>{if(!SELV||[...SELV].some(id=>!P.FLEET.some(v=>v.id===id)))SELV=new Set(P.FLEET.map(v=>v.id));return SELV;};
  const selO=()=>{if(!SELO||[...SELO].some(id=>!P.OPS.some(o=>o.id===id)))SELO=new Set(P.OPS.slice(0,Math.max(1,P.FLEET.length)).map(o=>o.id));return SELO;};
  const capOf=v=>({m3:v.maxvol/1e6,kg:v.kg});
  const demanda=()=>{const G=P.OPE?P.OPE.guides:[];return {m3:G.reduce((a,g)=>a+g.vol,0)/1e6,kg:G.reduce((a,g)=>a+g.kg,0),n:G.length,tw:G.filter(g=>g.tw).length};};
  const pctBar=p=>`<span class="bar ${p>100?'bad':p>85?'warn':'ok'}"><i style="width:${Math.min(100,p)}%"></i></span>`;

  function pickUnits(done){const sel=new Set(selV()),DEM=demanda();
    const sum=()=>{const vs=P.FLEET.filter(v=>sel.has(v.id)),m3=vs.reduce((a,v)=>a+capOf(v).m3,0),kg=vs.reduce((a,v)=>a+v.kg,0),fix=vs.reduce((a,v)=>a+v.insurance/365+v.depreciation/30,0),pv=m3?DEM.m3/m3*100:Infinity,pk=kg?DEM.kg/kg*100:Infinity;
      return `<div class="pick-sum"><div class="kpi"><div class="lbl">Volumen seleccionado</div><div class="v">${fmt.n(m3,1)}<small>m³</small></div>${pctBar(pv)}<div class="s">la operación pide ${fmt.n(DEM.m3,1)} m³ · ocupa ${isFinite(pv)?fmt.n(pv):'—'} %</div></div>
        <div class="kpi"><div class="lbl">Carga seleccionada</div><div class="v">${fmt.n(kg)}<small>kg</small></div>${pctBar(pk)}<div class="s">la operación pide ${fmt.n(DEM.kg)} kg · ocupa ${isFinite(pk)?fmt.n(pk):'—'} %</div></div>
        <div class="kpi"><div class="lbl">Unidades</div><div class="v">${vs.length}<small>de ${P.FLEET.length}</small></div><div class="s">costo fijo ${fmt.mxn(fix)} por día</div></div>
        <div class="kpi"><div class="lbl">Operarios elegidos</div><div class="v">${selO().size}</div><div class="s">${selO().size<vs.length?`<b style="color:var(--warn)">faltan ${vs.length-selO().size}</b>`:'alcanzan'}</div></div></div>
        ${pv>100||pk>100?'<div class="note warn-note">La carga no cabe en las unidades elegidas: quedarán entregas sin asignar.</div>':''}`;};
    const J=P.JORNADA;
    const hr=`type="time" step="300" min="${hhmm(J.depart_min)}" max="${hhmm(J.return_min-5)}"`;
    const d=P.drawer('Unidades para optimizar',`<div class="note" style="margin-bottom:var(--sp-3)">Jornada de los operarios ${hhmm(J.depart_min)}–${hhmm(J.return_min)}. Cada unidad sale a su hora; todas deben volver antes del fin de la jornada y, si no alcanza, se avisa cuánto se pasa cada ruta.</div>
       <div class="row" style="align-items:end;gap:var(--sp-2);margin-bottom:var(--sp-3)">${P.fld('pvS','Misma salida para todas',hr,hhmm(J.depart_min))}<button class="btn sm" type="button" id="pvAll">Aplicar a las elegidas</button></div>
       <div class="row" style="margin-bottom:var(--sp-3);gap:var(--sp-3)">
        <label class="field"><span class="lbl">Uso de flota</span><select id="pvModo"><option value="exact">Todas las elegidas</option><option value="up_to" ${FLOTA==='up_to'?'selected':''}>Hasta las elegidas</option></select></label>
        <label><input id="pvOrden" type="checkbox" ${ORDEN?'checked':''}> Exigir orden de descarga</label></div>
       <div id="psum"></div><ul class="pick-l">${P.FLEET.map(v=>{const c=capOf(v);return `<li><label class="pick-3"><input type="checkbox" data-pv="${v.id}" ${sel.has(v.id)?'checked':''}>
       <span class="pick-t"><b>${esc(v.name)}</b><small class="num">${esc([v.brand,v.model].filter(Boolean).join(' '))}${v.plate?' · placa '+esc(v.plate):''} · caja ${v.cargo.map(x=>fmt.n(x)).join('×')} cm · ${fmt.n(c.m3,1)} m³ · ${fmt.n(v.kg)} kg · ${v.kml} km/L</small></span>
       <span class="pick-hr"><small>Salida</small><input type="time" ${hr} data-ps="${v.id}" value="${hhmm(salidaDe(v.id))}" aria-label="Hora de salida de ${esc(v.name)}"></span></label></li>`;}).join('')}</ul>`,
     `<a class="btn link sm" href="#flota" style="margin-right:auto" data-x>Editar flota</a><button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="pvOk"></button>`,{left:true});
    const upd=()=>{d.q('#psum').innerHTML=sum();d.q('#pvOk').textContent=`Usar ${sel.size} unidad${sel.size===1?'':'es'}`;d.q('#pvOk').disabled=!sel.size;};
    d.w.querySelectorAll('[data-pv]').forEach(c=>c.onchange=()=>{if(c.checked)sel.add(+c.dataset.pv);else sel.delete(+c.dataset.pv);upd();});upd();
    d.q('#pvAll').onclick=()=>{const v=d.q('#pvS').value;d.w.querySelectorAll('[data-ps]').forEach(x=>{if(sel.has(+x.dataset.ps))x.value=v;});};
    d.q('#pvOk').onclick=()=>{const hs=[...d.w.querySelectorAll('[data-ps]')].map(x=>[+x.dataset.ps,toMin(x.value)]);
      const mal=hs.filter(([id,m])=>sel.has(id)&&!(m>=J.depart_min&&m<J.return_min));
      if(mal.length)return toast(`${P.FLEET.find(v=>v.id===mal[0][0])?.name||'La unidad'}: la salida debe quedar dentro de la jornada (${hhmm(J.depart_min)}–${hhmm(J.return_min)})`);
      hs.forEach(([id,m])=>{if(m>=J.depart_min&&m<J.return_min)SALIDAS.set(id,m);});FLOTA=d.q('#pvModo').value;ORDEN=d.q('#pvOrden').checked;SELV=sel;d.close();done();};}
  function pickOps(done){const sel=new Set(selO());
    const sum=()=>{const os=P.OPS.filter(o=>sel.has(o.id)),day=os.reduce((a,o)=>a+o.day,0);
      return `<div class="pick-sum"><div class="kpi"><div class="lbl">Operarios</div><div class="v">${os.length}<small>de ${P.OPS.length}</small></div><div class="s">para ${selV().size} unidades elegidas</div></div>
        <div class="kpi"><div class="lbl">Costo de jornadas</div><div class="v">${fmt.mxn(day)}</div><div class="s">${fmt.mxn(day/8)} por hora en conjunto</div></div></div>
        ${os.length<selV().size?`<div class="note warn-note">Hay ${selV().size} unidades y ${os.length} operarios: las rutas sin operario quedan por asignar en Carga y despacho.</div>`:''}`;};
    const d=P.drawer('Operarios para optimizar',`<div id="psum"></div><ul class="pick-l">${P.OPS.map(o=>`<li><label><input type="checkbox" data-po="${o.id}" ${sel.has(o.id)?'checked':''}>
       <span class="pick-t op-pick">${P.avatar(o,40)}<span><b>${esc(o.name)}</b><small class="num">${esc(o.phone)} · jornada ${fmt.mxn(o.day)}</small></span></span></label></li>`).join('')}</ul>`,
     `<a class="btn link sm" href="#flota?sub=operadores" style="margin-right:auto" data-x>Editar operarios</a><button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="poOk"></button>`,{left:true});
    const upd=()=>{d.q('#psum').innerHTML=sum();d.q('#poOk').textContent=`Usar ${sel.size} operario${sel.size===1?'':'s'}`;};
    d.w.querySelectorAll('[data-po]').forEach(c=>c.onchange=()=>{if(c.checked)sel.add(+c.dataset.po);else sel.delete(+c.dataset.po);upd();});upd();
    d.q('#poOk').onclick=()=>{SELO=sel;d.close();done();};}

  /* Horario de cada parada: el del motor (con ventanas) o, sin ventanas, estimado con la jornada y la velocidad promedio. */
  function horario(r){if(r.horario)return {estimado:false,...r.horario};const J=P.RUN.result.ltx?.jornada||P.JORNADA,legs=P.RUN.result.routes[r.id-1]?.legs_m||[];if(!legs.length)return null;
    const vi=P.RUN.result.routes[r.id-1]?.vehicle_index,sal=(J.vehicle_start_min&&vi!=null?J.vehicle_start_min[vi]:null)??J.route_start_min??J.depart_min;
    let t=sal;
    const paradas=r.servicios.map((sv,k)=>{t+=legs[k]/1000/J.speed_kmh*60;
      const llegada=t;t+=sv??J.service_min;return {llegada_min:llegada,inicio_min:llegada,fin_min:t,ventana:null};});
    const reg=t+(legs[paradas.length]||0)/1000/J.speed_kmh*60;return {estimado:true,salida_min:sal,regreso_min:reg,paradas};}

  async function optimizar(btn){const O=P.OPE,G=O.guides,F=P.FLEET.filter(v=>selV().has(v.id)),OPS=P.OPS.filter(o=>selO().has(o.id));
    if(!F.length)return toast('Elija al menos una unidad');if(G.length<1)return toast('La operación no tiene guías');
    const fuera=G.filter(g=>P.fueraDeMapa(g.lat,g.lng));
    if(P.fueraDeMapa(O.depot.lat,O.depot.lng))return toast(`El centro ${O.depot.name} está fuera del mapa descargado. Amplíe el mapa (implementador mapa) antes de optimizar.`);
    if(fuera.length)return toast(`${fuera.length} guía(s) fuera del mapa descargado: ${fuera.slice(0,4).map(g=>g.id).join(', ')}${fuera.length>4?'…':''}. Corrija sus coordenadas, quítelas o amplíe el mapa (implementador mapa).`);
    const conTW=G.some(g=>g.tw);
    const payload={points:[{lat:O.depot.lat,lng:O.depot.lng},...G.map(g=>({lat:g.lat,lng:g.lng}))],
      fleet:F.map(v=>({cargo_cm:v.cargo,max_weight_kg:v.kg,max_volume_cm3:v.maxvol,doors:v.doors})),fleet_count:F.length,
      packages:G.flatMap((g,i)=>{let k=0;return g.pk.flatMap(p=>Array.from({length:p.qty},()=>({id:`${g.db}#${++k}`,node:i+1,dims_cm:p.dims,weight_kg:p.kg,fragile:p.fragile,stackable:p.stackable,keep_upright:p.upright})));}),
      constraints:{support:true,fragility:G.some(g=>g.pk.some(p=>p.fragile)),lifo:ORDEN},strict_lifo:ORDEN,fleet_mode:FLOTA,
      budget_sec:Math.min(60,Math.max(5,Math.min(15,Math.ceil(G.length/25)))*(ESFUERZO==='mas'?2:1)),
      time_windows:conTW?[null,...G.map(g=>g.tw)]:null,service_min:[null,...G.map(g=>g.service??null)],schedule:{...P.JORNADA,route_start_min:Math.min(...F.map(v=>salidaDe(v.id))),vehicle_start_min:F.map(v=>salidaDe(v.id))}};
    if(FLOTA==='exact'&&F.length>G.length)return toast('Hay más unidades que guías. Elija menos unidades o use Hasta las elegidas.');
    const prog=$('#prog');prog.hidden=false;const paso=(t,p)=>{$('#progB').innerHTML=`<span class="st info">${t}</span><span class="bar ok" style="flex:1;max-width:320px"><i style="width:${p}%"></i></span><span class="muted" style="font-size:12px">${conTW?'Con ventanas de entrega: SENDA-TW':'Sin ventanas: SENDA5'} · acomodo P3L + H4 · ${payload.budget_sec} s de búsqueda</span>`;};
    await P.ocupado(btn,async()=>{paso('Preparando el mapa',5);
      if(!P.CTX.ope){const d=await P.nuevoDoc('OPE',{title:O.name,instance_id:O.id,summary:{guias:G.length}});P.CTX.ope=d.folio;P.DOCS.push(d);}
      const parent=P.CTX.ope,prev=P.kids(parent,'OPT').filter(d=>d.status==='vigente').at(-1);
      const snap=await API.post('/api/network/snap',{points:payload.points});
      const job=await API.post('/api/engine/v1/solve',payload);
      const res=await API.esperarTrabajo(job.id,j=>paso(j.phase==='map'?'Calculando distancias en la red vial':'Ruteo y acomodo 3D',j.phase==='map'?20:Math.min(95,30+(j.stages?.solver?.progress||0)*.65)));
      paso('Guardando la corrida',97);
      let geo={geometries:[]};if(res.routes.length)geo=await API.post('/api/network/paths',{points:res.map_points||snap.snapped_points,routes:res.routes.map(r=>[0,...r.sequence,0 ])});
      const ops=res.routes.map((r,i)=>OPS[i]?OPS[i].id:null);
      res.ltx={node_guides:G.map(g=>g.db),fleet_ids:F.map(v=>v.id),operators:ops,geometry:geo.geometries,fuel_price:P.FUEL_PRICE,fuel_prices:P.PRECIOS,jornada:payload.schedule,service_min:payload.service_min,esfuerzo:ESFUERZO,fleet_mode:FLOTA,strict_lifo:ORDEN};
      const km=res.total_distance_m/1000,costo=res.routes.reduce((a,r,i)=>{const v=F[r.vehicle_index??i]||F[0],k=r.distance_m/1000,op=OPS[i],h=P.horasRuta({horario:r.horario,km:k,servicios:r.sequence.map(c=>payload.service_min[c])},r.legs_m,payload.schedule);
        return a+k/v.kml*P.precioDe(v)+k*v.maintenance+v.insurance/365+v.depreciation/30+(op?op.hour*h:0);},0);
      const {document:opt}=await API.post('/api/planning-runs',{instance_id:O.id,revision:O.revision,name:`${O.name} · ${new Date().toLocaleString((window.I18N?I18N.loc:'es-MX'))}`,result:res,
        opt:{parent,title:O.name,previous:prev?.folio??null,
        summary:{rutas:res.routes.length,km:Math.round(km*10)/10,costo:Math.round(costo*100)/100,entregas:res.cobertura.verificadas,no_entregables:res.cobertura.pendientes,estado:res.estado_despacho,
          unidades:F.length,operarios:OPS.length,ventanas:G.filter(g=>g.tw).length,nucleo:res.metrics?.nucleo,motor:res.engine?.name||res.engine?.version}}});
      P.audit('optimizar','corrida',opt.folio,`${res.routes.length} rutas · ${fmt.km(km)} km · núcleo ${res.metrics?.nucleo}`);
      P.aviso({ch:'app',sev:res.despachable?'ok':'alerta',title:res.despachable?'Optimización terminada':'Revisar antes de despachar',body:`${opt.folio} · ${res.routes.length} rutas · ${fmt.km(km)} km`,folio:opt.folio});
      if((res.sin_asignar||[]).length)P.aviso({ch:'app',sev:'alerta',title:`${res.sin_asignar.length} guía(s) no entregable(s)`,body:'Revise el motivo de cada guía pendiente.',folio:opt.folio});
      await P.recargar();prog.hidden=true;SEL=null;P.route();toast(`Corrida guardada · ${opt.folio}`);},()=>{prog.hidden=true;});}

  /* Las guías no entregables pasan a una operación nueva (siguiente día u operación) y salen de ésta. */
  async function pasarASiguiente(btn){const O=P.OPE,sin=P.RUN.sin,dbs=new Set(sin.map(x=>(P.RUN.result.ltx.node_guides||[])[x.node-1]));
    const mover=O.guides.filter(g=>dbs.has(g.db));if(!mover.length)return toast('Esas guías ya no están en la operación');
    if(mover.length===O.guides.length)return toast('Son todas las guías de la operación: no hay nada que separar');
    if(!confirm(`¿Pasar ${mover.length} guía(s) a una operación nueva para el siguiente día y quitarlas de «${O.name}»?`))return;
    await P.ocupado(btn,async()=>{const ope=await API.post(`/api/instances/${O.id}/pendientes`,{revision:O.revision,guide_ids:mover.map(g=>g.db)});
      P.audit('mover','guia',ope.folio,`${mover.length} guías no entregables de ${P.CTX.ope}`);
      P.aviso({ch:'app',sev:'info',title:`${mover.length} guía(s) pasan a la siguiente operación`,body:`${ope.folio} · ${ope.title}`,folio:ope.folio});
      await API.put('/api/planning-state',{active_instance_id:O.id});await P.recargar();P.route();toast(`Guías movidas a ${ope.folio}`);});}

  P.VIEWS.optimizacion=function(){const O=P.OPE;
    if(!O){$('#page').innerHTML=P.ctxLine('opt')+P.vacio('Primero cree una operación','Las guías del día se cargan en Guías (CSV o una por una).',`<a class="btn primary" href="#guias">Ir a Guías</a>`);return;}
    if(!P.FLEET.length){$('#page').innerHTML=P.ctxLine('opt')+P.vacio('Primero dé de alta su flota','El motor necesita las medidas de la caja y la carga máxima de cada unidad.',`<a class="btn primary" href="#flota">Ir a Flota</a>`);return;}
    const RUN=P.RUN,cur=P.isCur(),DEM=demanda(),R=RUN?RUN.routes:[];
    const stats=RUN?`<span class="ctx-s num">${fmt.km(R.reduce((a,r)=>a+r.km,0))} km · ${fmt.mxn(R.reduce((a,r)=>a+r.total,0))} · ${R.length} rutas · ${fmt.n(R.reduce((a,r)=>a+r.stops.length,0))} entregas${RUN.sin.length?` · <b style="color:var(--bad)">${RUN.sin.length} no entregables</b>`:''}</span><span class="ctx-s muted">${fmt.fecha(RUN.doc.ts)} · ${esc(RUN.result.metrics?.nucleo||'')}</span>`
      :`<span class="ctx-s num">${DEM.n} guías · ${fmt.n(DEM.m3,1)} m³ · ${fmt.n(DEM.kg)} kg${DEM.tw?` · ${DEM.tw} con ventana`:''}</span>`;
    $('#page').innerHTML=P.ctxLine('opt',stats)+`<div id="prog" hidden class="card" style="margin-bottom:var(--sp-3)"><div class="card-b row" id="progB"></div></div>
     <div class="opt-g"><div class="opt-l"><div class="map" id="map"></div>
      <div class="opt-ctl">
       <div class="field" style="flex:1;min-width:200px"><label class="lbl" for="opSel">Operación</label><select id="opSel">${P.D.instances.map(i=>`<option value="${i.id}" ${i.id===O.id?'selected':''}>${esc(P.docOPE(i.id)?.folio||'')} · ${esc(i.name)} (${i.guide_count})</option>`).join('')}</select></div>
       <button class="btn pick" id="pickV" type="button"><span class="pk-l">Unidades · salida</span><b>${selV().size} de ${P.FLEET.length} · ${rangoSalidas(selV())}</b></button>
       <button class="btn pick" id="pickO" type="button"><span class="pk-l">Operarios</span><b>${selO().size} de ${P.OPS.length}</b></button>
       <div class="field" style="width:150px"><label class="lbl" for="esf">Búsqueda</label><select id="esf"><option value="normal">Normal</option><option value="mas" ${ESFUERZO==='mas'?'selected':''}>Más tiempo (×2)</option></select></div>
       <button class="btn primary" id="go" style="height:44px;padding:0 var(--sp-5)">${ico('play')} Optimizar</button></div></div>
      <div class="card" style="display:flex;flex-direction:column;min-height:0"><div id="side" style="flex:1;overflow:auto"></div></div></div>`;
    $('#pickV').onclick=()=>pickUnits(()=>P.route());$('#pickO').onclick=()=>pickOps(()=>P.route());$('#esf').onchange=e=>{ESFUERZO=e.target.value;};
    $('#opSel').onchange=async e=>{await API.put('/api/planning-state',{active_instance_id:+e.target.value});await P.recargar();P.route();};
    $('#go').onclick=()=>optimizar($('#go'));
    if(!RUN){const m=P.baseMap($('#map'));P.cobertura(m);P.guiasEnMapa(m,O.guides,O.guides.map((g,i)=>P.fueraDeMapa(g.lat,g.lng)?i:-1).filter(i=>i>=0));
      const nf=O.guides.filter(g=>P.fueraDeMapa(g.lat,g.lng)).length;
      $('#side').innerHTML=`<div class="card-h"><h2>Sin corrida</h2></div><div class="card-b"><p class="muted">Elija unidades y operarios y pulse <b>Optimizar</b>. ${DEM.tw?`Hay ${DEM.tw} guías con ventana de entrega: el motor usará SENDA-TW y avisará si alguna no se puede entregar con la flota elegida.`:'Sin ventanas de entrega, el motor usa SENDA5.'}</p>
        ${nf?`<div class="note warn-note"><b>${nf} guía(s) fuera del mapa descargado</b> (en rojo). El recuadro punteado es el área con calles: corrija las coordenadas o amplíe el mapa con <code>implementador mapa</code>.</div>`:''}
        <div class="legend"><span><i style="background:var(--accent)"></i>con ventana</span><span><i style="background:#7A8193"></i>sin ventana</span><span><i style="background:var(--bad)"></i>fuera del mapa</span></div></div>`;return;}
    const mp=P.makeMap($('#map'),R);P.cobertura(mp.m);const sinIdx=RUN.sin.map(x=>P.OPE.guides.findIndex(g=>g.db===(RUN.result.ltx?.node_guides||[])[x.node-1])).filter(i=>i>=0);
    if(sinIdx.length)sinIdx.forEach(i=>{const g=P.OPE.guides[i];L.circleMarker([g.lat,g.lng],{radius:6,color:'#fff',weight:2,fillColor:getComputedStyle(document.documentElement).getPropertyValue('--bad'),fillOpacity:1}).bindTooltip(`No entregable · ${esc(g.id)}`).addTo(mp.m);});
    const sinCard=()=>RUN.sin.length?`<div class="card-b"><div class="note bad-note"><b>${RUN.sin.length} guía(s) pendientes de asignación</b>
       <ul class="sin-l">${RUN.sin.slice(0,12).map(x=>{const g=P.OPE.guides.find(gg=>gg.db===(RUN.result.ltx?.node_guides||[])[x.node-1]);return `<li><b class="num">${esc(g?g.id:'#'+x.node)}</b>${x.ventana?` <span class="st info tw">${hhmm(x.ventana[0])}–${hhmm(x.ventana[1])}</span>`:''}<br><span class="muted">${esc(x.motivo)}</span></li>`;}).join('')}${RUN.sin.length>12?`<li class="muted">y ${RUN.sin.length-12} más…</li>`:''}</ul>
       <div class="lbl" style="margin:8px 0 4px">Sugerencias</div><div class="row">${cur?`<button class="btn sm" id="sugV">${ico('plus')} Agregar una unidad y volver a optimizar</button><button class="btn sm" id="sugN">Dejarlas para la siguiente operación</button>`:'<span class="muted">Corrida reemplazada.</span>'}</div></div></div>`:'';
    const cob=RUN.result.cobertura;
    const estado=({'listo':'Plan verificado','parcial':'Plan parcial','sin-rutas':'Sin rutas','requiere-revision':'Revisar antes de despachar'})[RUN.result.estado_despacho];
    const resumen=cob&&estado?`<div class="card-b"><div class="note ${RUN.result.despachable?'':'warn-note'}" role="status"><b>${estado}</b><br><span class="num">${cob.asignadas} / ${cob.recibidas}</span> asignadas · <span class="num">${cob.verificadas}</span> verificadas · <span class="num">${cob.pendientes}</span> pendientes</div></div>`:'';
    const list=()=>{$('#side').innerHTML=`<div class="card-h"><h2>Rutas</h2><span class="sp"></span><span class="muted" style="font-size:12px">Elija una para ver el detalle</span></div>${resumen}${sinCard()}<ul class="list">${R.map(r=>{const op=P.opDeRuta(r);return `<li class="ritem" tabindex="0" data-r="${r.id}">
       ${rid(r.id)}<span class="t"><b>${esc(r.vehicle?r.vehicle.name:'—')}</b> · ${esc(op?op.name:'sin operario')}</span><span class="m">${fmt.mxn(r.total)}</span>
       <span class="s"><span class="num">${r.stops.length} entregas</span><span class="num">${fmt.km(r.km)} km</span><span class="bar ${r.volume_pct>85?'warn':''}" title="Ocupación ${r.volume_pct}%"><i style="width:${Math.min(100,r.volume_pct)}%"></i></span><span class="num">${r.volume_pct}%</span>${r.packing?(r.acceso?.factible===false?'<span class="st warn">Revisar descarga</span>':''):'<span class="st bad">acomodo</span>'}</span></li>`;}).join('')}</ul>
       ${RUN.adv.filter(a=>a.codigo!=='guias-no-entregables').map(a=>`<div class="card-b"><div class="note ${a.codigo==='jornada-excedida'?'bad-note':'warn-note'}">${a.codigo==='jornada-excedida'?'<b>Horas extra</b> · ':''}${esc(a.mensaje)}</div></div>`).join('')}`;
      $$('#side [data-r]').forEach(li=>{const f=()=>{SEL=+li.dataset.r;detail();};li.onclick=f;li.onkeydown=e=>{if(e.key==='Enter')f();};});
      if($('#sugV'))$('#sugV').onclick=()=>pickUnits(()=>{P.route();toast('Unidades actualizadas: pulse Optimizar');});if($('#sugN'))$('#sugN').onclick=()=>pasarASiguiente($('#sugN'));mp.focus(null);};
    const detail=()=>{const r=R.find(x=>x.id===SEL);if(!r){SEL=null;return list();}mp.focus(r.id);const op=P.opDeRuta(r),h=horario(r);
      const occ=(l,p)=>`<div class="kpi occ"><div class="lbl">${l}</div><div class="v">${fmt.n(p,1)}<small>%</small></div><span class="bar ${p>85?'warn':''}"><i style="width:${Math.min(100,p)}%"></i></span></div>`;
      $('#side').innerHTML=`<div class="card-h"><button class="btn sm" id="bk">${ico('back')} Rutas</button><span class="sp"></span>${rid(r.id)}</div>
       <div class="card-b" style="display:flex;flex-direction:column;gap:var(--sp-3)">
        <div class="row" style="align-items:center;gap:10px">${op?P.avatar(op,44):''}<div><div class="lbl">Unidad y operario</div><b>${P.unidad(r.vehicle)} · ${esc(op?op.name:'sin operario')}</b></div></div>
        ${r.acceso?`<div class="note ${r.acceso.factible?'':'warn-note'}">Movimientos máximos por parada · <b>${r.acceso.movimientos_max}</b></div>`:''}
        <div class="kpis kpis2">${[['Entregas',r.stops.length],['Recorrido',fmt.km(r.km)+' km'],['Tiempo en ruta',fmt.n(r.horas,1)+' h'],['Costo',fmt.mxn(r.total)]].map(([l,v])=>`<div class="kpi"><div class="lbl">${l}</div><div class="v">${v}</div></div>`).join('')}${occ('Ocupación · volumen',r.volume_pct)}${occ('Ocupación · peso',r.weight_pct)}</div>
        ${h?`<div class="row" style="gap:var(--sp-4)"><span><span class="lbl">Salida</span><div class="num">${hhmm(h.salida_min)}</div></span><span><span class="lbl">Regreso${h.estimado?' estimado':''}</span><div class="num">${hhmm(h.regreso_min)}</div></span></div>`:''}
        ${h&&h.espera_evitable_min>=5?`<div class="note">Puede salir a las <b class="num">${hhmm(h.salida_sugerida_min)}</b> y regresar a la misma hora: evita <b class="num">${fmt.n(h.espera_evitable_min)}</b> min de espera.</div>`:''}
        <div><div class="lbl" style="margin-bottom:6px">Costo</div>${[['combustible',`Combustible · ${fmt.n(r.fuel_l,1)} L de ${r.vehicle?P.COMB[r.vehicle.fuel]:''}`],['mantenimiento','Mantenimiento'],['seguro','Seguro'],['amortizacion','Amortización'],['operador',`Operario · ${fmt.n(r.horas,1)} h × ${fmt.mxn(op?op.hour:0)}`]].map(([k,l])=>`<div style="display:flex;justify-content:space-between;font-size:13px;padding:3px 0;border-bottom:1px solid var(--line)"><span>${l}</span><span class="num">${fmt.mxn(r.cost[k])}</span></div>`).join('')}</div>
        <div><div class="lbl" style="margin-bottom:6px">Secuencia${h?(h.estimado?' · hora estimada (jornada y velocidad promedio)':' · hora de llegada'):''}</div><ol class="list" style="max-height:300px;overflow:auto;border:1px solid var(--line);border-radius:10px">${r.stops.map((i,k)=>{const g=P.OPE.guides[i],p=h&&h.paradas[k];
          return `<li style="display:grid;grid-template-columns:30px 48px 1fr auto;gap:8px;padding:6px 10px;font-size:13px;align-items:center"><span class="num muted">${k+1}</span><span class="num">${p?hhmm(p.llegada_min):''}</span><span><b class="num">${esc(g.id)}</b> <span class="muted">${esc(g.addr)}</span>${p&&p.espera_min>0.5?` <span class="muted">· espera ${fmt.n(p.espera_min)} min</span>`:''}</span><span>${g.tw?`<span class="st info tw">${twTxt(g)}</span>`:''}</span></li>`;}).join('')}</ol></div>
        <a class="btn primary" href="#carga?r=${r.id}">Acomodo, hojas y asignación →</a></div>`;
      $('#bk').onclick=()=>{SEL=null;list();};};
    SEL&&R.some(r=>r.id===SEL)?detail():list();
    if(!cur){$('#go').disabled=true;$('#go').title='Corrida reemplazada: vea la vigente para volver a optimizar';}};
})();
