/* Comercial Planner v2.0 · 00 Panel general: la jornada planeada (corrida vigente), operarios y avisos.
   Sin telemetría: el GPS en vivo es un módulo de implementación aparte (contrato lattimex.gps.v1); aquí no se simula nada. */
(function(){
  'use strict';
  const {$,esc,fmt,hhmm,rid,van}=P;
  const noteLi=n=>`<li class="${n.sev==='alerta'?'alerta':n.sev==='aviso'?'aviso':n.sev==='ok'?'ok':''} ${n.nuevo?'nuevo':''}"><span class="t">${fmt.hora(n.ts)}</span><span><b>${esc(n.title)}</b><span class="muted">${esc(n.body)}</span>${n.folio?` · <a class="folio" href="#historial?sub=documentos&folio=${n.folio}">${n.folio}</a>`:''}</span></li>`;
  P.noteLi=noteLi;
  P.VIEWS.panel=function(){const RUN=P.RUN,O=P.OPE;
    const pasos=[['Flota',P.FLEET.length,'#flota','unidades dadas de alta'],['Operarios',P.OPS.length,'#flota?sub=operadores','operarios con celular'],
      ['Guías',O?O.guides.length:0,'#guias','guías en la operación activa'],['Optimización',RUN?1:0,'#optimizacion','corrida vigente']];
    if(!RUN){$('#page').innerHTML=`<div class="ctx"><span class="ctx-i on"><span class="ctx-k">Comercial Planner</span><b>2.0</b></span><span class="ctx-i"><span class="ctx-k">Motor</span><span class="num">${esc(P.D.runtime.engine)}</span></span><span class="sp"></span><span class="st mute">Sin telemetría conectada</span></div>
      <div class="card"><div class="card-h"><h2>Para empezar</h2></div><div class="card-b"><ol class="pasos">${pasos.map(([t,n,href,d],i)=>`<li class="${n?'hecho':''}"><span class="num">${i+1}</span><span><b>${t}</b><small>${n?`${n} ${d}`:`Sin ${d}`}</small></span><a class="btn ${n?'':'primary'} sm" href="${href}">${n?'Revisar':'Ir'}</a></li>`).join('')}</ol>
       <p class="muted" style="font-size:13px">Todo se guarda en esta computadora. Para cargar muchas unidades y operarios de una vez, use la herramienta <b>cargar_catalogo</b> (ver el manual).</p></div></div>`;return;}
    const R=RUN.routes,km=R.reduce((a,r)=>a+r.km,0),costo=R.reduce((a,r)=>a+r.total,0),ent=R.reduce((a,r)=>a+r.stops.length,0);
    const reg=R.map(r=>r.horario?r.horario.regreso_min:null).filter(x=>x!=null);
    $('#page').innerHTML=P.ctxLine('opt',`<span class="st mute" title="El GPS en vivo es un módulo de implementación aparte">Sin telemetría conectada</span>`)+
     `<div class="kpis kpis5" style="margin-bottom:var(--sp-4)">${[['Entregas planeadas',fmt.n(ent),`${RUN.sin.length?`<b style="color:var(--bad)">${RUN.sin.length} no entregables</b>`:'todas asignadas'}`],
       ['Costo de operación del día',fmt.mxn(costo),`${R.length} rutas · combustible ${fmt.mxn(P.FUEL_PRICE)}/L`],['Unidades en ruta',`${R.length}<small>de ${P.FLEET.length}</small>`,`${P.OPS.length} operarios registrados`],
       ['Recorrido planeado',`${fmt.km(km)}<small>km</small>`,`${fmt.n(R.reduce((a,r)=>a+r.fuel_l,0),1)} L de combustible`],['Último regreso',reg.length?hhmm(Math.max(...reg)):'—',reg.length?`salida ${(()=>{const sa=R.map(r=>r.horario?r.horario.salida_min:null).filter(x=>x!=null),a=Math.min(...sa),b=Math.max(...sa);return sa.length?(a===b?hhmm(a):hhmm(a)+'–'+hhmm(b)):hhmm(P.JORNADA.depart_min);})()}`:'sin ventanas: no se calculó']]
       .map(([l,v,s])=>`<div class="kpi"><div class="lbl">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`).join('')}</div>
     <div class="panel-g"><div class="map" id="pmap"></div>
      <div class="card" style="display:flex;flex-direction:column;min-height:0"><div class="card-h"><h2>Rutas del día</h2><span class="sp"></span><a class="btn link sm" href="#carga">Carga y despacho</a></div><div style="overflow:auto">${R.map(r=>{const op=P.opDeRuta(r);
        return `<div class="unit"><div class="unit-h">${rid(r.id)}<span>${P.unidad(r.vehicle)}<small>${esc(op?op.name:'sin operario')}</small></span><span class="sp"></span><span class="st info">${r.stops.length} entregas</span></div>
         <div class="unit-m num"><span>${fmt.km(r.km)} km</span><span>${r.volume_pct}% volumen</span><span>${fmt.mxn(r.total)}</span>${r.horario?`<span>regreso ${hhmm(r.horario.regreso_min)}</span>`:''}</div></div>`;}).join('')}</div></div>
      <div class="card"><div class="card-h"><h2>Operarios de la jornada</h2><span class="sp"></span><span class="muted" style="font-size:12px">WhatsApp y llamada</span></div><table class="tbl"><tbody>${R.map(r=>{const o=P.opDeRuta(r);if(!o)return `<tr><td colspan="3" class="muted">${rid(r.id)} sin operario asignado</td></tr>`;
        const tel=String(o.phone).replace(/\D/g,'').slice(-10);
        return `<tr><td><span class="op-who"><span class="op-mini">${P.avatar(o,32)}</span><b>${esc(o.name)}</b><span class="op-pop">${P.avatar(o,150)}<b>${esc(o.name)}</b><span class="num">${esc(o.phone||'sin celular')}</span><small>R-${String(r.id).padStart(2,'0')} · ${r.stops.length} entregas</small></span></span><div class="muted" style="font-size:12px">${esc(r.vehicle?r.vehicle.name:'')} · R-${String(r.id).padStart(2,'0')} · ${r.stops.length} entregas</div></td><td class="num">${esc(o.phone)}</td>
          <td class="r">${tel?`<a class="btn sm wa" href="${P.waLink(o,`Hola ${o.name}, tu ruta R-${String(r.id).padStart(2,'0')} de hoy: ${r.stops.length} entregas, ${fmt.km(r.km)} km.`)}" target="_blank" rel="noopener">${P.WA} WhatsApp</a> <a class="btn sm" href="tel:+52${tel}" aria-label="Llamar a ${esc(o.name)}">${P.ico('phone')}</a>`:'<span class="muted">sin celular</span>'}</td></tr>`;}).join('')}</tbody></table></div>
      <div class="card accent"><div class="card-h"><h2>Avisos</h2><span class="sp"></span><a class="btn link sm" href="#historial?sub=avisos">Ver todo en Historial</a></div><ul class="feed">${P.NOTES.slice(0,7).map(noteLi).join('')||'<li class="empty" style="display:block">Sin avisos</li>'}</ul></div></div>`;
    P.makeMap($('#pmap'),R,{todos:true});};
})();
