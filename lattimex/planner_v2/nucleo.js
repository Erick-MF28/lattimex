/* Comercial Planner v2.0 · núcleo de la interfaz: armazón, estado, folios, buscador, mapa y piezas comunes.
   Viene del prototipo del rediseño (planner/prototipos/app.js), ahora con datos reales del servidor local. */
window.P=(function(){
  'use strict';
  const P={VIEWS:{}};
  const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
  const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  /* SQLite guarda CURRENT_TIMESTAMP en UTC sin zona («2026-11-24 18:14:00»): se marca como UTC para mostrar la hora local. */
  const UTC=t=>typeof t==='string'&&/^\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(t)?new Date(t.replace(' ','T')+'Z'):new Date(t);
  const fmt={km:v=>(+v).toLocaleString((window.I18N?I18N.loc:'es-MX'),{maximumFractionDigits:1}),mxn:v=>'$'+(+v).toLocaleString((window.I18N?I18N.loc:'es-MX'),{minimumFractionDigits:2,maximumFractionDigits:2}),
    n:(v,d=0)=>(+v).toLocaleString((window.I18N?I18N.loc:'es-MX'),{maximumFractionDigits:d}),
    fecha:t=>t?UTC(t).toLocaleString((window.I18N?I18N.loc:'es-MX'),{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit',hour12:false}):'—',
    hora:t=>UTC(t).toLocaleTimeString((window.I18N?I18N.loc:'es-MX'),{hour:'2-digit',minute:'2-digit',hour12:false})};
  const hhmm=m=>{m=Math.round(+m);return `${String(Math.floor(m/60)).padStart(2,'0')}:${String(m%60).padStart(2,'0')}`;};
  const toMin=t=>{const [h,m]=String(t).split(':').map(Number);return h*60+(m||0);};
  const twTxt=g=>g&&g.tw?`${hhmm(g.tw[0])}–${hhmm(g.tw[1])}`:'';
  const ICON={bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 21h4"/>',play:'<path d="M7 4l13 8-13 8z"/>',pause:'<path d="M7 5h3v14H7zM14 5h3v14h-3z"/>',plus:'<path d="M12 5v14M5 12h14"/>',
    upload:'<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 20h16"/>',print:'<path d="M6 9V3h12v6M6 18H3v-8h18v8h-3M7 14h10v7H7z"/>',down:'<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
    back:'<path d="M15 5l-7 7 7 7"/>',search:'<path d="M10 17a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM21 21l-6-6"/>',moon:'<path d="M20 14A8 8 0 1 1 10 4a6 6 0 0 0 10 10z"/>',
    chev:'<path d="M6 9l6 6 6-6"/>',rot:'<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4h-4"/>',phone:'<path d="M5 3h4l2 5-3 2a12 12 0 0 0 6 6l2-3 5 2v4a2 2 0 0 1-2 2A18 18 0 0 1 3 5a2 2 0 0 1 2-2z"/>',
    clock:'<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',trash:'<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',dice:'<rect x="4" y="4" width="16" height="16" rx="3"/><circle cx="9" cy="9" r="1.2"/><circle cx="15" cy="15" r="1.2"/><circle cx="15" cy="9" r="1.2"/><circle cx="9" cy="15" r="1.2"/>'};
  const ico=n=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">${ICON[n]}</svg>`;
  const WA='<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.8-1.4.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.3 2.2 2.2 0 0 0 .2-1.3c-.1-.1-.2-.2-.4-.3z"/></svg>';
  const cssv=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const rc=i=>cssv('--route-'+(((i-1)%10)+1)),ri=i=>cssv('--ri-'+(((i-1)%10)+1));
  const rid=i=>`<span class="rid" style="background:${rc(i)};color:${ri(i)}">R-${String(i).padStart(2,'0')}</span>`;
  const van=n=>'VAN-'+String(n).padStart(2,'0');
  const toast=m=>{const t=document.createElement('div');t.className='toast';t.setAttribute('role','status');t.textContent=m;document.body.append(t);setTimeout(()=>t.remove(),3800);};
  const DOORS={rear:'Trasera',left:'Lateral izquierda',right:'Lateral derecha'};
  const isDark=()=>document.documentElement.dataset.theme==='dark';
  const waLink=(o,txt)=>`https://wa.me/52${String(o.phone).replace(/\D/g,'').slice(-10)}?text=${encodeURIComponent((t=>window.I18N?I18N.tr(t):t)(txt||`Hola ${o.name}, `))}`;
  /* Foto del operario (la carga el implementador); sin foto, sus iniciales. */
  const avatar=(o,size=40)=>{const ini=String(o.name||'?').split(/\s+/).filter(Boolean).slice(0,2).map(x=>x[0]).join('').toUpperCase();
    return o.photo?`<img class="foto" src="${o.photo}" width="${size}" height="${size}" alt="Foto de ${esc(o.name)}" loading="lazy">`
      :`<span class="foto ini" style="width:${size}px;height:${size}px;font-size:${Math.round(size*.38)}px" role="img" aria-label="${esc(o.name)}">${esc(ini)}</span>`;};
  const unidad=v=>v?`<b class="unidad">${esc(v.name)}</b>`:'—';
  Object.assign(P,{$,$$,esc,fmt,hhmm,toMin,twTxt,ico,WA,rc,ri,rid,van,toast,DOORS,isDark,waLink,avatar,unidad});
  P.COMB={regular:'Gasolina regular (87)',premium:'Gasolina premium (91)',diesel:'Diésel'};

  /* ---------------------------------------------------------------- estado: servidor → estructuras de las vistas */
  P.D=null;P.CTX={};
  const FIG=v=>{const t=`${v.brand} ${v.model} ${v.name}`.toLowerCase();if(/master|sprinter|crafter|ducato|boxer|transit/.test(t))return 'master';
    if(/urvan|nv350|hiace|van|h350|h-1/.test(t))return 'urvan';if(/partner|doblo|dobl[oó]|berlingo|kangoo|rifter|caddy|fiorino|tornado|saveiro/.test(t))return 'partner';
    const vol=v.cargo_length_cm*v.cargo_width_cm*v.cargo_height_cm/1e6;return vol>11?'master':vol>5?'urvan':'partner';};
  function derivar(){const D=P.D;
    P.FLEET=D.vehicles.map((v,i)=>({id:v.id,n:i+1,name:v.name,plate:v.plate,brand:v.brand,model:v.model,year:v.model_year,kml:+v.km_per_liter,
      cargo:[+v.cargo_length_cm,+v.cargo_width_cm,+v.cargo_height_cm],maxvol:+v.max_volume_cm3,kg:+v.max_weight_kg,
      util:Math.round(100*v.max_volume_cm3/(v.cargo_length_cm*v.cargo_width_cm*v.cargo_height_cm)),doors:String(v.doors||'rear').split(',').filter(Boolean),
      insurance:+v.insurance_annual_mxn,depreciation:+v.depreciation_monthly_mxn,maintenance:+v.maintenance_per_km_mxn,fig:FIG(v),fuel:v.fuel_type||'regular',
      img:v.image_file?`/api/catalog/vehicles/${v.id}/imagen?f=${encodeURIComponent(v.image_file)}`:null,m3d:v.model_file?`/api/catalog/vehicles/${v.id}/modelo3d?f=${encodeURIComponent(v.model_file)}`:null,raw:v}));
    P.OPS=D.operators.map(o=>({id:o.id,name:o.name,phone:o.phone,day:+o.cost_per_day_mxn,hour:+o.cost_per_hour_mxn||(+o.cost_per_day_mxn/8),emergency:o.emergency_phone||'',nss:o.nss||'',blood:o.blood_type||'',
      photo:o.photo_file?`/api/catalog/operators/${o.id}/foto?f=${encodeURIComponent(o.photo_file)}`:null,raw:o}));
    const I=D.instance;
    P.OPE=I?{id:I.id,revision:I.revision,name:I.name,depot:{lat:+I.depot_lat,lng:+I.depot_lng,name:I.depot_name||'CEDIS',addr:I.depot_address||''},created:I.created_at,
      guides:(I.guides||[]).map(g=>({db:g.id,id:g.folio||g.tracking_code,ref:g.tracking_code||'',name:g.recipient_name,phone:g.phone,addr:g.address,lat:+g.lat,lng:+g.lng,
        dims:[+g.length_cm||0,+g.width_cm||0,+g.height_cm||0],vol:+g.volume_cm3,kg:+g.weight_kg,fragile:!!g.fragile,stackable:!!g.stackable,upright:!!g.keep_upright,
        tw:g.tw_start_min!=null&&g.tw_end_min!=null?[+g.tw_start_min,+g.tw_end_min]:null,service:g.service_min,notes:g.notes,
        pk:(g.packages||[]).map(p=>({desc:p.description||'',dims:[+p.length_cm,+p.width_cm,+p.height_cm],kg:+p.weight_kg||0,qty:+p.quantity||1,fragile:!!p.fragile,stackable:p.stackable!==false,upright:!!p.keep_upright})),raw:g}))}:null;
    if(P.OPE)P.OPE.guides.forEach(g=>{if(!g.pk.length)g.pk=[{desc:'',dims:g.dims,kg:g.kg,qty:1,fragile:g.fragile,stackable:g.stackable,upright:g.upright}];g.npk=g.pk.reduce((a,p)=>a+p.qty,0);});
    P.CEDIS=(D.cedis||[]).filter(c=>c.active);P.COBERTURA=D.runtime&&D.runtime.map&&D.runtime.map.bbox||null;
    P.DOCS=D.registro.docs;P.FILES=D.registro.files;P.NOTES=D.registro.notes;P.AUDIT=D.registro.audit;P.ASIG=D.registro.assignments;
    P.USER=D.user;P.puede=(...roles)=>roles.includes(P.USER.role)||P.USER.role==='implementador';
    P.FUEL_PRICE=+(D.fuel.effective_price||D.fuel.manual_price||24.5);P.PRECIOS=D.fuel.prices||{regular:P.FUEL_PRICE};P.JORNADA=D.jornada;}
  P.precioDe=v=>+(P.PRECIOS[v&&v.fuel||'regular']||P.FUEL_PRICE);
  P.docOPE=instId=>P.DOCS.find(d=>d.type==='OPE'&&d.instance_id===instId);
  P.kids=(folio,type)=>P.DOCS.filter(d=>d.parent===folio&&d.type===type);
  P.vigente=(folio,type)=>{const k=P.kids(folio,type);return k.filter(d=>d.status==='vigente').slice(-1)[0]||k.slice(-1)[0]||null;};
  P.doc=f=>P.DOCS.find(d=>d.folio===f);

  /* Corrida (OPT) → rutas para las vistas. node_guides guarda la guía (id de base) de cada nodo. */
  P.RUN=null;
  async function cargarCorrida(optDoc){P.RUN=null;if(!optDoc||!optDoc.run_id)return;
    let run;try{run=await window.LtxApi.corrida(optDoc.run_id);}catch(e){return;}
    const R=run.result||{},L=R.ltx||{},G=P.OPE?P.OPE.guides:[],byDb=new Map(G.map((g,i)=>[g.db,i]));
    const routes=(R.routes||[]).map((r,i)=>{const vid=(L.fleet_ids||[])[r.vehicle_index??i],v=P.FLEET.find(x=>x.id===vid)||P.FLEET[r.vehicle_index??i]||null;
      const stops=(r.sequence||[]).map(n=>byDb.get((L.node_guides||[])[n-1])).filter(x=>x!=null);
      const servicios=(r.sequence||[]).map(n=>L.service_min?L.service_min[n]:G[byDb.get((L.node_guides||[])[n-1])]?.service);
      const km=(r.distance_m||0)/1000,kg=stops.reduce((a,s)=>a+(G[s].kg||0),0);
      return {id:i+1,vehicle:v,vehicle_index:r.vehicle_index??i,stops,servicios,km,placements:r.placements||[],utilization:r.utilization||0,volume_pct:Math.round(1000*(r.utilization||0))/10,
        weight_pct:v?Math.round(1000*kg/v.kg)/10:0,kg,geometry:(L.geometry||[])[i]||null,horario:r.horario||null,lifo:r.lifo_respetado!==false,packing:r.packing_feasible!==false,acceso:r.acceso};});
    P.RUN={doc:optDoc,run,result:R,routes,sin:R.sin_asignar||[],sug:R.sugerencias||[],adv:R.advertencias||[],ops:L.operators||[]};
    costear();}
  /* Horas en ruta: las del motor (con ventanas) o, sin ventanas, manejo a la velocidad de la jornada más el servicio por parada. */
  P.horasRuta=(r,legs,J=P.JORNADA)=>{if(r.horario)return Math.max(0,(r.horario.regreso_min-r.horario.salida_min)/60);
    const km=legs&&legs.length?legs.reduce((a,b)=>a+b,0)/1000:r.km;
    const sv=r.servicios.reduce((a,x)=>a+(x??J.service_min),0);
    return km/J.speed_kmh+sv/60;};
  function costear(){if(!P.RUN)return;const precios=P.RUN.result.ltx?.fuel_prices||null;
    P.RUN.routes.forEach(r=>{const v=r.vehicle||{kml:1,maintenance:0,insurance:0,depreciation:0,fuel:'regular'};const op=P.opDeRuta(r);
      const price=precios?(precios[v.fuel]||P.precioDe(v)):P.precioDe(v);
      r.horas=P.horasRuta(r,P.RUN.result.routes[r.id-1]?.legs_m,P.RUN.result.ltx?.jornada||P.JORNADA);
      const fuel_l=r.km/(v.kml||1);r.fuel_l=fuel_l;r.cost={combustible:fuel_l*price,mantenimiento:r.km*v.maintenance,seguro:v.insurance/365,amortizacion:v.depreciation/30,operador:op?op.hour*r.horas:0};
      r.total=Object.values(r.cost).reduce((a,b)=>a+b,0);});}
  /* Asignación vigente (A) de la corrida; sin A, el operario propuesto al optimizar. */
  P.asigVigente=()=>P.RUN&&P.vigente(P.RUN.doc.folio,'A');
  P.opDeRuta=r=>{const a=P.asigVigente();if(a){const row=P.ASIG.find(x=>x.folio===a.folio&&x.route_no===r.id);if(row)return P.OPS.find(o=>o.id===row.operator_id)||null;}
    const id=(P.RUN?.ops||[])[r.id-1];return P.OPS.find(o=>o.id===id)||null;};

  P.ctxReset=()=>{const ope=P.OPE&&P.docOPE(P.OPE.id),opt=ope&&P.vigente(ope.folio,'OPT'),a=opt&&P.vigente(opt.folio,'A');P.CTX={ope:ope?.folio||null,opt:opt?.folio||null,a:a?.folio||null};};
  P.isCur=()=>{const d=P.doc(P.CTX.opt);return !d||d.status==='vigente';};
  P.recargar=async(keepCtx)=>{P.D=await window.LtxApi.cargar();derivar();if(!keepCtx)P.ctxReset();
    await cargarCorrida(P.doc(P.CTX.opt));updBadge();};
  /* Abre otra operación (instancia) o una OPT concreta y deja el contexto listo. */
  P.abrirFolio=async f=>{const d=P.doc(f);if(!d)return false;let ope=d,opt=null,a=null;
    if(d.type==='OPT'){opt=d;ope=P.doc(d.parent);}else if(d.type==='A'){a=d;opt=P.doc(d.parent);ope=opt&&P.doc(opt.parent);}
    else if(d.type!=='OPE')return false;
    if(ope&&ope.instance_id&&(!P.OPE||P.OPE.id!==ope.instance_id)){await window.LtxApi.put('/api/planning-state',{active_instance_id:ope.instance_id});await P.recargar(true);}
    opt=opt||(ope&&P.vigente(ope.folio,'OPT'));a=a||(opt&&P.vigente(opt.folio,'A'));P.CTX={ope:ope?.folio||null,opt:opt?.folio||null,a:a?.folio||null};
    await cargarCorrida(opt);return true;};

  /* ---------------------------------------------------------------- folios, bitácora y avisos (en el servidor) */
  P.audit=(action,entity,folio,detail='')=>window.LtxApi.post('/api/registro/bitacora',{action,entity,folio,detail}).catch(()=>{});
  P.nuevoDoc=(type,o={})=>window.LtxApi.post('/api/registro/documentos',Object.assign({type},o));
  P.aviso=n=>window.LtxApi.post('/api/registro/avisos',n).catch(()=>{});

  /* ---------------------------------------------------------------- armazón */
  const MODICON={panel:'<rect x="3" y="3" width="8" height="10" rx="1.5"/><rect x="13" y="3" width="8" height="6" rx="1.5"/><rect x="13" y="11" width="8" height="10" rx="1.5"/><rect x="3" y="15" width="8" height="6" rx="1.5"/>',
    guias:'<path d="M8 4h8v3H8z"/><path d="M8 5.5H5v15h14v-15h-3"/><path d="M8.5 12h7M8.5 16h5"/>',optimizacion:'<circle cx="6" cy="18" r="2"/><circle cx="18" cy="6" r="2"/><path d="M8 18h6a3 3 0 0 0 0-6h-4a3 3 0 0 1 0-6h6"/>',
    carga:'<path d="M3 8l9-4 9 4-9 4z"/><path d="M3 8v8l9 4 9-4V8"/><path d="M12 12v8"/>',historial:'<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4v3.5h3.5"/><path d="M12 8v4l3 2"/>',
    flota:'<path d="M2 7h11v9H2z"/><path d="M13 10h4.5l3.5 3.5V16h-8"/><circle cx="6" cy="17.5" r="2"/><circle cx="17" cy="17.5" r="2"/>'};
  P.TABS=[['panel','00','Panel general'],['guias','01','Guías'],['optimizacion','02','Optimización'],['carga','03','Carga y despacho'],['historial','04','Historial']];
  P.TAB_FLOTA=['flota','CFG','Flota'];
  const navA=([k,n,l])=>`<a href="#${k}" data-k="${k}" aria-label="${n} ${l}"><span class="ic"><svg viewBox="0 0 24 24" aria-hidden="true">${MODICON[k]}</svg></span><span class="tx"><b>${n}</b>${l}</span></a>`;
  P.montar=()=>{const D=P.D;
    document.body.innerHTML=`<div class="app">
     <div class="side-slot"><aside class="side" aria-label="Menú del Planner">
      <a class="brand" href="#panel" aria-label="LATTIMEX Comercial Planner"><img class="logo-mark" src="marca/lattimex-simbolo-inverso.svg" alt=""><img class="logo-full" src="marca/lattimex-logo-horizontal-inverso.svg" alt="LATTIMEX"><small>COMERCIAL PLANNER 2.0</small></a>
      <nav aria-label="Módulos">${P.TABS.map(navA).join('')}</nav>
      <nav class="nav-cfg" aria-label="Configuración">${navA(P.TAB_FLOTA)}</nav>
      <div class="foot"><i title="Motor local en línea"></i><span class="tx">Motor ${esc(D.runtime.engine.replace('lattimex-engine-',''))}<br>Mapa ${esc(D.runtime.map?.name||'—')}<br>Base local · SQLite</span></div></aside></div>
     <div class="body"><header class="top"><span class="crumb" id="crumb"></span><span class="sp"></span>
       <form class="goto" id="goto" role="search"><span class="mag">${ico('search')}</span><input id="gotoIn" type="search" aria-label="Buscar" autocomplete="off" role="combobox" aria-expanded="false" aria-controls="gotoL"><ul class="goto-l" id="gotoL" role="listbox" hidden></ul></form>
       <button class="icon-btn" id="bell" aria-label="Avisos y alertas">${ico('bell')}<span class="badge" id="badge">0</span></button>
       <button class="icon-btn" id="theme" aria-label="Tema claro u oscuro" title="Tema">${ico('moon')}</button>
       <div class="user"><span class="av">${esc(P.USER.name.split(/\s+/).map(x=>x[0]).join('').slice(0,2).toUpperCase())}</span><span>${esc(P.USER.name)}<small>${esc(P.USER.role_txt)}</small></span>
        ${window.I18N?I18N.boton():''}<button class="btn link sm" id="pwd" type="button">Contraseña</button><button class="btn link sm" id="salir" type="button">Salir</button></div></header>
      <main class="main" id="main"><div class="page" id="page"></div></main></div></div>`;
    $('#bell').onclick=()=>{location.hash='#historial?sub=avisos';};
    $('#theme').onclick=()=>{const r=document.documentElement;r.dataset.theme=r.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('ltx_theme',r.dataset.theme);}catch(e){}P.route();};
    $('#salir').onclick=async()=>{await window.LtxApi.post('/api/auth/logout',{});location.hash='';location.reload();};
    $('#pwd').onclick=()=>pantallaClave(false);
    buscador();updBadge();};
  function updBadge(){const b=$('#badge');if(!b||!P.NOTES)return;const n=P.NOTES.filter(x=>x.nuevo).length;b.textContent=n>99?'99+':n;b.hidden=!n;}
  P.updBadge=updBadge;

  /* ---------------------------------------------------------------- utilidades de vista */
  P.subtabs=(items,cur)=>`<div class="sub" role="tablist">${items.map(([k,l])=>`<button role="tab" data-sub="${k}" aria-selected="${k===cur}">${l}</button>`).join('')}</div>`;
  P.bindSub=base=>$$('.sub button[data-sub]').forEach(b=>b.onclick=()=>{location.hash=`#${base}?sub=${b.dataset.sub}`;});
  P.sortable=(table,rows,render)=>{let key=null,dir=1;table.querySelectorAll('th[data-k]').forEach(th=>{if(!th.querySelector('button'))th.innerHTML=`<button type="button">${th.innerHTML}</button>`;
    th.querySelector('button').onclick=()=>{const k=th.dataset.k;dir=key===k?-dir:1;key=k;table.querySelectorAll('th').forEach(t=>t.removeAttribute('aria-sort'));th.setAttribute('aria-sort',dir>0?'ascending':'descending');
    rows.sort((a,b)=>(a[k]>b[k]?1:a[k]<b[k]?-1:0)*dir);render(rows);};});render(rows);};
  P.drawer=(title,body,foot,o={})=>{const w=document.createElement('div');w.innerHTML=`<div class="drawer-back"></div><aside class="drawer${o.left?' left':''}" role="dialog" aria-modal="true" aria-label="${esc(title)}"><div class="drawer-h"><h2>${title}</h2><span style="flex:1"></span><button class="btn sm" type="button" data-x>Cerrar</button></div><div class="drawer-b">${body}</div><div class="drawer-f">${foot}</div></aside>`;
    document.body.append(w);const close=()=>w.remove();w.querySelector('.drawer-back').onclick=close;w.querySelectorAll('[data-x]').forEach(b=>b.onclick=close);
    w.querySelector('.drawer').onkeydown=e=>{if(e.key==='Escape')close();};setTimeout(()=>w.querySelector('.drawer-b input,.drawer-b select')?.focus(),0);return {w,close,q:s=>w.querySelector(s)};};
  P.fld=(id,label,attrs='',val='')=>`<div class="field"><label class="lbl" for="${id}">${label}</label><input id="${id}" ${attrs} value="${esc(val)}"></div>`;
  P.vacio=(titulo,texto,acciones='')=>`<div class="card"><div class="card-b vacio"><h2>${titulo}</h2><p class="muted">${texto}</p><div class="row">${acciones}</div></div></div>`;
  P.ocupado=async(btn,fn,alFallar)=>{
    if(btn.disabled)return;
    const t=btn.innerHTML;btn.disabled=true;
    try{return await fn();}
    catch(e){
      if(e.status===409){
        const panel=btn.closest('.drawer')||$('#page');
        let aviso=panel.querySelector('.conflicto-edicion');
        if(!aviso){
          aviso=document.createElement('div');aviso.className='note conflicto-edicion';aviso.setAttribute('role','alert');
          const recargar=document.createElement('button');recargar.className='btn sm';recargar.type='button';
          recargar.textContent=btn.closest('.drawer')?'Descartar borrador y actualizar':'Actualizar operación';
          recargar.onclick=()=>location.reload();aviso.append(document.createElement('p'),recargar);
          (panel.querySelector('.drawer-b')||panel).prepend(aviso);
        }
        aviso.querySelector('p').textContent=e.message;aviso.scrollIntoView({block:'nearest'});
      }else toast(e.message);
      alFallar?.(e);
    }finally{btn.disabled=false;btn.innerHTML=t;}
  };

  /* Línea de folios OPE → OPT → A, con desplegables cuando el padre tiene varios hijos. */
  P.ctxLine=(on,right='')=>{const C=P.CTX;
    const link=(k,lbl,f,href,none)=>`<span class="ctx-i ${k===on?'on':''}"><span class="ctx-k">${lbl}</span>${f?`<a class="folio" href="${href}">${f}</a>`:`<span class="muted">${none}</span>`}</span>`;
    const dd=(k,lbl,f,parent,type,none)=>{const kids=parent?P.kids(parent,type):[];if(!f&&!kids.length)return link(k,lbl,null,'',none);
      return `<span class="ctx-dd"><button type="button" class="ctx-i ${k===on?'on':''}" data-dd="${type}" aria-haspopup="listbox" aria-expanded="false"><span class="ctx-k">${lbl}</span>${f?`<span class="folio">${f}</span>`:`<span class="muted">${none}</span>`}${kids.length>1?`<span class="ctx-n">${kids.length}</span>`:''}${ico('chev')}</button></span>`;};
    return `<div class="ctx" aria-label="Flujo de documentos">${link('ope','Operación',C.ope,'#guias','sin operación')}<span class="arr">→</span>${dd('opt','Corrida',C.opt,C.ope,'OPT','sin optimizar')}<span class="arr">→</span>${dd('a','Asignación',C.a,C.opt,'A','sin emitir')}
     ${P.isCur()?'':'<span class="st warn">Corrida reemplazada · sólo lectura</span><a class="btn link sm" href="#" data-hoy>Ver la vigente</a>'}<span class="sp"></span>${right}</div>`;};
  function ddMenu(btn){$$('.ctx-menu').forEach(m=>m.remove());const type=btn.dataset.dd,parent=type==='OPT'?P.CTX.ope:P.CTX.opt,cur=type==='OPT'?P.CTX.opt:P.CTX.a;
    const kids=P.kids(parent,type).slice().reverse(),to=type==='OPT'?'#optimizacion':'#carga';
    const info=d=>type==='OPT'?`${d.summary.rutas??'—'} rutas · ${fmt.km(d.summary.km||0)} km · ${fmt.mxn(d.summary.costo||0)}${d.summary.unidades?` · ${d.summary.unidades} unidades`:''}${d.summary.no_entregables?` · ${d.summary.no_entregables} no entregables`:''}`:esc(d.title);
    const m=document.createElement('ul');m.className='goto-l ctx-menu';m.setAttribute('role','listbox');
    m.innerHTML=`<li class="ctx-mh">${type==='OPT'?`Corridas de ${parent}`:`Asignaciones de ${parent}`} · ${kids.length}</li>`+kids.map((d,i)=>`<li role="option" data-i="${i}" aria-selected="${d.folio===cur}"><span class="k">${type}</span><span class="f">${d.folio} <span class="st ${d.status==='vigente'?'ok':'mute'}">${d.status==='vigente'?'Vigente':d.status}</span></span><small>${fmt.fecha(d.ts)} · ${info(d)}</small></li>`).join('');
    btn.parentElement.append(m);btn.setAttribute('aria-expanded','true');
    m.querySelectorAll('[data-i]').forEach(li=>li.onclick=async()=>{const d=kids[+li.dataset.i];m.remove();await P.abrirFolio(d.folio);if(location.hash===to)P.route();else location.hash=to;});}
  document.addEventListener('click',async e=>{const b=e.target.closest('[data-dd]');if(b){e.preventDefault();const open=b.getAttribute('aria-expanded')==='true';$$('.ctx-menu').forEach(m=>m.remove());if(!open)ddMenu(b);return;}
    if(!e.target.closest('.ctx-menu'))$$('.ctx-menu').forEach(m=>m.remove());
    if(e.target.closest('[data-hoy]')){e.preventDefault();P.ctxReset();await cargarCorrida(P.doc(P.CTX.opt));P.route();}});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')$$('.ctx-menu').forEach(m=>m.remove());});
  /* Caricatura grande del operario al pasar el cursor: tarjeta flotante sobre todo (no la recorta la tabla). */
  let flot=null;
  const quitarFlot=()=>{if(flot){flot.remove();flot=null;}};
  document.addEventListener('mouseover',e=>{const w=e.target.closest('.op-who');if(!w||!w.querySelector('.op-pop')){quitarFlot();return;}
    if(flot&&flot._src===w)return;quitarFlot();flot=document.createElement('div');flot._src=w;flot.className='op-float';flot.innerHTML=w.querySelector('.op-pop').innerHTML;document.body.append(flot);
    const r=w.getBoundingClientRect(),h=flot.offsetHeight,top=r.bottom+8+h>innerHeight?r.top-h-8:r.bottom+8;
    flot.style.left=Math.max(8,Math.min(innerWidth-flot.offsetWidth-8,r.left))+'px';flot.style.top=top+'px';});
  window.addEventListener('hashchange',quitarFlot);

  /* ---------------------------------------------------------------- buscador según la pestaña */
  const SCOPE={panel:['Buscar folio o guía',null],guias:['Guía u operación OPE-…',['G','OPE']],optimizacion:['Optimización OPT-…',['OPT']],
    carga:['Asignación A-…',['A']],historial:['Cualquier folio o guía',null],flota:['Unidad, placa u operario',['U','OP']]};
  const KIND={G:'Guía',ED:'Edición',OPE:'Operación',IMP:'Importación',OPT:'Optimización',A:'Asignación',HC:'Hoja de carga',HD:'Hoja de descarga',CFG:'Configuración',ARC:'Archivo',U:'Unidad',OP:'Operario'};
  P.KIND=KIND;let TAB='panel',HITS=[],HI=0,FLASH=null;
  function indice(){return [...P.DOCS.map(d=>({k:d.type,f:d.folio,t:d.title,ts:d.ts,st:d.status})),...(P.OPE?P.OPE.guides.map(g=>({k:'G',f:g.id,t:`${g.ref?g.ref+' · ':''}${g.name} · ${g.addr}`,ts:''})):[]),
    ...P.FLEET.map(v=>({k:'U',f:v.name,t:`${v.brand} ${v.model} · placa ${v.plate}`,id:v.id,ts:''})),...P.OPS.map(o=>({k:'OP',f:o.name,t:o.phone,id:o.id,ts:''}))];}
  function hits(x){const ty=SCOPE[TAB][1],X=x.toUpperCase(),xl=x.toLowerCase();
    return indice().filter(h=>(ty?ty.includes(h.k):!['U','OP'].includes(h.k))&&(h.f.toUpperCase().includes(X)||String(h.t).toLowerCase().includes(xl)))
      .sort((a,b)=>(+b.f.toUpperCase().startsWith(X))-(+a.f.toUpperCase().startsWith(X))||String(b.ts).localeCompare(String(a.ts))).slice(0,8);}
  function pintar(){const l=$('#gotoL'),x=$('#gotoIn').value.trim();if(!x){l.hidden=true;return;}HITS=hits(x);HI=0;l.hidden=false;
    l.innerHTML=HITS.map((h,i)=>`<li role="option" id="hit${i}" data-i="${i}" aria-selected="${i===HI}"><span class="k">${h.k==='OP'?'OPR':h.k}</span><span class="f">${esc(h.f)}</span><small>${esc(KIND[h.k])} · ${esc(h.t)}${h.st&&h.st!=='vigente'?' · '+esc(h.st):''}</small></li>`).join('')
      ||`<li class="empty">Sin coincidencias.${SCOPE[TAB][1]?` Aquí se busca ${SCOPE[TAB][1].map(k=>KIND[k].toLowerCase()).join(' u ')}; en Historial, cualquier folio.`:''}</li>`;
    l.querySelectorAll('[data-i]').forEach(li=>{li.onmousedown=e=>{e.preventDefault();abrir(HITS[+li.dataset.i]);};li.onmouseenter=()=>marcar(+li.dataset.i);});}
  function marcar(i){HI=i;$$('#gotoL [data-i]').forEach((li,k)=>{li.setAttribute('aria-selected',k===HI);if(k===HI)li.scrollIntoView({block:'nearest'});});}
  async function abrir(h){if(!h)return;FLASH=h;$('#gotoIn').value='';pintar();$('#gotoIn').blur();
    if(['OPE','OPT','A'].includes(h.k))await P.abrirFolio(h.f);
    const to={G:`#guias?g=${encodeURIComponent(h.f)}`,OPE:'#guias',OPT:'#optimizacion',A:'#carga',U:`#flota?v=${h.id}`,OP:'#flota?sub=operadores'}[h.k]||`#historial?sub=documentos&folio=${h.f}`;
    if(location.hash===to)P.route();else location.hash=to;}
  function buscador(){$('#gotoIn').oninput=pintar;$('#gotoIn').onblur=()=>setTimeout(()=>{$('#gotoL').hidden=true;},120);
    $('#gotoIn').onkeydown=e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(HITS.length)marcar((HI+(e.key==='ArrowDown'?1:HITS.length-1))%HITS.length);}if(e.key==='Escape'){$('#gotoIn').value='';pintar();}};
    $('#goto').onsubmit=e=>{e.preventDefault();const x=$('#gotoIn').value.trim();if(!x)return;HITS=hits(x);if(!HITS.length){toast(`Sin coincidencias para «${x}» en esta pestaña`);return;}abrir(HITS[HI]||HITS[0]);};}

  /* ---------------------------------------------------------------- giro 3D (van y acomodo) */
  P.VISTAS={van:[['Frente',58,28],['Costado',90,10],['Atrás',150,24],['Lado conductor',270,10],['Arriba',58,72]],
    carga:[['Inicial',...window.LtxIso.VIEW0],['Puerta',-20,26],['Costado',-90,10],['Cabina',-160,26],['Otro costado',90,10],['Arriba',-58,78]]};
  P.vistaCtl=kind=>`<div class="vctl no-print" role="group" aria-label="Vista 3D">${P.VISTAS[kind].map(([l],i)=>`<button type="button" class="btn sm" data-vw="${i}">${l}</button>`).join('')}<span class="vhint">${ico('rot')} Arrastre para girar · flechas del teclado</span></div>`;
  P.girable=(el,ctl,kind,get,set,redraw)=>{let st=null,raf=0,tw=0;const draw=()=>{if(!raf)raf=requestAnimationFrame(()=>{raf=0;redraw();});};const cl=v=>[v[0],Math.max(5,Math.min(85,v[1]))];
    el.classList.add('girable');el.tabIndex=0;
    el.onpointerdown=e=>{if(e.button)return;cancelAnimationFrame(tw);st={x:e.clientX,y:e.clientY,v:get().slice(),m:false};};
    el.onpointermove=e=>{if(!st)return;const dx=e.clientX-st.x,dy=e.clientY-st.y;if(!st.m&&Math.hypot(dx,dy)<4)return;if(!st.m){st.m=true;try{el.setPointerCapture(e.pointerId);}catch(_){}el.classList.add('girando');}set(cl([st.v[0]-dx*.45,st.v[1]+dy*.3]));draw();};
    el.onpointerup=el.onpointercancel=()=>{st=null;el.classList.remove('girando');};
    el.onkeydown=e=>{const v=get().slice(),k={ArrowLeft:[12,0],ArrowRight:[-12,0],ArrowUp:[0,6],ArrowDown:[0,-6]}[e.key];if(!k)return;e.preventDefault();set(cl([v[0]+k[0],v[1]+k[1]]));draw();};
    ctl.querySelectorAll('[data-vw]').forEach(b=>b.onclick=()=>{const [,az,ev]=P.VISTAS[kind][+b.dataset.vw],v0=get().slice(),da=((az-v0[0])%360+540)%360-180,t0=performance.now();cancelAnimationFrame(tw);
      const step=t=>{const k=Math.min(1,(t-t0)/320),e2=k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2;set([v0[0]+da*e2,v0[1]+(ev-v0[1])*e2]);redraw();if(k<1)tw=requestAnimationFrame(step);};tw=requestAnimationFrame(step);});};

  /* ---------------------------------------------------------------- mapa: calles de Esri con internet; sin internet, las calles locales del servidor */
  P.MAP=null;let ROADS=null;
  const ESRI_ST='https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',ESRI_AT='Teselas © Esri — Esri, HERE, Garmin, © colaboradores de OpenStreetMap';
  P.baseMap=(el,center)=>{if(P.MAP){P.MAP.remove();P.MAP=null;}const c=center||(P.OPE?[P.OPE.depot.lat,P.OPE.depot.lng]:[20.59,-100.39]);
    const m=L.map(el,{preferCanvas:true,zoomControl:true,zoomAnimation:false}).setView(c,12);P.MAP=m;el.classList.toggle('tiles-dark',isDark());let fails=0,ok=0,local=false;
    const base=L.tileLayer(ESRI_ST,{maxZoom:18,attribution:ESRI_AT}).addTo(m);base.on('tileload',()=>ok++);
    const usarLocal=async()=>{if(local||P.MAP!==m)return;local=true;m.removeLayer(base);try{ROADS=ROADS||await window.LtxApi.get('/api/map/roads');if(P.MAP!==m)return;window.LtxRoads.draw(m,ROADS);
      const n=document.createElement('div');n.className='map-note';n.textContent='Sin internet: calles del mapa local (© OpenStreetMap).';el.append(n);}catch(e){}};
    base.on('tileerror',()=>{if(++fails>=4&&!ok)usarLocal();});setTimeout(()=>{if(!ok)usarLocal();},6000);
    if(P.OPE)L.marker([P.OPE.depot.lat,P.OPE.depot.lng],{icon:L.divIcon({className:'',html:'<span class="pin depot">◆</span>',iconSize:[24,24],iconAnchor:[12,12]}),title:P.OPE.depot.name}).addTo(m);
    return m;};
  /* Área del mapa descargado (sur, oeste, norte, este): fuera de ella no hay calles para calcular distancias. */
  P.fueraDeMapa=(lat,lng)=>{const b=P.COBERTURA;return !!b&&(lat<b[0]||lat>b[2]||lng<b[1]||lng>b[3]);};
  P.cobertura=m=>{const b=P.COBERTURA;if(!b)return;L.rectangle([[b[0],b[1]],[b[2],b[3]]],{color:cssv('--accent')||'#2747d9',weight:2,dashArray:'8 6',fill:false,interactive:false}).addTo(m);
    const n=document.createElement('div');n.className='map-cob';n.innerHTML='<i></i> Área del mapa descargado';m.getContainer().append(n);};
  const CASING=()=>isDark()?'#0b1220':'#ffffff';
  P.routePts=r=>r.geometry&&r.geometry.length?r.geometry:[[P.OPE.depot.lat,P.OPE.depot.lng],...r.stops.map(i=>[P.OPE.guides[i].lat,P.OPE.guides[i].lng]),[P.OPE.depot.lat,P.OPE.depot.lng]];
  const RELOJ='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="#fff" stroke="currentColor" stroke-width="2.4"/><path d="M12 7v5l3 2" fill="none" stroke="currentColor" stroke-width="2.4"/></svg>';
  const pinHtml=(r,k,g)=>`<span class="pin-w"><span class="pin" style="background:${rc(r.id)};color:${ri(r.id)}">${k+1}</span>${g.tw?`<span class="pin-reloj" title="${twTxt(g)}">${RELOJ}</span>`:''}</span>`;
  P.makeMap=(el,routes,o={})=>{const m=P.baseMap(el),layers={};
    routes.forEach(r=>{const g=L.layerGroup().addTo(m),pts=P.routePts(r);L.polyline(pts,{color:CASING(),weight:7,opacity:.85}).addTo(g);L.polyline(pts,{color:rc(r.id),weight:4,opacity:.95}).addTo(g);
      r.stops.forEach(i=>L.circleMarker([P.OPE.guides[i].lat,P.OPE.guides[i].lng],{radius:3.5,color:CASING(),weight:1.5,fillColor:rc(r.id),fillOpacity:1}).addTo(g));
      const pins=L.layerGroup();r.stops.forEach((i,k)=>{const g=P.OPE.guides[i];L.marker([g.lat,g.lng],{icon:L.divIcon({className:'',html:pinHtml(r,k,g),iconSize:[18,18],iconAnchor:[9,9]}),title:`R-${r.id} · parada ${k+1} · ${g.id}${g.tw?' · '+twTxt(g):''}`}).addTo(pins);});
      if(o.todos)pins.addTo(m);layers[r.id]={g,pins};});
    const all=routes.length?L.latLngBounds(routes.flatMap(P.routePts)):null;if(all)m.fitBounds(all,{animate:false,padding:[20,20]});
    return {m,focus(id){Object.entries(layers).forEach(([k,{g,pins}])=>{const on=id==null||+k===id;g.eachLayer(l=>{if(l.setStyle)l.setStyle({opacity:on?.95:.15,fillOpacity:on?1:.15});});if(+k===id||(o.todos&&id==null))pins.addTo(m);else pins.remove();});
      const r=routes.find(x=>x.id===id);if(id==null&&all)m.fitBounds(all,{animate:false,padding:[24,24]});else if(r)m.fitBounds(L.latLngBounds(P.routePts(r)),{animate:false,padding:[24,24]});}};};
  P.guiasEnMapa=(m,guides,sin)=>{const s=new Set((sin||[]).map(x=>x));guides.forEach((g,i)=>L.circleMarker([g.lat,g.lng],{radius:4,color:CASING(),weight:1.5,fillColor:s.has(i)?cssv('--bad'):g.tw?cssv('--accent'):'#7A8193',fillOpacity:1}).bindTooltip(`${esc(g.id)}${g.tw?' · '+twTxt(g):''}`).addTo(m));
    if(guides.length)m.fitBounds(L.latLngBounds([[P.OPE.depot.lat,P.OPE.depot.lng],...guides.map(g=>[g.lat,g.lng])]),{animate:false,padding:[24,24]});};

  /* ---------------------------------------------------------------- enrutador */
  P.route=()=>{const [k0,qs]=(location.hash.slice(1)||'panel').split('?'),k=P.VIEWS[k0]?k0:'panel',q=new URLSearchParams(qs||'');
    $$('.drawer-back').forEach(b=>b.parentElement.remove());$$('.ctx-menu').forEach(m=>m.remove());
    $$('.side nav a').forEach(a=>{if(a.dataset.k===k)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
    if(P.MAP){P.MAP.remove();P.MAP=null;}if(P.ANIM&&k!=='carga'){P.ANIM.pause();P.ANIM=null;}
    TAB=k;$('#gotoIn').placeholder=SCOPE[k][0];$('#gotoL').hidden=true;
    try{P.VIEWS[k](q);}catch(e){console.error(e);$('#page').innerHTML=P.vacio('No se pudo mostrar este módulo',esc(e.message));}
    if(FLASH){const h=FLASH;FLASH=null;setTimeout(()=>{const el=h.k==='G'?$('#tg tr[aria-selected="true"]'):h.k==='U'?$(`.acc-i[data-v="${h.id}"] > summary`):['OPT','A','OPE'].includes(h.k)?$('.ctx-i.on'):$(`#qr tr[data-f="${h.f}"]`);
      if(el){el.classList.add('flash');el.scrollIntoView({block:'nearest'});setTimeout(()=>el.classList.remove('flash'),2000);}},60);}
    const t=[...P.TABS,P.TAB_FLOTA].find(x=>x[0]===k)||P.TABS[0];$('#crumb').textContent=`Comercial Planner / ${t[1]} ${t[2]}`;document.title=`${t[2]} · Comercial Planner`;$('#main').scrollTop=0;};
  /* ---------------------------------------------------------------- acceso */
  const LOGO='<img class="acceso-logo solo-claro" src="marca/lattimex-logo-horizontal.svg" alt="LATTIMEX"><img class="acceso-logo solo-oscuro" src="marca/lattimex-logo-horizontal-inverso.svg" alt="LATTIMEX">';
  function pantallaAcceso(estado){
    if(!estado.hay_usuarios){document.body.innerHTML=`<div class="acceso"><section class="acceso-c"><div class="acceso-lang">${window.I18N?I18N.boton():''}</div>${LOGO}<h1>Comercial Planner</h1><p>Este equipo todavía no está configurado.</p><p class="muted">El implementador crea las cuentas de usuario con sus herramientas de configuración.</p></section></div>`;return;}
    document.body.innerHTML=`<div class="acceso"><section class="acceso-c"><div class="acceso-lang">${window.I18N?I18N.boton():''}</div>${LOGO}<h1>Comercial Planner</h1><p class="muted">Ruteo con ventanas de entrega y acomodo 3D, en su computadora.</p>
      <form id="lf" class="acceso-f">${P.fld('lu','Usuario','autocomplete="username" autocapitalize="off" spellcheck="false" required')}${P.fld('lp','Contraseña','type="password" autocomplete="current-password" required')}
       <button class="btn primary" type="submit">Entrar</button><p class="err" id="lerr" role="alert"></p>
       <button class="btn link sm" type="button" id="olv">¿Olvidó su contraseña?</button></form>
      <p class="muted pie">Cada entrada queda en la bitácora del equipo.</p></section></div>`;
    $('#lf').onsubmit=async e=>{e.preventDefault();$('#lerr').textContent='';try{await window.LtxApi.post('/api/auth/login',{username:$('#lu').value,password:$('#lp').value});location.reload();}catch(x){$('#lerr').textContent=x.message;}};
    $('#olv').onclick=()=>pantallaRecuperar(estado);setTimeout(()=>$('#lu').focus(),0);}
  function pantallaRecuperar(estado){
    document.body.innerHTML=`<div class="acceso"><section class="acceso-c"><div class="acceso-lang">${window.I18N?I18N.boton():''}</div>${LOGO}<h1>Recuperar contraseña</h1>
      ${estado.correo?`<form id="rf" class="acceso-f">${P.fld('ru','Usuario','autocapitalize="off" required')}<button class="btn primary" type="submit">Enviarme un código</button>
        <div id="r2" hidden>${P.fld('rc','Código recibido por correo','inputmode="numeric" maxlength="6"')}${P.fld('rn','Nueva contraseña','type="password" autocomplete="new-password"')}<button class="btn primary" type="button" id="rok">Cambiar contraseña</button></div>
        <p class="err" id="rerr" role="alert"></p></form>`:'<p>Este equipo no tiene correo configurado. Pida a su administrador que restablezca su contraseña.</p>'}
      <button class="btn link sm" type="button" id="volver">Volver</button></section></div>`;
    $('#volver').onclick=()=>pantallaAcceso(estado);if(!estado.correo)return;
    $('#rf').onsubmit=async e=>{e.preventDefault();try{const r=await window.LtxApi.post('/api/auth/recuperar',{username:$('#ru').value});$('#rerr').textContent=r.mensaje;$('#r2').hidden=false;}catch(x){$('#rerr').textContent=x.message;}};
    $('#rok').onclick=async()=>{try{await window.LtxApi.post('/api/auth/restablecer',{username:$('#ru').value,codigo:$('#rc').value,password:$('#rn').value});$('#rerr').textContent='Listo. Ya puede entrar con su nueva contraseña.';setTimeout(()=>location.reload(),1500);}catch(x){$('#rerr').textContent=x.message;}};}
  function pantallaClave(obligatoria){
    const d=P.drawer(obligatoria?'Cambie su contraseña para continuar':'Cambiar contraseña',`${obligatoria?'<p class="muted" style="margin:0">Es su primer ingreso o su contraseña fue restablecida.</p>':''}
      ${P.fld('pa','Contraseña actual','type="password" autocomplete="current-password"')}${P.fld('pn','Nueva contraseña','type="password" autocomplete="new-password"')}${P.fld('pc','Repita la nueva contraseña','type="password" autocomplete="new-password"')}
      <p class="muted" style="font-size:13px;margin:0">Al menos 10 caracteres, con letras y números o signos.</p>`,
      `${obligatoria?'':'<button class="btn" type="button" data-x>Cancelar</button>'}<button class="btn primary" type="button" id="pok">Guardar</button>`);
    if(obligatoria)d.w.querySelectorAll('[data-x]').forEach(b=>b.remove());
    d.q('#pok').onclick=()=>P.ocupado(d.q('#pok'),async()=>{if(d.q('#pn').value!==d.q('#pc').value)return toast('Las contraseñas no coinciden');
      await window.LtxApi.post('/api/auth/password',{actual:d.q('#pa').value,nueva:d.q('#pn').value});toast('Contraseña cambiada');d.close();if(obligatoria)location.reload();});}
  P.arrancar=async()=>{try{const t=localStorage.getItem('ltx_theme');if(t)document.documentElement.dataset.theme=t;}catch(e){}
    let estado;try{await window.LtxApi.init();estado=await window.LtxApi.get('/api/auth/estado');}catch(e){estado=null;}
    if(estado&&!estado.user){pantallaAcceso(estado);return;}
    try{if(!estado)throw new Error('Sin respuesta del motor');await P.recargar();}catch(e){document.body.innerHTML=`<div class="arranque"><img src="marca/lattimex-logo-horizontal.svg" alt="LATTIMEX"><h1>No hay conexión con el motor local</h1><p>Abra Comercial Planner desde su acceso en el escritorio o el menú Inicio; esa ventana arranca el motor y abre esta página.</p><p class="muted">${esc(e.message)}</p></div>`;return;}
    P.montar();window.addEventListener('hashchange',P.route);P.route();if(P.USER.must_change)pantallaClave(true);};
  return P;
})();
