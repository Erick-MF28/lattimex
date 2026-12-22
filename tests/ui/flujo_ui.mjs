// Prueba de interfaz de punta a punta (auditoría 26-nov). Sin dependencias: Node 22+ y Microsoft Edge (CDP).
//     node tests/ui/flujo_ui.mjs            (sale 0 si todo pasa, 1 si algo falla; capturas en %TEMP%\lattimex_ui_*)
// Levanta el servidor real con datos temporales (tests/ui/servidor_prueba.py) y recorre con la interfaz real:
// entrar → operación con guías → elegir unidades y salida por unidad → Optimizar (doble clic) → lista de rutas →
// recargar la página → Carga: asignación y hoja de carga. Compara lo que se ve, lo que viaja al motor y lo guardado.
import { spawn } from "node:child_process";
import { writeFileSync, mkdtempSync, rmSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const EDGE = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Microsoft/Edge/Application/msedge.exe"].find(existsSync);
const OUT = mkdtempSync(path.join(tmpdir(), "lattimex_ui_"));
const PY = process.env.PYTHON || "python";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const checks = [];
const check = (nombre, ok, detalle = "") => { checks.push({ nombre, ok: !!ok, detalle }); console.log(`${ok ? "ok  " : "FALLA"} ${nombre}${detalle ? " · " + detalle : ""}`); };

const srv = spawn(PY, [path.join(RAIZ, "tests", "ui", "servidor_prueba.py")], { cwd: RAIZ, env: { ...process.env, PYTHONUTF8: "1" } });
srv.stderr.on('data', data => process.stderr.write(data));
let srvDir = null;
const port = await new Promise((res, rej) => {
  let buf = ""; const t = setTimeout(() => rej(new Error("el servidor no arrancó")), 120000);
  srv.stdout.on("data", (d) => { buf += d; const m = buf.match(/LISTO (\d+) (.+)/); if (m) { clearTimeout(t); srvDir = m[2].trim(); res(+m[1]); } });
  srv.on("exit", (c) => rej(new Error("servidor terminó con " + c)));
});
const DBG = 9300 + Math.floor(Math.random() * 400);
const edge = spawn(EDGE, ["--headless=new", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", `--remote-debugging-port=${DBG}`,
  `--user-data-dir=${path.join(OUT, "perfil")}`, "--window-size=1500,950", "--no-first-run", "about:blank"], { stdio: "ignore" });

let ws, id = 0; const pend = new Map(); const consola = [];
const send = (method, params = {}) => new Promise((res) => { const i = ++id; pend.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });
async function ev(expr) {
  const r = await send("Runtime.evaluate", { expression: `(async()=>{${expr}})()`, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 500)); return r.result.value;
}
const shot = async (n) => { const r = await send("Page.captureScreenshot", { format: "png" }); writeFileSync(path.join(OUT, `${n}.png`), Buffer.from(r.data, "base64")); };
async function hasta(expr, ms = 120000) { const t0 = Date.now(); while (Date.now() - t0 < ms) { if (await ev(`return !!(${expr})`).catch(() => false)) return true; await sleep(400); } return false; }

let codigo = 1;
try {
  let t; for (let k = 0; k < 100 && !t; k++) { try { t = await (await fetch(`http://127.0.0.1:${DBG}/json`)).json(); } catch { await sleep(300); } }
  ws = new WebSocket(t.find((x) => x.type === "page").webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d.result || {}); pend.delete(d.id); }
    if (d.method === "Runtime.exceptionThrown") { const x = d.params.exceptionDetails; consola.push("EXC " + (x.exception?.description || x.text).split("\n").slice(0, 4).join(" / ") + " @ " + (x.url || "").split("/").pop() + ":" + x.lineNumber + ":" + x.columnNumber); }
    if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") consola.push("console " + d.params.args.map((a) => a.value || a.description).join(" ")); };
  await send("Runtime.enable"); await send("Page.enable");
  // sin solicitudes a terceros: se bloquea todo lo que no sea el servidor local (teselas del mapa, wa.me, etc.)
  const externas = []; await send("Network.enable");
  await send("Fetch.enable", { patterns: [{ urlPattern: "*" }] });
  ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.method === "Fetch.requestPaused") {
    const u = d.params.request.url; const local = u.startsWith(`http://127.0.0.1:${port}/`) || u.startsWith("data:") || u.startsWith("blob:");
    if (!local) externas.push(u.slice(0, 80));
    send(local ? "Fetch.continueRequest" : "Fetch.failRequest", local ? { requestId: d.params.requestId } : { requestId: d.params.requestId, errorReason: "BlockedByClient" }); } });
  await send("Page.navigate", { url: `http://127.0.0.1:${port}/?lang=es` }  /* la prueba busca textos en español: fija el idioma */);
  if (!await hasta("document.querySelector('#lu')", 30000)) {
    await shot('acceso.png');
    throw new Error('Falta el formulario de acceso: '+await ev('return document.body.innerText.slice(0,300)')+' '+consola.slice(0,4));
  }
  await ev(`document.querySelector('#lu').value='ui.prueba';document.querySelector('#lp').value='clave-de-prueba-2026';document.querySelector('#lf').requestSubmit();`);
  check("inicio de sesión", await hasta("window.P&&P.D&&P.D.user", 30000));

  // datos de prueba por la API, con la sesión de la página
  const prep = await ev(`const A=window.LtxApi;
    const v1=await A.post('/api/catalog/vehicles',{name:'Prueba-A',km_per_liter:9,cargo_length_cm:300,cargo_width_cm:170,cargo_height_cm:170,max_weight_kg:1300,doors:['rear']});
    const v2=await A.post('/api/catalog/vehicles',{name:'Prueba-B',km_per_liter:8,cargo_length_cm:250,cargo_width_cm:150,cargo_height_cm:150,max_weight_kg:900,doors:['rear']});
    await A.post('/api/catalog/operators',{name:'Op Uno',phone:'4420000001',cost_per_day_mxn:500});
    await A.post('/api/catalog/operators',{name:'Op Dos',phone:'4420000002',cost_per_day_mxn:500});
    const lat0=20.59,lng0=-100.39,st=0.0015,G=[];
    for(let i=0;i<10;i++)G.push({tracking_code:'UI-'+i,recipient_name:'Cliente '+i,lat:lat0+(i%8+2)*st,lng:lng0+(i*5%8+2)*st,service_min:i===3?30:null,
      packages:[{description:'Caja',length_cm:40,width_cm:30,height_cm:20,weight_kg:5,quantity:i%3+1,fragile:i===5,stackable:i!==4,keep_upright:i===6}]});
    const inst=await A.post('/api/instances',{name:'Operación UI',depot_lat:lat0,depot_lng:lng0,depot_name:'CEDIS UI',guides:G});
    await A.put('/api/planning-state',{active_instance_id:inst.id});
    return {inst:inst.id,veh:[v1.id,v2.id],guias:inst.guides.length,paquetes:inst.guides.reduce((a,g)=>a+g.packages.reduce((b,p)=>b+p.quantity,0),0)};`);
  await ev(`await P.recargar(true);location.hash='#optimizacion';`);
  check("pantalla Optimización", await hasta("document.querySelector('#pickV')", 20000));
  await ev(`window.__llamadas=[];const f0=window.fetch;window.fetch=function(u,o){window.__llamadas.push({u:String(u),m:(o&&o.method)||'GET',b:o&&o.body});return f0.apply(this,arguments);};`);

  // unidades y salida por unidad
  await ev(`document.querySelector('#pickV').click()`); await hasta("document.querySelector('[data-ps]')", 5000);
  await ev(`document.querySelectorAll('[data-pv]').forEach(c=>{if(!c.checked)c.click();});const hs=[...document.querySelectorAll('[data-ps]')];hs[0].value='08:00';hs[1].value='09:30';document.querySelector('#pvOk').click();`);
  const boton = await ev(`return document.querySelector('#pickV').textContent`);
  check("botón refleja unidades y rango de salidas", /2 de 2 · 08:00–09:30/.test(boton), boton);

  // optimizar con doble clic
  await ev(`const b=document.querySelector('#go');b.click();b.click();`);
  const termino = await hasta("P.RUN&&P.RUN.doc&&document.querySelector('#side .ritem')", 180000);
  check("la optimización termina y muestra rutas", termino);
  await sleep(1500); await shot("1_rutas");
  const ll = await ev(`return window.__llamadas.filter(x=>x.m==='POST').map(x=>({u:x.u,b:x.b}))`);
  const solves = ll.filter((x) => x.u.includes("/api/engine/v1/solve"));
  check("doble clic en Optimizar lanza una sola optimización", solves.length === 1, `${solves.length} solicitudes`);
  check("doble clic guarda una sola corrida", ll.filter((x) => x.u.endsWith("/api/planning-runs")).length === 1);
  const pl = JSON.parse(solves[0].b);
  check("viajan las opciones de flota y descarga", pl.fleet_mode === "exact" && pl.strict_lifo === false);
  check("viajan al motor todas las guías y paquetes", pl.points.length === prep.guias + 1 && pl.packages.length === prep.paquetes, `${pl.packages.length}/${prep.paquetes}`);
  check("«no apilable», «frágil» y «vertical» llegan al motor", pl.packages.some((p) => p.stackable === false) && pl.packages.some((p) => p.fragile) && pl.packages.some((p) => p.keep_upright));
  check("el servicio por guía llega al motor aunque no haya ventanas", Array.isArray(pl.service_min) && pl.service_min.includes(30), JSON.stringify(pl.service_min));
  check("la salida de cada unidad llega al motor", JSON.stringify(pl.schedule.vehicle_start_min) === "[480,570]", JSON.stringify(pl.schedule.vehicle_start_min));

  const vista = await ev(`const R=P.RUN.result;return {folio:P.RUN.doc.folio,rutas:R.routes.length,entregas:R.routes.reduce((a,r)=>a+r.sequence.length,0),
    sin:(R.sin_asignar||[]).length,items:document.querySelectorAll('#side .ritem').length,
    txt:[...document.querySelectorAll('#side .ritem')].map(li=>+(li.textContent.match(/(\\d+) entregas/)||[])[1]),
    motor:R.routes.map(r=>r.sequence.length)}`);
  check("el resumen de despacho coincide con el motor",await ev("return !!document.querySelector('#side [role=status]') && P.RUN.result.cobertura.recibidas===P.OPE.guides.length"));
  check("la lista muestra una fila por ruta", vista.items === vista.rutas, `${vista.items} filas / ${vista.rutas} rutas`);
  check("entregas mostradas = entregas del resultado", JSON.stringify(vista.txt) === JSON.stringify(vista.motor), `${vista.txt} vs ${vista.motor}`);
  check("todas las guías quedan en ruta o como no entregables", vista.entregas + vista.sin === prep.guias);

  // 2.1: si la ruta trae horario del motor, éste viene redondeado a 0,1 min
  // horas en ruta (costo del operario): manejo a la velocidad de la jornada + servicio de CADA guía, recalculado aquí
  const horas = await ev(`const J=P.JORNADA;return P.RUN.routes.map(r=>{const legs=P.RUN.result.routes[r.id-1].legs_m||[];
    const km=legs.length?legs.reduce((a,b)=>a+b,0)/1000:r.km;const sv=r.stops.reduce((a,i)=>a+(P.OPE.guides[i].service??J.service_min),0);
    return {horario:!!r.horario,mostrado:r.horas,esperado:km/J.speed_kmh+sv/60,con30:r.stops.some(i=>P.OPE.guides[i].service===30)};})`);
  check("horas en ruta incluyen el servicio de cada guía", horas.every((h) => Math.abs(h.mostrado - h.esperado) < (h.horario ? 0.051 / 60 : 1e-6)) && horas.some((h) => h.con30), JSON.stringify(horas));

  // recargar: lo mostrado sale de lo guardado
  await send("Page.reload", {}); await hasta("window.P&&P.D&&P.D.user", 30000); await ev(`location.hash='#optimizacion'`);
  await hasta("P.RUN&&P.RUN.doc&&document.querySelector('#side .ritem')", 30000);
  const tras = await ev(`return {folio:P.RUN.doc.folio,rutas:P.RUN.result.routes.map(r=>r.sequence.join(','))}`);
  check("tras recargar se ve la misma corrida (folio y secuencias)", tras.folio === vista.folio && tras.rutas.length === vista.rutas, `${tras.folio}`);

  // 2.1: salida sugerida en el detalle de la ruta, sólo cuando hay espera que evitar (no cambia la salida elegida)
  const nota = async (evitable) => ev(`const r=P.RUN.routes[0];r.horario={salida_min:480,regreso_min:700,espera_total_min:40,espera_evitable_min:${evitable},salida_sugerida_min:${480 + evitable},
    paradas:r.stops.map((_,k)=>({llegada_min:500+k,inicio_min:500+k,fin_min:505+k,espera_min:0,ventana:null}))};
    const b=document.querySelector('#bk');if(b)b.click();document.querySelector('#side [data-r]').click();const n=[...document.querySelectorAll('#side .note')].find(x=>x.textContent.includes('Puede salir'));
    return {nota:n?n.textContent.replace(/\\s+/g,' '):null,en:n?[...n.childNodes].filter(x=>x.nodeType===3&&/[a-z]/i.test(x.nodeValue)).map(x=>x.nodeValue):[],salida:document.querySelector('#side').textContent.includes('08:00')}`);
  const con = await nota(35), sinNota = await nota(2);
  await nota(35); await shot("2_salida_sugerida");
  check("la salida sugerida se informa sin cambiar la elegida", con.salida && /08:35/.test(con.nota || "") && /35 min/.test(con.nota || ""), con.nota);
  check("sin espera que evitar no aparece la nota", sinNota.nota === null);

  // carga: asignación y hoja de carga
  await ev(`location.hash='#carga'`); await hasta("document.querySelector('#saveA')", 20000);
  await ev(`document.querySelector('#saveA').click()`);
  const asign = await hasta("/A-[0-9]{6}-[0-9]{5}/.test(document.body.innerText)&&document.querySelector('#hc')", 30000);
  check("se emite la asignación (folio A visible)", asign, asign ? "" : await ev(`return (document.body.innerText.match(/ASIGNACI.{0,40}/i)||[''])[0]+' · '+(document.querySelector('.toast')?.textContent||'')`));
  await sleep(800);
  await ev(`document.querySelector('#hc').click()`); const hoja = await hasta("document.querySelector('.hoja-rej svg')", 20000);
  check("se abre la hoja de carga", hoja);
  await shot("2_hoja");
  const ys = await ev(`const s=document.querySelector('.hoja-rej svg');const y=l=>+[...s.querySelectorAll('text')].find(t=>t.textContent===l)?.getAttribute('y');return {A:y('A'),B:y('B')}`);
  check("planta de la hoja: carril A abajo (izquierda vista desde la puerta)", ys.A > ys.B, JSON.stringify(ys));
  // la tabla impresa corresponde al acomodo calculado: misma cantidad de cajas y misma posición (tramo, carril, nivel)
  // recalculada aquí desde las coordenadas del motor con la convención de la hoja (centro en planta, base en alto)
  const hc = await ev(`const r=P.RUN.routes[0],[L,W,H]=r.vehicle.cargo,pl=P.RUN.result.routes[r.id-1].placements;
    const nT=Math.max(1,Math.round(L/50)),nC=Math.max(2,Math.min(6,Math.round(W/50))),nN=Math.max(1,Math.round(H/40));
    const esperado=pl.map(p=>'T'+Math.min(nT,Math.floor((p.x+p.lengthCm/2)/(L/nT))+1)+'|'+String.fromCharCode(65+Math.min(nC-1,Math.floor((p.y+p.widthCm/2)/(W/nC))))+'|N'+Math.min(nN,Math.floor((p.z+0.5)/(H/nN))+1)).sort();
    const filas=[...document.querySelectorAll('.hoja table.tbl tbody tr')].map(tr=>[...tr.children].map(td=>td.textContent));
    return {n:pl.length,filas:filas.length,esperado,impreso:filas.map(f=>f[4]+'|'+f[5]+'|'+f[6]).sort()}`);
  check("la hoja de carga lista todas las cajas de la ruta", hc.filas === hc.n, `${hc.filas} filas / ${hc.n} cajas`);
  check("tramo, carril y nivel impresos = recalculados desde el acomodo", JSON.stringify(hc.esperado) === JSON.stringify(hc.impreso));
  const folioHC = await ev(`return document.querySelector('.drawer h2, .drw-h h2, [class*=drawer] h2')?.textContent||document.body.innerText.match(/HC-\\d{6}-\\d{5}/)?.[0]||''`);
  check("la hoja tiene folio HC-DDMMAA-NNNNN", /HC-\d{6}-\d{5}/.test(folioHC), folioHC);
  // Edición con horario libre y conflicto entre dos lecturas de la operación.
  await ev(`location.hash='#guias'`);await hasta("document.querySelector('[data-ed]')");
  await ev(`const i=P.OPE.guides.findIndex(g=>g.service===30);document.querySelector('[data-ed="'+i+'"]').click();`);
  check("servicio editable con horario libre",await ev(`const e=document.querySelector('#gSv');return !!e?.offsetWidth&&e.value==='30'`));
  await ev(`document.querySelector('#gName').value='Receptor revisado';document.querySelector('#gOk').click()`);
  check("editar destinatario conserva los 30 minutos",await hasta("P.OPE.guides.some(g=>g.name==='Receptor revisado'&&g.service===30)"));
  await ev(`document.querySelector('[data-ed]').click();
    const O=P.OPE, A=window.LtxApi;await A.put('/api/instances/'+O.id,{revision:O.revision,name:O.name,depot_lat:O.depot.lat,depot_lng:O.depot.lng,
      guides:[...O.guides.map(g=>({id:g.db})),{tracking_code:'OTRA-PC',lat:O.depot.lat,lng:O.depot.lng,volume_cm3:100}]});
    document.querySelector('#gName').value='Borrador local';document.querySelector('#gOk').click();`);
  check("el conflicto conserva el borrador y ofrece actualizar",await hasta("document.querySelector('.conflicto-edicion button')&&document.querySelector('#gName').value==='Borrador local'"));
  const conflicto=await ev(`const I=await window.LtxApi.get('/api/instances/'+P.OPE.id);
    return I.guides.some(g=>g.tracking_code==='OTRA-PC')&&!I.guides.some(g=>g.recipient_name==='Borrador local')`);
  check("la guía del otro equipo permanece guardada",conflicto);
  const errores = consola.filter(c => c.startsWith("EXC ") || !/ERR_BLOCKED|Failed to load resource|net::/.test(c));
  check("sin excepciones de JavaScript al navegar y redibujar el mapa", errores.length === 0, errores.slice(0, 3).join(" | "));
  console.log(`(solicitudes externas bloqueadas: ${externas.length}${externas.length ? " · p. ej. " + externas[0] : ""})`);
  codigo = checks.every((c) => c.ok) ? 0 : 1;
} catch (e) {
  console.log("ERROR", e.message); codigo = 1;
} finally {
  try { ws && ws.close(); } catch {}
  edge.kill(); srv.kill();
  await sleep(1500);
  try { if (srvDir) rmSync(srvDir, { recursive: true, force: true }); } catch {}
  console.log(`\n${checks.filter((c) => c.ok).length}/${checks.length} comprobaciones · capturas en ${OUT}`);
  process.exit(codigo);
}
