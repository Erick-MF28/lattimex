/* Comercial Planner v2.0 · 01 Guías: operaciones (instancias) desde un CEDIS, guías con varios paquetes y ventana de entrega, CSV. */
(function(){
  'use strict';
  const {$,$$,esc,fmt,ico,toast,hhmm,toMin,twTxt}=P;
  const API=window.LtxApi;

  /* ---------- CSV: lector tolerante (comas o punto y coma, comillas) y validación por fila ---------- */
  const norm=s=>String(s||'').trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/\s+/g,'_');
  function parseCSV(txt){txt=txt.replace(/^﻿/,'');const sep=(txt.split('\n')[0].match(/;/g)||[]).length>(txt.split('\n')[0].match(/,/g)||[]).length?';':',';
    const rows=[];let row=[],cur='',q=false;
    for(let i=0;i<txt.length;i++){const c=txt[i];
      if(q){if(c==='"'&&txt[i+1]==='"'){cur+='"';i++;}else if(c==='"')q=false;else cur+=c;}
      else if(c==='"')q=true;else if(c===sep){row.push(cur);cur='';}else if(c==='\n'||c==='\r'){if(c==='\r'&&txt[i+1]==='\n')i++;row.push(cur);cur='';if(row.some(x=>x.trim()))rows.push(row);row=[];}else cur+=c;}
    row.push(cur);if(row.some(x=>x.trim()))rows.push(row);return rows;}
  const si=v=>['si','sí','s','1','true','x','yes'].includes(norm(v));
  /* Auditoría 26-nov: número con punto o coma decimal; cualquier otro texto es NaN (antes parseFloat tomaba «40,5» como 40
     y «12abc» como 12). Hora HH:MM de 00:00 a 24:00. Mismas reglas que el servidor, para marcar la fila y no fallar al guardar. */
  const num=x=>{const t=String(x??'').trim().replace(',','.');const n=Number(t);return /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(t)&&Number.isFinite(n)?n:NaN;};
  const horaOk=t=>/^\d{1,2}:[0-5]\d$/.test(t)&&toMin(t)<=1440;
  /* Una fila = una guía con su primer paquete. Las filas siguientes que sólo traen medidas (sin destinatario, referencia
     ni coordenadas) son más paquetes de la guía de arriba. peso_kg es por paquete; cantidad repite el paquete. */
  function guiasDeCSV(txt){const rows=parseCSV(txt);if(rows.length<2)return {guias:[],errores:['El archivo no tiene filas de datos.']};
    const h=rows[0].map(norm),col=(...ks)=>{for(const k of ks){const i=h.indexOf(k);if(i>=0)return i;}return -1;};
    const C={g:col('referencia','guia','numero_de_guia','tracking','tracking_code'),d:col('destinatario','cliente','nombre'),t:col('telefono','tel','celular'),a:col('direccion','domicilio'),
      lat:col('latitud','lat'),lng:col('longitud','lng','lon'),dim:col('dimensiones_cm','dimensiones','medidas_cm'),l:col('largo_cm','largo'),w:col('ancho_cm','ancho'),hh:col('alto_cm','alto'),
      kg:col('peso_kg','peso'),q:col('cantidad','piezas','qty'),ds:col('descripcion','paquete','producto'),fr:col('fragil'),ap:col('apilable'),ve:col('vertical'),vi:col('ventana_inicio','desde'),vf:col('ventana_fin','hasta'),sv:col('servicio_min','servicio')};
    const guias=[],errores=[];let ultima=null;
    rows.slice(1).forEach((r,k)=>{const fila=k+2,v=i=>i>=0?String(r[i]??'').trim():'';
      const dims=v(C.dim)?v(C.dim).toLowerCase().split(/[x×*]/).map(num):[num(v(C.l)),num(v(C.w)),num(v(C.hh))];
      const kg=num(v(C.kg)),qty=v(C.q)?(/^\d+$/.test(v(C.q))?parseInt(v(C.q),10):NaN):1;
      const pk={description:v(C.ds),length_cm:dims[0],width_cm:dims[1],height_cm:dims[2],weight_kg:kg,quantity:qty,fragile:si(v(C.fr)),stackable:C.ap<0||!v(C.ap)?true:si(v(C.ap)),keep_upright:si(v(C.ve))};
      const pkOk=()=>{if(dims.length!==3||!dims.every(x=>x>=0.01&&x<=100000)){errores.push(`Fila ${fila}: medidas inválidas (use 40x30x20 o largo/ancho/alto en cm).`);return false;}
        if(!(kg>0&&kg<=1000000)){errores.push(`Fila ${fila}: peso inválido.`);return false;}if(!(qty>=1&&qty<=500)){errores.push(`Fila ${fila}: cantidad inválida (entero de 1 a 500).`);return false;}return true;};
      const continuacion=!v(C.lat)&&!v(C.lng)&&!v(C.d)&&!v(C.g)&&!v(C.a);
      if(continuacion){if(!ultima){errores.push(`Fila ${fila}: paquete sin guía arriba.`);return;}if(pkOk()){
          if(ultima.packages.reduce((n,p)=>n+p.quantity,qty)<=500){ultima.packages.push(pk);return;}
          errores.push(`Fila ${fila}: la guía supera 500 paquetes.`);
        }
        guias.pop();ultima=null;return;}
      ultima=null;
      const lat=num(v(C.lat)),lng=num(v(C.lng));const vi=v(C.vi),vf=v(C.vf),sv=v(C.sv)?num(v(C.sv)):null;
      if(!v(C.lat)||!v(C.lng)){errores.push(`Fila ${fila}: sin latitud o longitud (la geocodificación de direcciones es un módulo de implementación aparte).`);return;}
      if(!(lat>=-90&&lat<=90&&lng>=-180&&lng<=180)){errores.push(`Fila ${fila}: coordenadas inválidas (latitud −90 a 90, longitud −180 a 180; ¿están invertidas?).`);return;}
      if(!pkOk())return;
      if(!!vi!==!!vf){errores.push(`Fila ${fila}: indique ventana_inicio y ventana_fin, o ninguna.`);return;}
      if(vi&&(!horaOk(vi)||!horaOk(vf))){errores.push(`Fila ${fila}: ventana con hora inválida (use HH:MM, de 00:00 a 24:00).`);return;}
      if(vi&&toMin(vf)<=toMin(vi)){errores.push(`Fila ${fila}: la ventana termina antes de empezar.`);return;}
      if(sv!==null&&!(sv>=0&&sv<=480)){errores.push(`Fila ${fila}: servicio_min inválido (0 a 480 minutos).`);return;}
      ultima={tracking_code:v(C.g),recipient_name:v(C.d),phone:v(C.t),address:v(C.a),lat,lng,packages:[pk],
        tw_start:vi||null,tw_end:vf||null,service_min:sv};guias.push(ultima);});
    return {guias,errores};}
  const PLANTILLA='referencia,destinatario,telefono,direccion,latitud,longitud,descripcion,dimensiones_cm,peso_kg,cantidad,fragil,apilable,vertical,ventana_inicio,ventana_fin,servicio_min\n'+
    'PED-1001,Ferreteria Panchita,4420000000,Calle 1 Centro,20.5888,-100.3899,Caja herraje,40x30x20,5.2,2,no,si,no,09:00,13:00,10\n'+
    ',,,,,,Tubo PTR,600x10x10,12,4,no,si,no,,,\n'+
    'PED-1002,Otro cliente,4420000001,Av. 2,20.6010,-100.4012,Caja,30x20x15,2.1,1,no,si,no,,,\n';
  const descargarPlantilla=()=>{const a=document.createElement('a');a.href='data:text/csv;charset=utf-8,'+encodeURIComponent(PLANTILLA);a.download='plantilla_guias_comercial_planner.csv';a.click();};
  P.parseCSV=parseCSV;P.guiasDeCSV=guiasDeCSV;

  /* ---------- carga del archivo y registro de folios IMP + ARC ---------- */
  async function registrarImportacion(opeFolio,nombre,txt,filas,errores){
    const imp=await P.nuevoDoc('IMP',{parent:opeFolio,title:nombre,summary:{filas,advertencias:errores.length}});
    await API.post('/api/registro/archivos',{kind:'csv_importado',filename:nombre,content:txt,linked:imp.folio});
    P.audit('importar','guia',imp.folio,`${filas} filas · ${errores.length} con error`);
    if(errores.length)P.aviso({ch:'app',sev:'aviso',title:`Importación con ${errores.length} fila(s) omitida(s)`,body:errores.slice(0,3).join(' '),folio:imp.folio});
    return imp;}
  function leerArchivo(input){return new Promise((res,rej)=>{const f=input.files[0];if(!f)return rej(new Error('Elija un archivo CSV'));const r=new FileReader();r.onload=()=>res({nombre:f.name,txt:String(r.result)});r.onerror=()=>rej(new Error('No se pudo leer el archivo'));r.readAsText(f,'utf-8');});}
  const resumenCSV=(box,{guias,errores})=>{box.innerHTML=`<div class="note ${errores.length?'warn-note':''}"><b>${guias.length} guías válidas</b>${errores.length?` · ${errores.length} filas con error:<br>${errores.slice(0,8).map(esc).join('<br>')}${errores.length>8?'<br>…':''}`:''}${guias.filter(g=>g.tw_start).length?`<br>${guias.filter(g=>g.tw_start).length} con ventana de entrega.`:''}</div>`;};

  function nuevaOperacion(){const prev=P.D.instances[0],C=P.CEDIS||[],ult=C.find(c=>c.name===prev?.depot_name)||C[0];
    const manual=(oculto)=>`<div id="opManual" ${oculto?'hidden':''}>${P.fld('opCedis','Nombre del centro*','',C.length?'':prev?.depot_name||'CEDIS')}${P.fld('opDir','Dirección de referencia','',C.length?'':prev?.depot_address||'')}
      <div class="grid2">${P.fld('opLat','Latitud del centro*','inputmode="decimal"',C.length?'':prev?.depot_lat??'')}${P.fld('opLng','Longitud del centro*','inputmode="decimal"',C.length?'':prev?.depot_lng??'')}</div></div>`;
    const d=P.drawer('Nueva operación',`${P.fld('opNombre','Nombre*','placeholder="Entregas 24 de noviembre"')}
      ${C.length?`<div class="field"><label class="lbl" for="opSel">Centro de distribución (CEDIS)*</label><select id="opSel">${C.map(c=>`<option value="${c.id}" ${c.id===ult?.id?'selected':''}>${esc(c.name)}</option>`).join('')}<option value="otro">Otra ubicación (capturar)</option></select></div>
        <div class="note" id="opInfo"></div>${manual(true)}`
        :`${manual(false)}<div class="note">Para elegir el centro de una lista, el implementador da de alta los CEDIS con <code>implementador cedis</code>.</div>`}
      <div class="form-sec">Guías (opcional)</div><div class="field"><label class="lbl" for="opCsv">Archivo CSV</label><input type="file" id="opCsv" accept=".csv,text/csv"></div>
      <button class="btn sm" type="button" id="opTpl">${ico('down')} Descargar plantilla CSV</button><div id="opRes"></div>
      <p class="muted" style="font-size:13px;margin:0">Puede crearla vacía y agregar las guías a mano o importar el CSV después. Cada guía recibe su folio G-${esc(P.D.plaza||'QRO')}-DDMMAA-NNNNN; la referencia del cliente es libre y se puede repetir.</p>`,
      `<button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="opOk">Crear operación</button>`);
    const sel=()=>C.find(c=>String(c.id)===d.q('#opSel')?.value)||null;
    const info=()=>{if(!C.length)return;const c=sel();d.q('#opManual').hidden=!!c;d.q('#opInfo').hidden=!c;
      if(c)d.q('#opInfo').innerHTML=`<b>${esc(c.name)}</b>${c.address?` · ${esc(c.address)}`:''}<br><span class="num muted">${(+c.lat).toFixed(5)}, ${(+c.lng).toFixed(5)}</span>${P.fueraDeMapa(+c.lat,+c.lng)?'<br><span class="st warn">Fuera del mapa descargado</span>':''}`;};
    if(C.length){d.q('#opSel').onchange=info;info();}
    let parsed=null,archivo=null;d.q('#opTpl').onclick=descargarPlantilla;
    d.q('#opCsv').onchange=async()=>{try{archivo=await leerArchivo(d.q('#opCsv'));parsed=guiasDeCSV(archivo.txt);resumenCSV(d.q('#opRes'),parsed);}catch(e){toast(e.message);}};
    d.q('#opOk').onclick=()=>P.ocupado(d.q('#opOk'),async()=>{const nombre=d.q('#opNombre').value.trim(),c=sel();
      const dep=c?{depot_name:c.name,depot_address:c.address||'',depot_lat:+c.lat,depot_lng:+c.lng}
        :{depot_name:d.q('#opCedis').value.trim()||'CEDIS',depot_address:d.q('#opDir').value.trim(),depot_lat:parseFloat(d.q('#opLat').value),depot_lng:parseFloat(d.q('#opLng').value)};
      if(!nombre||!isFinite(dep.depot_lat)||!isFinite(dep.depot_lng))return toast('Complete el nombre y el centro de distribución');const guias=parsed?parsed.guias:[];
      const inst=await API.post('/api/instances',{name:nombre,...dep,guides:guias});
      const ope=await P.nuevoDoc('OPE',{title:nombre,instance_id:inst.id,summary:{guias:guias.length,cedis:dep.depot_name,origen:archivo?'csv':'manual'}});
      P.audit('crear','operacion',ope.folio,`${dep.depot_name} · ${archivo?`${guias.length} guías del CSV`:'operación manual'}`);
      if(archivo)await registrarImportacion(ope.folio,archivo.nombre,archivo.txt,guias.length,parsed.errores);
      await API.put('/api/planning-state',{active_instance_id:inst.id});d.close();await P.recargar();toast(`Operación creada · ${ope.folio}`);P.route();});}

  /* guías de la operación activa → carga útil del servidor (update_instance reemplaza la lista completa) */
  const guiaExistente=g=>({id:g.db});
  /* Edición a mano (alta, cambio o baja de guías): folio ED ligado a la operación. */
  async function guardarGuias(O,lista,accion,detalle,ed=true){
    await API.put(`/api/instances/${O.id}`,{revision:O.revision,name:O.name,depot_name:O.depot.name,depot_address:O.depot.addr,depot_lat:O.depot.lat,depot_lng:O.depot.lng,guides:lista});
    let folio=P.CTX.ope;if(ed){const d=await P.nuevoDoc('ED',{parent:P.CTX.ope,title:`${{crear:'Alta',editar:'Cambio',borrar:'Baja'}[accion]||'Edición'} de guía · ${detalle}`,instance_id:O.id,summary:{accion,guia:detalle}});folio=d.folio;}
    P.audit(accion,'guia',folio,detalle);await P.recargar(true);P.route();return folio;}

  const filaPaq=p=>`<div class="paq"><div class="paq-1">
      <label><span class="lbl">Descripción</span><input data-p="desc" value="${esc(p?.desc||'')}" placeholder="Caja, tubo, atado…"></label>
      <label><span class="lbl">Medidas cm*</span><input data-p="dims" value="${p?p.dims.join('x'):''}" placeholder="40x30x20"></label>
      <label><span class="lbl">Kg c/u*</span><input data-p="kg" type="number" min=".001" step=".001" value="${p?.kg??''}"></label>
      <label><span class="lbl">Cantidad</span><input data-p="qty" type="number" min="1" max="500" step="1" value="${p?.qty??1}"></label></div>
    <div class="paq-2 chk"><label><input data-p="fr" type="checkbox" ${p?.fragile?'checked':''}> Frágil</label><label><input data-p="ap" type="checkbox" ${!p||p.stackable?'checked':''}> Apilable</label>
      <label><input data-p="ve" type="checkbox" ${p?.upright?'checked':''}> Vertical</label><button class="btn link sm" type="button" data-pdel>${ico('trash')} Quitar paquete</button></div></div>`;
  function formGuia(g){const O=P.OPE,tw=g?.tw;
    const d=P.drawer(g?`Editar guía ${esc(g.id)}`:'Agregar guía',`${g?`<div class="lbl">Folio de la guía</div><div class="num" style="font-size:18px;font-weight:700">${esc(g.id)}</div>`:`<p class="muted" style="margin:0;font-size:13px">El folio G-${esc(P.D.plaza||'QRO')}-DDMMAA-NNNNN lo asigna el sistema al guardar.</p>`}
      <div class="grid2">${P.fld('gCode','Referencia del cliente (opcional, se puede repetir)','placeholder="Ferretería Panchita, pedido 1001…"',g?.ref||'')}${P.fld('gName','Destinatario','',g?.name||'')}${P.fld('gPhone','Teléfono','type="tel"',g?.phone||'')}</div>
      ${P.fld('gAddr','Dirección','',g?.addr||'')}
      <div class="grid2">${P.fld('gLat','Latitud*','type="number" step="any"',g?.lat??'')}${P.fld('gLng','Longitud*','type="number" step="any"',g?.lng??'')}</div>
      <div class="form-sec">Paquetes</div>
      <div id="pkT">${(g?g.pk:[null]).map(filaPaq).join('')}</div>
      <div class="row" style="align-items:center;gap:var(--sp-3)"><button class="btn sm" type="button" id="pkAdd">${ico('plus')} Paquete</button><span class="muted num" id="pkSum" style="font-size:13px"></span></div>
      <div class="form-sec">Ventana de entrega</div>
      <div class="chk"><label><input type="radio" name="twMode" value="libre" ${tw?'':'checked'}> Cualquier hora</label><label><input type="radio" name="twMode" value="ventana" ${tw?'checked':''}> Sólo dentro de un horario</label></div>
      <div class="grid2" id="twBox" ${tw?'':'hidden'}>${P.fld('gTw0','Desde*','type="time" step="60"',tw?hhmm(tw[0]):'09:00')}${P.fld('gTw1','Hasta*','type="time" step="60"',tw?hhmm(tw[1]):'13:00')}</div><div>${P.fld('gSv','Servicio (min)','type="number" min="0" max="480"',g?.service??'')}</div>
      <p class="muted" style="margin:0;font-size:13px">La unidad puede llegar antes y esperar, pero debe empezar la entrega dentro del horario. Si con la flota no se alcanza, la guía se informa como no entregable.</p>`,
      `${g?`<button class="btn" type="button" id="gDel" style="margin-right:auto;color:var(--bad)">${ico('trash')} Quitar guía</button>`:''}<button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="gOk">${g?'Guardar guía':'Agregar guía'}</button>`);
    const tb=d.q('#pkT');
    const leer=()=>[...tb.querySelectorAll('.paq')].map(tr=>{const q=k=>tr.querySelector(`[data-p="${k}"]`);
      return {desc:q('desc').value.trim(),dims:q('dims').value.toLowerCase().split(/[x×*]/).map(num),kg:num(q('kg').value),qty:num(q('qty').value),
        fragile:q('fr').checked,stackable:q('ap').checked,upright:q('ve').checked};});
    const suma=()=>{const ps=leer().filter(p=>p.qty>0);const n=ps.reduce((a,p)=>a+p.qty,0),kg=ps.reduce((a,p)=>a+(p.kg||0)*p.qty,0);
      d.q('#pkSum').textContent=`${n} paquete${n===1?'':'s'} · ${fmt.n(kg,2)} kg`;};
    const enlazar=()=>{tb.querySelectorAll('[data-pdel]').forEach(b=>b.onclick=()=>{if(tb.children.length>1){b.closest('.paq').remove();suma();}else toast('La guía necesita al menos un paquete');});tb.querySelectorAll('input').forEach(i=>i.oninput=suma);};
    d.q('#pkAdd').onclick=()=>{tb.insertAdjacentHTML('beforeend',filaPaq(null));enlazar();suma();};enlazar();suma();
    const twOn=()=>d.w.querySelector('[name=twMode]:checked').value==='ventana';d.w.querySelectorAll('[name=twMode]').forEach(r=>r.onchange=()=>{d.q('#twBox').hidden=!twOn();});
    d.q('#gOk').onclick=()=>P.ocupado(d.q('#gOk'),async()=>{const lat=parseFloat(d.q('#gLat').value),lng=parseFloat(d.q('#gLng').value),pk=leer();
      if(!isFinite(lat)||!isFinite(lng))return toast('Indique latitud y longitud');
      const mal=pk.findIndex(p=>p.dims.length!==3||!p.dims.every(x=>x>=0.01&&x<=100000)||!(p.kg>0&&p.kg<=1000000)||!(Number.isInteger(p.qty)&&p.qty>=1&&p.qty<=500));
      if(mal>=0)return toast(`Paquete ${mal+1}: revise medidas (40x30x20), peso y cantidad`);
      let tw0=null,tw1=null;if(twOn()){tw0=toMin(d.q('#gTw0').value);tw1=toMin(d.q('#gTw1').value);if(!(tw1>tw0))return toast('La ventana debe terminar después de empezar');}
      const nueva={id:g?.db,tracking_code:d.q('#gCode').value.trim(),recipient_name:d.q('#gName').value.trim(),phone:d.q('#gPhone').value.trim(),address:d.q('#gAddr').value.trim(),lat,lng,notes:g?.notes||'',
        packages:pk.map(p=>({description:p.desc,length_cm:p.dims[0],width_cm:p.dims[1],height_cm:p.dims[2],weight_kg:p.kg,quantity:p.qty,fragile:p.fragile,stackable:p.stackable,keep_upright:p.upright})),
        tw_start:tw0,tw_end:tw1,service_min:d.q('#gSv').value!==''?parseFloat(d.q('#gSv').value):null};
      const lista=O.guides.map(guiaExistente);if(g)lista[lista.findIndex(x=>x.id===g.db)]=nueva;else lista.push(nueva);
      const ed=await guardarGuias(O,lista,g?'editar':'crear',g?g.id:(nueva.tracking_code||'guía nueva'));toast(`${g?'Guía guardada':'Guía agregada'} · ${ed}`);});
    if(g)d.q('#gDel').onclick=()=>P.ocupado(d.q('#gDel'),async()=>{if(!confirm(`¿Quitar la guía ${g.id} de la operación?`))return;
      const ed=await guardarGuias(O,O.guides.filter(x=>x.db!==g.db).map(guiaExistente),'borrar',g.id);toast(`Guía quitada · ${ed}`);});}

  function importarEnOperacion(){const O=P.OPE,d=P.drawer('Importar guías a esta operación',`<div class="field"><label class="lbl" for="iCsv">Archivo CSV</label><input type="file" id="iCsv" accept=".csv,text/csv"></div>
      <button class="btn sm" type="button" id="iTpl">${ico('down')} Descargar plantilla CSV</button><div id="iRes"></div>
      <div class="note">Columnas: <b>referencia</b> (libre, se puede repetir), <b>destinatario</b>, <b>telefono</b>, <b>direccion</b>, <b>latitud</b>, <b>longitud</b>, <b>descripcion</b>, <b>dimensiones_cm</b> (40x30x20) o <b>largo_cm/ancho_cm/alto_cm</b>, <b>peso_kg</b> (por paquete), <b>cantidad</b> y, opcionales, <b>fragil</b>, <b>apilable</b>, <b>vertical</b>, <b>ventana_inicio</b> y <b>ventana_fin</b> (HH:MM, ambas o ninguna) y <b>servicio_min</b>. <b>Varios paquetes en una guía:</b> deje en blanco referencia, destinatario, dirección y coordenadas en las filas siguientes y llene sólo los datos del paquete.</div>`,
      `<button class="btn" type="button" data-x>Cancelar</button><button class="btn primary" type="button" id="iOk">Agregar guías</button>`);
    let parsed=null,archivo=null;d.q('#iTpl').onclick=descargarPlantilla;
    d.q('#iCsv').onchange=async()=>{try{archivo=await leerArchivo(d.q('#iCsv'));parsed=guiasDeCSV(archivo.txt);resumenCSV(d.q('#iRes'),parsed);}catch(e){toast(e.message);}};
    d.q('#iOk').onclick=()=>P.ocupado(d.q('#iOk'),async()=>{if(!parsed||!parsed.guias.length)return toast('Elija un CSV con al menos una guía válida');
      await guardarGuias(O,[...O.guides.map(guiaExistente),...parsed.guias],'importar',`${parsed.guias.length} guías`,false);
      await registrarImportacion(P.CTX.ope,archivo.nombre,archivo.txt,parsed.guias.length,parsed.errores);d.close();await P.recargar(true);P.route();toast(`${parsed.guias.length} guías agregadas`);});}

  P.VIEWS.guias=function(q){const D=P.D,O=P.OPE;
    if(!D.instances.length){$('#page').innerHTML=P.ctxLine('ope')+P.vacio('Todavía no hay operaciones','Una operación es el conjunto de guías de un día de reparto. Créela vacía y agregue las guías a mano, o con un archivo CSV (la plantilla trae las columnas, incluida la ventana de entrega).',
      `<button class="btn primary" id="newOp">${ico('plus')} Nueva operación</button><button class="btn" id="tpl">${ico('down')} Plantilla CSV</button>`);
      $('#newOp').onclick=nuevaOperacion;$('#tpl').onclick=descargarPlantilla;return;}
    const gq=q.get('g')||'';
    const guides=O.guides.map((g,i)=>({k:i+1,g,id:g.id,ref:g.ref,name:g.name,addr:g.addr,dims:g.npk,paq:g.npk>1?`${g.npk} paquetes`:g.pk[0].dims.join('×'),kg:g.kg,tw:g.tw?g.tw[0]*10000+g.tw[1]:99999999,twt:twTxt(g),ok:!!g.phone}));
    $('#page').innerHTML=P.ctxLine('ope')+`<div style="display:grid;grid-template-columns:320px minmax(0,1fr);gap:var(--sp-4)" class="cfg-g">
      <div class="card"><div class="card-h"><h2>Operaciones</h2><span class="sp"></span><button class="btn sm" id="newOp">${ico('plus')} Nueva</button></div><ul class="list" style="max-height:calc(100vh - 230px);overflow:auto">${D.instances.map(i=>{const d=P.docOPE(i.id);return `<li class="ritem" tabindex="0" data-inst="${i.id}" aria-selected="${O&&i.id===O.id}" style="grid-template-columns:1fr auto"><span class="t">${esc(i.name)}</span><span class="num muted" style="font-size:12px">${i.guide_count}</span><span class="s" style="grid-column:1/3">${d?`<span class="folio">${d.folio}</span>`:''}${fmt.fecha(i.created_at)}</span></li>`;}).join('')}</ul></div>
      <div class="card"><div class="card-h"><h2>${esc(O.name)}</h2>${P.CTX.ope?`<span class="folio">${P.CTX.ope}</span>`:''}<span class="sp"></span>
       <input id="gq" type="search" placeholder="Filtrar guía, destinatario, dirección u hora" aria-label="Filtrar guías" class="search" value="${esc(gq)}">
       <button class="btn sm" id="imp">${ico('upload')} Importar CSV</button><button class="btn sm" id="addG">${ico('plus')} Guía</button></div>
       <div class="card-b" style="padding-bottom:0"><div class="row" style="gap:var(--sp-5)">${[['Guías',guides.length],['Paquetes',O.guides.reduce((a,g)=>a+g.npk,0)],['Volumen',fmt.n(O.guides.reduce((a,g)=>a+g.vol,0)/1000)+' L'],['Peso',fmt.n(O.guides.reduce((a,g)=>a+g.kg,0))+' kg'],['Con ventana',guides.filter(g=>g.twt).length],['Sin teléfono',guides.filter(g=>!g.ok).length],['Centro',esc(O.depot.name)]]
         .map(([l,v])=>`<span><span class="lbl">${l}</span><div class="num" style="font-size:18px">${v}</div></span>`).join('')}</div></div>
       <div class="tbl-wrap" style="max-height:calc(100vh - 290px);margin-top:var(--sp-3)"><table class="tbl" id="tg"><thead><tr><th class="r" data-k="k">#</th><th data-k="id">Guía</th><th data-k="name">Destinatario</th><th data-k="addr">Dirección</th><th data-k="dims">Paquetes (cm)</th><th class="r" data-k="kg">Peso</th><th data-k="tw">Ventana</th><th>Restricciones</th><th>Validación</th><th></th></tr></thead><tbody></tbody></table></div></div></div>`;
    $$('[data-inst]').forEach(li=>{const f=async()=>{await API.put('/api/planning-state',{active_instance_id:+li.dataset.inst});await P.recargar();P.route();};li.onclick=f;li.onkeydown=e=>{if(e.key==='Enter')f();};});
    $('#newOp').onclick=nuevaOperacion;$('#imp').onclick=importarEnOperacion;$('#addG').onclick=()=>formGuia(null);
    let qq=gq.toLowerCase();const draw=()=>P.sortable($('#tg'),guides.filter(x=>!qq||(x.id+' '+x.ref+' '+x.name+' '+x.addr+' '+x.twt).toLowerCase().includes(qq)),rs=>{
      $('#tg tbody').innerHTML=rs.map(x=>`<tr ${gq&&x.id===gq?'aria-selected="true"':''}><td class="r num muted">${x.k}</td><td><b class="num">${esc(x.id)}</b>${x.ref?`<div class="muted num" style="font-size:11px">ref. ${esc(x.ref)}</div>`:''}</td><td>${esc(x.name)}</td><td class="trunc" title="${esc(x.addr)}">${esc(x.addr)}</td><td class="num" title="${esc(x.g.pk.map(p=>`${p.qty}× ${p.desc?p.desc+' ':''}${p.dims.join('×')} · ${fmt.n(p.kg,2)} kg`).join('\n'))}">${x.paq}</td><td class="r num">${fmt.n(x.kg,2)} kg</td>
        <td>${x.twt?`<span class="st info tw">${x.twt}</span>`:'<span class="muted" style="font-size:12px">Libre</span>'}</td><td>${x.g.pk.some(p=>p.fragile)?'<span class="st warn">Frágil</span> ':''}${x.g.pk.every(p=>p.stackable)?'':'<span class="st info">No apilable</span> '}${x.g.pk.some(p=>p.upright)?'<span class="st info">Vertical</span>':''}</td>
        <td>${x.ok?'<span class="st ok">Lista</span>':'<span class="st warn">Sin teléfono</span>'}</td><td class="r"><button class="btn link sm" type="button" data-ed="${x.k-1}">Editar</button></td></tr>`).join('')||`<tr><td colspan="10" class="empty">${guides.length?'Ninguna guía coincide.':'Operación sin guías: agréguelas a mano con «+ Guía» o importe un CSV.'}</td></tr>`;
      $$('[data-ed]').forEach(b=>b.onclick=()=>formGuia(O.guides[+b.dataset.ed]));});
    draw();$('#gq').oninput=e=>{qq=e.target.value.toLowerCase();draw();};};
})();
