/* Comercial Planner v2.0 · Flota: unidades (imagen cargada por el implementador), operarios (foto y datos de emergencia),
   combustibles por tipo, jornada y usuarios. */
(function(){
  'use strict';
  const {$,$$,esc,fmt,ico,toast,hhmm,toMin,DOORS}=P;
  const API=window.LtxApi;
  const SANGRE=['','O+','O-','A+','A-','B+','B-','AB+','AB-'];
  /* Archivos de importación (ver docs/ESPECIFICACION_IMAGENES.md) */
  const ESPEC={unidad:'PNG o WebP con fondo transparente (también JPG), vista 3/4 frontal derecha, 1600×1000 px recomendado (mínimo 800×500), relación 16:10, hasta 5 MB.',
    operario:'JPG, PNG o WebP, cuadrada, 600×600 px recomendado (mínimo 300×300), rostro centrado y fondo liso, hasta 3 MB. Con consentimiento del operario.'};

  async function cfg(titulo,accion,entidad,detalle){const d=await P.nuevoDoc('CFG',{title:titulo,summary:{detalle}});P.audit(accion,entidad,d.folio,detalle);return d;}
  const leerImagen=input=>new Promise((res,rej)=>{const f=input.files[0];if(!f)return rej(new Error('Elija una imagen'));
    if(!/^image\/(png|jpeg|webp)$/.test(f.type))return rej(new Error('La imagen debe ser PNG, JPG o WebP'));
    const r=new FileReader();r.onload=()=>res(String(r.result));r.onerror=()=>rej(new Error('No se pudo leer la imagen'));r.readAsDataURL(f);});
  function botonCarga(tipo,id,url,etiqueta){
    return `<label class="btn sm carga-img">${ico('upload')} ${etiqueta}<input type="file" accept="image/png,image/jpeg,image/webp" data-img="${tipo}" data-id="${id}" hidden></label>`;}
  /* Modelo 3D de la unidad: GLB (glTF 2.0 binario) hecho por el implementador con su herramienta (docs/ESPECIFICACION_MODELO_3D.md).
     El servidor lo valida; el visor es <model-viewer> (vendor/model-viewer), que se carga sólo cuando hace falta y funciona sin internet. */
  const ESPEC3D='GLB (glTF 2.0 binario) autocontenido, en metros, Y hacia arriba, frente hacia +Z, sin compresión Draco/Meshopt/KTX2, hasta 15 MB.';
  let visor=null;const cargarVisor=()=>visor||(visor=new Promise((res,rej)=>{if(customElements.get('model-viewer'))return res();
    const sc=document.createElement('script');sc.src='vendor/model-viewer/model-viewer-umd.min.js';sc.onload=()=>res();sc.onerror=()=>{visor=null;rej(new Error('No se pudo cargar el visor 3D'));};document.head.append(sc);}));
  const botonModelo=(id,hay)=>`<label class="btn sm carga-img">${ico('upload')} ${hay?'Cambiar modelo 3D':'Cargar modelo 3D'}<input type="file" accept=".glb,model/gltf-binary" data-modelo="${id}" hidden></label>`;
  const leerBinario=f=>new Promise((res,rej)=>{const r=new FileReader();r.onload=()=>res(String(r.result));r.onerror=()=>rej(new Error('No se pudo leer el archivo'));r.readAsDataURL(f);});
  function enlazarModelos(){$$('[data-modelo]').forEach(inp=>inp.onchange=async()=>{const f=inp.files[0];if(!f)return;
    try{if(!/\.glb$/i.test(f.name))throw new Error('El modelo debe ser un archivo .glb (glTF 2.0 binario)');if(f.size>15*1048576)throw new Error('El modelo pesa más de 15 MB');
      toast('Cargando el modelo 3D…');const r=await API.post(`/api/catalog/vehicles/${inp.dataset.modelo}/modelo3d`,{data:await leerBinario(f)});
      await P.recargar(true);P.route();
      const med=r.medidas_m?` · ${r.medidas_m.map(x=>fmt.n(x,2)).join(' × ')} m`:'';
      toast(r.avisos.length?`Modelo 3D cargado con ${r.avisos.length} aviso(s)`:`Modelo 3D cargado${med}`);
      if(r.avisos.length)P.aviso({ch:'app',sev:'aviso',title:'Modelo 3D cargado con avisos',body:r.avisos.join(' · ')});}catch(e){toast(e.message);}});
    $$('[data-sinmodelo]').forEach(b=>b.onclick=()=>P.ocupado(b,async()=>{if(!confirm('¿Quitar el modelo 3D de esta unidad?'))return;
      await API.post(`/api/catalog/vehicles/${b.dataset.sinmodelo}/modelo3d`,{data:null});await P.recargar(true);P.route();toast('Modelo 3D quitado');}));}
  /* Vista de la unidad: modelo 3D girable (si tiene) y la imagen cargada */
  function vistaUnidad(v){const img=v.img?`<img src="${v.img}" alt="Imagen de ${esc(v.name)}">`:`<div class="sin-img">${ico('upload')}<b>Sin imagen</b><span>${ESPEC.unidad}</span></div>`;
    if(!v.m3d)return img;
    return `<div class="vis-t" role="tablist"><button type="button" class="on" data-vis="m3d">Modelo 3D</button><button type="button" data-vis="img">Imagen</button></div>
      <div class="m3d" data-m3d="${v.id}"></div><div class="vis-img" hidden>${img}</div>`;}
  /* 2.0.5 · Caja de carga sobre el modelo: medidas interiores del catálogo. Se apoya en la parte trasera del modelo, centrada a lo
     ancho, con el piso al 44 % de la altura total (pickups y camiones de 3.5 a 8 t), salvo que el GLB diga dónde va:
     caja_piso_m y caja_atras_m en las propiedades de la escena o caja_carga = {piso_m, atras_m} en asset.extras
     (ESPECIFICACION_MODELO_3D.md §2). */
  async function extrasCaja(url){try{const r=await fetch(url,{credentials:'same-origin'});const d=new DataView(await r.arrayBuffer());
      const n=d.getUint32(12,true),j=JSON.parse(new TextDecoder().decode(new Uint8Array(d.buffer,20,n)));
      // en asset.extras o en las propiedades de la escena (Blender exporta las «Custom Properties» de la escena a scenes[0].extras)
      for(const x of [(j.asset||{}).extras,((j.scenes||[])[j.scene||0]||{}).extras]){if(!x||typeof x!=='object')continue;
        const c=x.caja_carga&&typeof x.caja_carga==='object'?x.caja_carga:{piso_m:x.caja_piso_m,atras_m:x.caja_atras_m};
        if(isFinite(+c.piso_m)||isFinite(+c.atras_m))return c;}
      return null;}catch(e){return null;}}
  function cajaSobreModelo(mv,v,ex){const c=mv.getBoundingBoxCenter(),d=mv.getDimensions(),L=v.cargo[0]/100,W=v.cargo[1]/100,H=v.cargo[2]/100;
    const y0=ex&&ex.piso_m!=null&&isFinite(+ex.piso_m)?+ex.piso_m:c.y-d.y/2+.44*d.y,z0=c.z-d.z/2+(ex&&ex.atras_m!=null&&isFinite(+ex.atras_m)?+ex.atras_m:.04),x0=c.x-W/2;
    return {x0,x1:x0+W,y0,y1:y0+H,z0,z1:z0+L,L,W,H};}
  /* Distancia justa para un ángulo de cámara (radianes; por omisión la vista ¾): proyecta la caja envolvente en el plano de la
     cámara y acerca hasta que la unidad llena el visor con margen. El término de profundidad evita que el extremo cercano (la
     cabina vista de frente) se salga por la perspectiva. El encuadre de fábrica usa la esfera que la envuelve y la deja chica. */
  function encuadrar(mv,th=-35*Math.PI/180,ph=72*Math.PI/180){const d=mv.getDimensions(),r=mv.getBoundingClientRect(),asp=Math.max(1,r.width/Math.max(1,r.height)),t=Math.tan(15*Math.PI/180);
    const F=[Math.sin(ph)*Math.sin(th),Math.cos(ph),Math.sin(ph)*Math.cos(th)],n=Math.hypot(F[2],F[0]),R=[F[2]/n,0,-F[0]/n];
    const U=[F[1]*R[2]-F[2]*R[1],F[2]*R[0]-F[0]*R[2],F[0]*R[1]-F[1]*R[0]],D=[d.x,d.y,d.z],ext=v=>v.reduce((s,c,i)=>s+Math.abs(c)*D[i],0);
    return Math.max(ext(R)/(2*t*asp),ext(U)/(2*t))*1.05+ext(F)*.3;}
  /* Giro automático moviendo la cámara alrededor de la unidad (no el modelo: las cotas van ancladas a la escena y se despegarían).
     Se pausa mientras el usuario arrastra y retoma 2.5 s después. La distancia se recalcula con el ángulo para que la unidad llene
     el visor de cualquier lado; si el usuario acercó o alejó con la rueda, se conserva esa proporción. */
  function girador(mv,boton){let on=true,quieto=0,prev=0,k=1,toque=false;const pon=x=>{on=x;boton.setAttribute('aria-pressed',x);};
    mv.addEventListener('camera-change',e=>{if(e.detail&&e.detail.source==='user-interaction'){quieto=performance.now()+2500;toque=true;}});
    const paso=ts=>{if(!mv.isConnected)return;const dt=prev?Math.min(.1,(ts-prev)/1000):0;prev=ts;
      if(on&&mv.loaded&&ts>quieto&&mv.offsetParent){const o=mv.getCameraOrbit();if(toque){k=Math.max(.3,Math.min(3,o.radius/encuadrar(mv,o.theta,o.phi)));toque=false;}
        const th=o.theta+dt*16*Math.PI/180;mv.cameraOrbit=`${th}rad ${o.phi}rad ${(k*encuadrar(mv,th,o.phi)).toFixed(3)}m`;mv.jumpCameraToGoal();}
      requestAnimationFrame(paso);};
    requestAnimationFrame(paso);quieto=performance.now()+2500;return {pon,get on(){return on;}};}
  function montarModelos(){$$('[data-m3d]').forEach(el=>{const v=P.FLEET.find(x=>x.id==el.dataset.m3d),det=el.closest('details');
    const montar=()=>{if(el.dataset.ok||!det.open)return;el.dataset.ok=1;el.innerHTML='<div class="m3d-cargando muted">Cargando el modelo 3D…</div>';
      cargarVisor().then(()=>{const ESQ=[0,1,2,3,4,5,6,7].map(i=>`<span slot="hotspot-e${i}" class="m3d-p" data-position="0 0 0"></span>`).join('');
        el.innerHTML=`<model-viewer src="${v.m3d}" alt="Modelo 3D de ${esc(v.name)}" camera-controls touch-action="pan-y" interaction-prompt="none"
          camera-orbit="-35deg 72deg auto" field-of-view="30deg" min-field-of-view="10deg" max-field-of-view="30deg" min-camera-orbit="auto 5deg auto" max-camera-orbit="auto 95deg auto"
          shadow-intensity="1" exposure="1" environment-image="neutral">${ESQ}
          <span slot="hotspot-cl" class="m3d-cota" data-position="0 0 0"></span><span slot="hotspot-ca" class="m3d-cota" data-position="0 0 0"></span><span slot="hotspot-ch" class="m3d-cota" data-position="0 0 0"></span>
          <svg class="m3d-lineas" aria-hidden="true"></svg></model-viewer>
        <div class="m3d-b"><button type="button" class="btn sm" data-orb="-35deg 72deg">¾</button><button type="button" class="btn sm" data-orb="0deg 80deg">Frente</button>
          <button type="button" class="btn sm" data-orb="-90deg 80deg">Costado</button><button type="button" class="btn sm" data-orb="180deg 80deg">Atrás</button>
          <button type="button" class="btn sm" data-orb="0deg 0deg">Arriba</button><button type="button" class="btn sm" data-giro aria-pressed="true">Girar</button>
          <button type="button" class="btn sm" data-cotas aria-pressed="true">Cotas</button><span class="muted">Arrastre para girar · rueda para acercar</span></div>`;
        const mv=el.querySelector('model-viewer'),svg=mv.querySelector('.m3d-lineas');let caja=null,dist=0;
        mv.addEventListener('error',()=>{el.innerHTML='<div class="sin-img"><b>No se pudo abrir el modelo 3D</b><span>Revise que cumpla la especificación y vuelva a cargarlo.</span></div>';});
        const nf=x=>`${fmt.n(x*100,0)} cm`,ARI=[[0,1],[2,3],[4,5],[6,7],[0,2],[1,3],[4,6],[5,7],[0,4],[1,5],[2,6],[3,7]],COT={cl:[0,4],ca:[0,1],ch:[0,2]};
        const cot=new Set(Object.values(COT).map(x=>x.join()));
        const dibujar=()=>{if(!caja||svg.hasAttribute('hidden'))return;const q=i=>mv.queryHotspot('hotspot-e'+i);
          const H=[0,1,2,3,4,5,6,7].map(q);if(H.some(h=>!h))return;
          svg.innerHTML=ARI.map(([a,b])=>`<line class="${cot.has(a+','+b)?'c':''}" x1="${H[a].canvasPosition.x.toFixed(1)}" y1="${H[a].canvasPosition.y.toFixed(1)}" x2="${H[b].canvasPosition.x.toFixed(1)}" y2="${H[b].canvasPosition.y.toFixed(1)}"/>`).join('');};
        mv.addEventListener('load',async()=>{dist=encuadrar(mv);mv.cameraOrbit=`-35deg 72deg ${dist.toFixed(2)}m`;mv.maxCameraOrbit=`auto 95deg ${(dist*2.2).toFixed(2)}m`;mv.jumpCameraToGoal();
          caja=cajaSobreModelo(mv,v,await extrasCaja(v.m3d));const {x0,x1,y0,y1,z0,z1}=caja;
          const E=[[x0,y0,z0],[x1,y0,z0],[x0,y1,z0],[x1,y1,z0],[x0,y0,z1],[x1,y0,z1],[x0,y1,z1],[x1,y1,z1]];
          E.forEach((p,i)=>mv.updateHotspot({name:'hotspot-e'+i,position:p.map(n=>n.toFixed(3)).join(' ')}));
          const mid=(a,b)=>E[a].map((n,k)=>((n+E[b][k])/2).toFixed(3)).join(' ');
          [['cl',`Largo ${nf(caja.L)}`],['ca',`Ancho ${nf(caja.W)}`],['ch',`Alto ${nf(caja.H)}`]].forEach(([k,t])=>{mv.updateHotspot({name:'hotspot-'+k,position:mid(...COT[k])});mv.querySelector(`[slot="hotspot-${k}"]`).textContent=t;});
          requestAnimationFrame(dibujar);});
        mv.addEventListener('camera-change',dibujar);
        const giro=el.querySelector('[data-giro]'),cotas=el.querySelector('[data-cotas]');
        const G=girador(mv,giro),ponGiro=G.pon;
        giro.onclick=()=>ponGiro(!G.on);
        cotas.onclick=()=>{const on=cotas.getAttribute('aria-pressed')!=='true';cotas.setAttribute('aria-pressed',on);svg.toggleAttribute('hidden',!on);
          mv.querySelectorAll('.m3d-cota').forEach(x=>x.hidden=!on);if(on)dibujar();};
        el.querySelectorAll('[data-orb]').forEach(b=>b.onclick=()=>{ponGiro(false);const [a,e]=b.dataset.orb.split(' ').map(x=>parseFloat(x)*Math.PI/180);
          mv.cameraOrbit=`${b.dataset.orb} ${mv.loaded?encuadrar(mv,a,Math.max(e,.2)).toFixed(2)+'m':'auto'}`;mv.fieldOfView='30deg';});})
      .catch(e=>{el.innerHTML=`<div class="sin-img"><b>${esc(e.message)}</b></div>`;});};
    montar();det.addEventListener('toggle',montar);
    const fig=el.closest('figure');fig.querySelectorAll('[data-vis]').forEach(b=>b.onclick=()=>{fig.querySelectorAll('[data-vis]').forEach(x=>x.classList.toggle('on',x===b));
      el.hidden=b.dataset.vis!=='m3d';fig.querySelector('.vis-img').hidden=b.dataset.vis!=='img';});});}
  function enlazarCargas(){$$('[data-img]').forEach(inp=>inp.onchange=async()=>{const tipo=inp.dataset.img,id=inp.dataset.id;
    try{const data=await leerImagen(inp);await API.post(tipo==='unidad'?`/api/catalog/vehicles/${id}/imagen`:`/api/catalog/operators/${id}/foto`,{data});
      await P.recargar(true);P.route();toast(tipo==='unidad'?'Imagen de la unidad cargada':'Foto del operario cargada');}catch(e){toast(e.message);}});}

  const cuerpoVehiculo=(v,cambios={})=>Object.assign({name:v.name,plate:v.plate,brand:v.brand,model:v.model,model_year:v.year||null,km_per_liter:v.kml,cargo_length_cm:v.cargo[0],cargo_width_cm:v.cargo[1],
    cargo_height_cm:v.cargo[2],max_volume_cm3:v.maxvol,max_weight_kg:v.kg,doors:v.doors,insurance_annual_mxn:v.insurance,depreciation_monthly_mxn:v.depreciation,maintenance_per_km_mxn:v.maintenance,fuel_type:v.fuel},cambios);

  function formVehiculo(v){
    const d=P.drawer(v?`Editar ${esc(v.name)}`:'Nueva unidad',`<p class="muted" style="margin:0;font-size:13px">Las dimensiones son del espacio interior útil de la caja.</p>
     <div class="grid2">${P.fld('vName','Nombre*','placeholder="Van Reparto Norte"',v?.name||'')}${P.fld('vPlate','Placa','placeholder="ABC-123-A"',v?.plate||'')}
      ${P.fld('vBrand','Marca','placeholder="Renault"',v?.brand||'')}${P.fld('vModel','Modelo','placeholder="Master L3H2"',v?.model||'')}${P.fld('vYear','Año','type="number" min="1900" max="2200"',v?.year??'')}${P.fld('vKml','Rendimiento (km/L)*','type="number" min=".01" step=".01"',v?.kml??'')}
      <div class="field"><label class="lbl" for="vFuel">Combustible*</label><select id="vFuel">${Object.entries(P.COMB).map(([k,l])=>`<option value="${k}" ${(v?.fuel||'regular')===k?'selected':''}>${l}</option>`).join('')}</select></div></div>
     <div class="form-sec">Caja de carga</div>
     <div class="grid3">${P.fld('vL','Largo interior (cm)*','inputmode="decimal"',v?.cargo[0]??'')}${P.fld('vW','Ancho interior (cm)*','inputmode="decimal"',v?.cargo[1]??'')}${P.fld('vH','Alto interior (cm)*','inputmode="decimal"',v?.cargo[2]??'')}</div>
     <div class="grid2">${P.fld('vUtil','Capacidad utilizable (%)*','type="number" min="1" max="100" step="1"',v?.util??100)}${P.fld('vKg','Carga máxima (kg)*','type="number" min="0.1" step="0.1"',v?.kg??'')}
      ${P.fld('vGeo','Volumen geométrico','readonly','—')}${P.fld('vVol','Volumen utilizable','readonly','—')}</div>
     <div class="form-sec">Puertas de la caja</div>
     <div class="chk"><label><input type="checkbox" checked disabled> Trasera (siempre)</label><label><input id="vDL" type="checkbox" ${v?.doors.includes('left')?'checked':''}> Lateral izquierda</label><label><input id="vDR" type="checkbox" ${v?.doors.includes('right')?'checked':''}> Lateral derecha</label></div>
     <div class="form-sec">Costos</div>
     <div class="grid3">${P.fld('vIns','Seguro anual (MXN)','type="number" min="0" step=".01"',v?.insurance??0)}${P.fld('vDep','Amortización mensual (MXN)','type="number" min="0" step=".01"',v?.depreciation??0)}${P.fld('vMnt','Mantenimiento (MXN/km)','type="number" min="0" step=".01"',v?.maintenance??0)}</div>
     <div class="note">Cada alta o cambio genera un folio CFG y queda en la bitácora. La imagen de la unidad se carga aparte (botón «Cargar imagen»).</div>`,
     `${v?`<button class="btn" type="button" id="vDel" style="margin-right:auto;color:var(--bad)">Dar de baja</button>`:''}<button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="vOk">Guardar unidad</button>`);
    const calc=()=>{const g=+d.q('#vL').value*+d.q('#vW').value*+d.q('#vH').value/1000,u=+d.q('#vUtil').value||100;d.q('#vGeo').value=g?fmt.n(g)+' L':'—';d.q('#vVol').value=g?fmt.n(g*u/100)+' L':'—';};
    ['#vL','#vW','#vH','#vUtil'].forEach(s=>d.q(s).oninput=calc);calc();
    d.q('#vOk').onclick=()=>P.ocupado(d.q('#vOk'),async()=>{const n=s=>parseFloat(d.q(s).value);
      if(!d.q('#vName').value.trim()||!(n('#vKml')>0)||!(n('#vL')>0)||!(n('#vW')>0)||!(n('#vH')>0)||!(n('#vKg')>0))return toast('Complete los campos marcados con *');
      const L=n('#vL'),W=n('#vW'),H=n('#vH'),u=Math.max(1,Math.min(100,n('#vUtil')||100));
      const body={name:d.q('#vName').value.trim(),plate:d.q('#vPlate').value.trim(),brand:d.q('#vBrand').value.trim(),model:d.q('#vModel').value.trim(),model_year:d.q('#vYear').value||null,
        km_per_liter:n('#vKml'),cargo_length_cm:L,cargo_width_cm:W,cargo_height_cm:H,max_volume_cm3:L*W*H*u/100,max_weight_kg:n('#vKg'),fuel_type:d.q('#vFuel').value,
        doors:['rear',...(d.q('#vDL').checked?['left']:[]),...(d.q('#vDR').checked?['right']:[])],insurance_annual_mxn:n('#vIns')||0,depreciation_monthly_mxn:n('#vDep')||0,maintenance_per_km_mxn:n('#vMnt')||0};
      const r=v?await API.put(`/api/catalog/vehicles/${v.id}`,body):await API.post('/api/catalog/vehicles',body);
      const doc=await cfg(`${v?'Cambio':'Alta'} de flota · ${r.name}`,v?'editar':'crear','vehiculo',`${r.name} · ${L}×${W}×${H} cm · ${body.max_weight_kg} kg · ${P.COMB[body.fuel_type]}`);
      d.close();await P.recargar(true);P.route();toast(`Unidad guardada · ${doc.folio}`);});
    if(v)d.q('#vDel').onclick=()=>P.ocupado(d.q('#vDel'),async()=>{if(!confirm(`¿Dar de baja ${v.name}? Sus corridas anteriores se conservan.`))return;
      await API.del(`/api/catalog/vehicles/${v.id}`);const doc=await cfg(`Baja de flota · ${v.name}`,'borrar','vehiculo',v.name);d.close();await P.recargar(true);P.route();toast(`Baja registrada · ${doc.folio}`);});}

  function formOperario(o){
    const d=P.drawer(o?'Editar operario':'Nuevo operario',`${o?`<div class="op-card">${P.avatar(o,120)}${botonCarga('operario',o.id,o.photo,o.photo?'Cambiar foto':'Cargar foto')}<small class="muted">${ESPEC.operario}</small></div>`:'<p class="muted" style="margin:0;font-size:13px">La foto se carga después de guardar el operario.</p>'}
      <div class="grid2">${P.fld('oName','Nombre*','',o?.name||'')}${P.fld('oPhone','Celular (WhatsApp)','type="tel"',o?.phone||'')}
       ${P.fld('oEmer','Número de emergencia','type="tel" placeholder="Familiar o contacto"',o?.emergency||'')}${P.fld('oNss','Número de Seguro Social (NSS)','inputmode="numeric" maxlength="11" placeholder="11 dígitos"',o?.nss||'')}
       <div class="field"><label class="lbl" for="oBlood">Tipo de sangre</label><select id="oBlood">${SANGRE.map(x=>`<option value="${x}" ${(o?.blood||'')===x?'selected':''}>${x||'—'}</option>`).join('')}</select></div>
       ${P.fld('oDay','Costo por jornada (MXN)','type="number" min="0" step=".01"',o?.day??0)}${P.fld('oHour','Costo por hora (MXN)','readonly','$0.00')}</div>
      <p class="muted" style="margin:0;font-size:13px">Jornada estándar de 8 horas: el costo de cada ruta se calcula por las horas en ruta. El NSS y el tipo de sangre son datos personales sensibles: sólo los ve quien tiene acceso a este equipo.</p>`,
      `${o?`<button class="btn" type="button" id="oDel" style="margin-right:auto;color:var(--bad)">Dar de baja</button>`:''}<button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="oOk">Guardar operario</button>`);
    const calc=()=>{d.q('#oHour').value=fmt.mxn((+d.q('#oDay').value||0)/8);};d.q('#oDay').oninput=calc;calc();
    if(o){const inp=d.w.querySelector('[data-img]');inp.onchange=async()=>{try{const data=await leerImagen(inp);await API.post(`/api/catalog/operators/${o.id}/foto`,{data});d.close();await P.recargar(true);P.route();toast('Foto cargada');}catch(e){toast(e.message);}};}
    d.q('#oOk').onclick=()=>P.ocupado(d.q('#oOk'),async()=>{const name=d.q('#oName').value.trim();if(!name)return toast('El nombre es obligatorio');
      const day=+d.q('#oDay').value||0,body={name,phone:d.q('#oPhone').value.trim(),cost_per_day_mxn:day,cost_per_hour_mxn:day/8,emergency_phone:d.q('#oEmer').value.trim(),
        nss:d.q('#oNss').value.trim(),blood_type:d.q('#oBlood').value};
      o?await API.put(`/api/catalog/operators/${o.id}`,body):await API.post('/api/catalog/operators',body);
      const doc=await cfg(`${o?'Cambio':'Alta'} de operario · ${name}`,o?'editar':'crear','operario',name);d.close();await P.recargar(true);P.route();toast(`Operario guardado · ${doc.folio}`);});
    if(o)d.q('#oDel').onclick=()=>P.ocupado(d.q('#oDel'),async()=>{if(!confirm(`¿Dar de baja a ${o.name}?`))return;await API.del(`/api/catalog/operators/${o.id}`);
      const doc=await cfg(`Baja de operario · ${o.name}`,'borrar','operario',o.name);d.close();await P.recargar(true);P.route();toast(`Baja registrada · ${doc.folio}`);});}

  function unidades(q){const F=P.FLEET,open=+(q.get('v')||(F[0]&&F[0].id)),admin=P.puede('admin');
    if(!F.length){$('#cfg').innerHTML=P.vacio('Todavía no hay unidades','Dé de alta cada vehículo con las medidas interiores de su caja, su carga máxima, su rendimiento y su combustible.',
      admin?`<button class="btn primary" id="addV">${ico('plus')} Nueva unidad</button>`:'');if(admin)$('#addV').onclick=()=>formVehiculo(null);return;}
    $('#cfg').innerHTML=`<div class="card"><div class="card-h"><h2>${F.length} unidades</h2><span class="sp"></span>${admin?`<button class="btn primary sm" id="addV">${ico('plus')} Unidad</button>`:''}</div>
     <div class="acc">${F.map(v=>{const vol=v.cargo[0]*v.cargo[1]*v.cargo[2]/1e6;return `<details class="acc-i" name="flota" data-v="${v.id}" ${v.id===open?'open':''}>
      <summary><span class="acc-th">${v.img?`<img src="${v.img}" alt="">`:ico('flota')}</span><span class="acc-t"><b>${esc(v.name)}</b><small>${esc([v.brand,v.model,v.year].filter(Boolean).join(' '))}${v.plate?` · placa ${esc(v.plate)}`:''} · ${P.COMB[v.fuel]}</small></span>
       <span class="acc-c num">${v.cargo.map(x=>fmt.n(x)).join('×')} cm</span><span class="acc-c num">${fmt.n(vol,1)} m³</span><span class="acc-c num">${fmt.n(v.kg)} kg</span><span class="acc-c num">${v.kml} km/L</span><span class="chev">${ico('chev')}</span></summary>
      <div class="acc-b"><div class="acc-g"><figure class="plate unidad-img">${vistaUnidad(v)}
        <figcaption><b>${esc(v.name)}</b><span class="row" style="gap:6px">${admin?botonCarga('unidad',v.id,v.img,v.img?'Cambiar imagen':'Cargar imagen')+botonModelo(v.id,!!v.m3d)
          +(v.m3d?`<button class="btn link sm" type="button" data-sinmodelo="${v.id}">Quitar modelo 3D</button>`:''):''}</span></figcaption>
        ${admin&&!v.m3d?`<p class="muted m3d-f">Modelo 3D: ${ESPEC3D}</p>`:''}</figure>
       <div class="spec"><dl>${[['Nombre',v.name],['Marca y modelo',[v.brand,v.model].filter(Boolean).join(' ')||'—'],['Año',v.year||'—'],['Placa',v.plate||'—'],['Combustible',P.COMB[v.fuel]+' · '+fmt.mxn(P.precioDe(v))+'/L'],['Caja de carga (interior)',v.cargo.map(x=>fmt.n(x)).join(' × ')+' cm'],
          ['Volumen utilizable',fmt.n(v.maxvol/1e6,2)+' m³ ('+v.util+' %)'],['Carga máxima',fmt.n(v.kg)+' kg'],['Rendimiento',v.kml+' km/L'],['Puertas de la caja',v.doors.map(x=>DOORS[x]).join(' · ')],['Costo fijo por día',fmt.mxn(v.insurance/365+v.depreciation/30)]]
          .map(([k,x])=>`<dt>${k}</dt><dd>${esc(x)}</dd>`).join('')}</dl>${admin?`<div class="row"><button class="btn" data-ed="${v.id}">Editar datos de la unidad</button></div>`:''}</div></div></div></details>`;}).join('')}</div></div>`;
    montarModelos();
    if(admin){$('#addV').onclick=()=>formVehiculo(null);$$('[data-ed]').forEach(b=>b.onclick=()=>formVehiculo(F.find(x=>x.id==b.dataset.ed)));enlazarCargas();enlazarModelos();}
    if(q.get('v'))setTimeout(()=>$(`.acc-i[data-v="${open}"]`)?.scrollIntoView({block:'nearest'}),0);}

  function operarios(){const O=P.OPS,admin=P.puede('admin');
    if(!O.length){$('#cfg').innerHTML=P.vacio('Todavía no hay operarios','Registre a cada operario con su celular, su número de emergencia y su costo por jornada; después cargue su foto.',
      admin?`<button class="btn primary" id="addO">${ico('plus')} Nuevo operario</button>`:'');if(admin)$('#addO').onclick=()=>formOperario(null);return;}
    $('#cfg').innerHTML=`<div class="card"><div class="card-h"><h2>${O.length} operarios</h2><span class="muted" style="font-size:13px">Pase el cursor sobre un operario para ver su foto</span><span class="sp"></span>${admin?`<button class="btn primary sm" id="addO">${ico('plus')} Operario</button>`:''}</div>
     <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Operario</th><th>Celular</th><th>Emergencia</th><th>NSS</th><th>Sangre</th><th class="r">Jornada</th><th>Contacto</th><th></th></tr></thead><tbody>
     ${O.map(o=>`<tr class="${admin?'click':''} op-row" data-op="${o.id}"><td><span class="op-who"><span class="op-mini">${P.avatar(o,36)}</span><b>${esc(o.name)}</b>
        <span class="op-pop" role="tooltip">${P.avatar(o,150)}<b>${esc(o.name)}</b><span class="num">${esc(o.phone||'sin celular')}</span><small>${o.blood?'Sangre '+esc(o.blood)+' · ':''}emergencia ${esc(o.emergency||'—')}</small></span></span></td>
      <td class="num">${esc(o.phone)}</td><td class="num">${esc(o.emergency||'—')}</td><td class="num">${o.nss?esc(o.nss.slice(0,4))+'·······':'—'}</td><td>${esc(o.blood||'—')}</td><td class="r num">${fmt.mxn(o.day)}</td>
      <td>${o.phone?`<a class="btn sm wa" href="${P.waLink(o)}" target="_blank" rel="noopener" data-stop>${P.WA} WhatsApp</a>`:'<span class="muted">—</span>'}</td><td class="r">${admin?'<button class="btn link sm" type="button">Editar</button>':''}</td></tr>`).join('')}</tbody></table></div></div>`;
    if(admin){$('#addO').onclick=()=>formOperario(null);$$('[data-op]').forEach(tr=>tr.onclick=e=>{if(e.target.closest('[data-stop]'))return;formOperario(O.find(x=>x.id==tr.dataset.op));});}}

  function combustible(){const F=P.D.fuel,admin=P.puede('admin');
    $('#cfg').innerHTML=`<section class="card" style="max-width:980px;margin-bottom:var(--sp-4)"><div class="card-h"><h2>Combustibles</h2><span class="muted" style="font-size:13px">Cada unidad usa el precio de su combustible.</span></div>
     <div class="card-b" style="display:flex;flex-direction:column;gap:var(--sp-3)">
      <div class="field"><span class="lbl">Origen de los precios</span><div class="chk"><label><input type="radio" name="fm" value="auto" ${F.mode==='auto'?'checked':''} ${admin?'':'disabled'}> Automático (CRE, con manual de respaldo)</label><label><input type="radio" name="fm" value="manual" ${F.mode==='manual'?'checked':''} ${admin?'':'disabled'}> Manual</label></div></div>
      <table class="tbl"><thead><tr><th>Combustible</th><th class="r">Precio vigente</th><th>Origen</th><th class="r">Precio manual (MXN/L)</th><th class="r">Unidades</th></tr></thead><tbody>
       ${Object.entries(P.COMB).map(([k,l])=>`<tr><td><b>${l}</b></td><td class="r num">${fmt.mxn(F.prices?.[k]??0)}</td><td>${(F.sources?.[k]||'manual')==='auto'?'<span class="st ok">CRE</span>':'<span class="st mute">Manual</span>'}</td>
        <td class="r"><input class="num" type="number" min="1" max="200" step="0.01" data-mp="${k}" value="${F.manual_prices?.[k]??''}" style="width:110px" ${admin?'':'disabled'}></td><td class="r num">${P.FLEET.filter(v=>v.fuel===k).length}</td></tr>`).join('')}</tbody></table>
      ${admin?`<div class="row"><button class="btn primary" type="button" id="fs">Guardar precios</button><button class="btn" type="button" id="fr">Actualizar de la CRE ahora</button></div>`:''}
      <p class="muted" style="margin:0;font-size:12px">En automático, el servidor local descarga la lista pública de precios de la Comisión Reguladora de Energía y usa la mediana de las estaciones cercanas al centro de distribución (requiere internet). Si un tipo no aparece, se usa su precio manual.</p></div></section>
     <section class="card" style="max-width:980px"><div class="card-h"><h2>Combustible de cada unidad</h2></div>
      ${P.FLEET.length?`<table class="tbl"><tbody>${P.FLEET.map(v=>`<tr><td><b>${esc(v.name)}</b><div class="muted" style="font-size:12px">${esc([v.brand,v.model].filter(Boolean).join(' '))} · ${v.kml} km/L</div></td>
        <td><select data-vf="${v.id}" ${admin?'':'disabled'}>${Object.entries(P.COMB).map(([k,l])=>`<option value="${k}" ${v.fuel===k?'selected':''}>${l}</option>`).join('')}</select></td><td class="r num">${fmt.mxn(P.precioDe(v))}/L</td></tr>`).join('')}</tbody></table>`:'<div class="card-b muted">Sin unidades.</div>'}</section>`;
    if(!admin)return;
    $('#fs').onclick=()=>P.ocupado($('#fs'),async()=>{const mp={};$$('[data-mp]').forEach(i=>{if(i.value)mp[i.dataset.mp]=+i.value;});
      await API.put('/api/settings/fuel',{mode:$('[name=fm]:checked').value,manual_prices:mp});await cfg('Cambio de combustibles','editar','ajuste',`${$('[name=fm]:checked').value} · ${Object.entries(mp).map(([k,v])=>`${k} ${v}`).join(', ')}`);
      await P.recargar(true);P.route();toast('Precios guardados');});
    $('#fr').onclick=()=>P.ocupado($('#fr'),async()=>{await API.post('/api/settings/fuel/refresh',{});await P.recargar(true);P.route();toast('Precios actualizados de la CRE');});
    $$('[data-vf]').forEach(s=>s.onchange=()=>P.ocupado(s,async()=>{const v=P.FLEET.find(x=>x.id==s.dataset.vf);await API.put(`/api/catalog/vehicles/${v.id}`,cuerpoVehiculo(v,{fuel_type:s.value}));
      await cfg(`Combustible de ${v.name}`,'editar','vehiculo',`${v.name} · ${P.COMB[s.value]}`);await P.recargar(true);P.route();toast(`${v.name}: ${P.COMB[s.value]}`);}));}

  function jornada(){const J=P.JORNADA,admin=P.puede('admin');
    $('#cfg').innerHTML=`<section class="card" style="max-width:860px"><div class="card-h"><h2>Jornada de reparto</h2><span class="muted" style="font-size:13px">Horarios por parada y costo del operario por horas en ruta.</span></div>
     <div class="card-b" style="display:flex;flex-direction:column;gap:var(--sp-4)">
      <div class="grid2">${P.fld('jS','Inicio de la jornada de los operarios','type="time" step="300"',hhmm(J.depart_min))}${P.fld('jR','Fin de la jornada (regreso a más tardar)','type="time" step="300"',hhmm(J.return_min))}
       ${P.fld('jV','Velocidad promedio de reparto (km/h)','type="number" min="5" max="90" step="1"',J.speed_kmh)}${P.fld('jT','Tiempo de servicio por omisión (min)','type="number" min="0" max="120" step="1"',J.service_min)}</div>
      <div class="note">La hora de salida de las rutas se elige en Optimizar, junto con las unidades (por omisión, el inicio de la jornada). El mapa local guarda distancias, no velocidades ni tráfico: el tiempo de viaje se estima como distancia ÷ velocidad promedio.</div>
      ${admin?'<div class="row"><button class="btn primary" type="button" id="jOk">Guardar jornada</button></div>':''}</div></section>`;
    if(!admin){$$('#cfg input').forEach(i=>i.disabled=true);return;}
    $('#jOk').onclick=()=>P.ocupado($('#jOk'),async()=>{const body={depart_min:toMin($('#jS').value),return_min:toMin($('#jR').value),speed_kmh:+$('#jV').value,service_min:+$('#jT').value};
      await API.put('/api/settings/jornada',body);await cfg('Cambio de jornada','editar','ajuste',`${$('#jS').value}–${$('#jR').value} · ${body.speed_kmh} km/h`);await P.recargar(true);P.route();toast('Jornada guardada');});}

  /* Usuarios: sólo consulta. Las cuentas se crean, cambian y desactivan con la herramienta del implementador
     (implementador usuario / restablecer), que deja cada cambio en la bitácora. */
  function usuarios(){const U=P.D.usuarios.filter(u=>u.active);
    $('#cfg').innerHTML=`<div class="card"><div class="card-h"><h2>${U.length} usuarios activos</h2><span class="sp"></span><span class="muted" style="font-size:13px">Las altas, cambios y bajas de cuentas las hace el implementador.</span></div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Usuario</th><th>Nombre</th><th>Rol</th><th>Correo</th><th>Estado</th></tr></thead><tbody>
      ${U.map(u=>`<tr><td class="num"><b>${esc(u.username)}</b></td><td>${esc(u.name)}</td><td>${esc(u.role_txt)}</td><td>${esc(u.email||'—')}</td>
        <td>${u.must_change?'<span class="st warn">Debe cambiar contraseña</span>':'<span class="st ok">Activo</span>'}</td></tr>`).join('')||'<tr><td colspan="5" class="empty">Sin usuarios activos.</td></tr>'}</tbody></table></div></div>`;}

  P.VIEWS.flota=function(q){const sub=q.get('sub')||'unidades',tabs=[['unidades','Unidades'],['operadores','Operarios'],['combustible','Combustible'],['jornada','Jornada']];
    if(P.puede('admin'))tabs.push(['usuarios','Usuarios']);
    $('#page').innerHTML=P.subtabs(tabs,sub).replace(/<\/div>$/,`<span class="sub-x num">${P.FLEET.length} unidades · ${P.OPS.length} operarios · ${hhmm(P.JORNADA.depart_min)}–${hhmm(P.JORNADA.return_min)}</span></div>`)+'<div id="cfg"></div>';
    P.bindSub('flota');({unidades,operadores:operarios,combustible,jornada,usuarios:P.puede('admin')?usuarios:unidades}[sub]||unidades)(q);};
})();
