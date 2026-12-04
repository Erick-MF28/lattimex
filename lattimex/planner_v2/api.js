/* Comercial Planner v2.0 · acceso al servidor local (misma dirección que el Planner).
   Todo vive en esta computadora: base SQLite, mapa, motor y archivos. Nada se envía a LATTIMEX. */
window.LtxApi=(function(){
  'use strict';
  let token=null;
  async function req(method,path,body){
    const h={'X-LATTIMEX-Runtime-Token':token||''};
    if(body!==undefined)h['Content-Type']='application/json';
    const r=await fetch(path,{method,headers:h,body:body===undefined?undefined:JSON.stringify(body),cache:'no-store'});
    const txt=await r.text();let data={};try{data=txt?JSON.parse(txt):{};}catch(e){data={error:txt};}
    if(r.status===401&&data.login){location.reload();throw new Error('Sesión vencida');}
    if(!r.ok)throw Object.assign(new Error(data.error||`Error ${r.status}`),{status:r.status});
    return data;
  }
  const get=p=>req('GET',p),post=(p,b)=>req('POST',p,b||{}),put=(p,b)=>req('PUT',p,b||{}),del=p=>req('DELETE',p);

  async function init(){const r=await fetch('/api/runtime',{cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.error||'Sin servidor');token=d.runtime_token;return d;}

  /* Estado completo para dibujar el Planner. La operación activa sale de planning-state; la corrida, de la OPT vigente. */
  async function cargar(){
    const est=await get('/api/auth/estado');if(!est.user){location.reload();throw new Error('Sin sesión');}
    const admin=['implementador','admin'].includes(est.user.role);
    const [rt,veh,ops,inst,ps,reg,fuel,jor,runs,usu,ced]=await Promise.all([get('/api/runtime'),get('/api/catalog/vehicles'),get('/api/catalog/operators'),
      get('/api/instances'),get('/api/planning-state'),get('/api/registro'),get('/api/settings/fuel'),get('/api/settings/jornada'),get('/api/planning-runs'),
      admin?get('/api/usuarios'):Promise.resolve({usuarios:[]}),get('/api/cedis').catch(()=>({cedis:[]}))]);
    const instances=inst.instances||[];
    let activeId=ps.active_instance_id||(instances[0]&&instances[0].id)||null;
    if(activeId&&!instances.some(i=>i.id===activeId))activeId=instances[0]?instances[0].id:null;
    const instance=activeId?await get(`/api/instances/${activeId}`):null;
    return {user:est.user,plaza:est.plaza||'QRO',usuarios:usu.usuarios||[],cedis:ced.cedis||[],runtime:rt,vehicles:veh.vehicles||[],operators:ops.operators||[],instances,state:ps,instance,registro:reg,fuel,jornada:jor,runs:runs.runs||[]};
  }
  const corrida=id=>get(`/api/planning-runs/${id}`);
  async function esperarTrabajo(id,onProgress){
    for(;;){const j=await get(`/api/engine/v1/jobs/${id}`);if(onProgress)onProgress(j);
      if(j.status==='done')return j.result;if(j.status==='error')throw new Error(j.error||'El motor no pudo completar el trabajo');
      await new Promise(r=>setTimeout(r,600));}
  }
  return {init,cargar,corrida,esperarTrabajo,get,post,put,del};
})();
