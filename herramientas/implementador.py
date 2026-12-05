"""Herramienta de configuración de Comercial Planner 2.0: cuentas, CEDIS, mapa, catálogo, imágenes, correo y red.
Guía paso a paso: docs/GUIA_IMPLEMENTACION.md.

Configura un equipo con el Planner instalado: cuenta de implementador, usuarios del cliente, plaza de los folios,
correo para recuperar contraseñas, modo red, catálogo de unidades y operarios, e imágenes.

    implementador inicial --usuario alan --nombre "Alan M." [--correo ...]     (directo en la carpeta de datos)
    implementador estado
    implementador usuario --nuevo ana.lopez --nombre "Ana López" --rol planeacion [--correo ...]
    implementador restablecer --objetivo ana.lopez
    implementador cuenta --objetivo ana.lopez [--rol despacho] [--nombre ...] [--correo ...] [--baja | --alta]
    implementador cedis                                                       (lista)
    implementador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899 [--direccion "..."]
    implementador cedis --cambiar "CEDI Centro" [--lat ...] [--lng ...] [--direccion ...] [--nombre ...] | --baja "CEDI Centro"
    implementador cedis --csv cedis.csv                                       (columnas nombre,direccion,latitud,longitud)
    implementador mapa                                                        (mapa actual y su rectángulo)
    implementador mapa --bbox 20.50,-100.52,20.76,-100.28 [--nombre queretaro]    (sur,oeste,norte,este)
    implementador mapa --ampliar-km 5                                         (el rectángulo actual, 5 km más por lado)
    implementador plaza QRO
    implementador smtp --host smtp.ejemplo.com --puerto 587 --cuenta avisos@ejemplo.com --remitente avisos@ejemplo.com
    implementador red --activar --hosts 192.168.1.20,planner-oficina       (o --desactivar)
    implementador catalogo --vehiculos flota.csv --operarios operarios.csv [--probar]
    implementador imagenes CARPETA       (unidades/<placa>.webp y <placa>.glb; ver ESPECIFICACION_IMAGENES y ESPECIFICACION_MODELO_3D)

Salvo «inicial», todo pasa por la API del Planner abierto, con su sesión: cada cambio queda en la bitácora a nombre
del implementador. La contraseña se pide en pantalla (o en la variable LTX_CLAVE).
"""
from __future__ import annotations

import argparse
import base64
import csv
import getpass
import io
import json
import os
import secrets
import string
import sys
import locale
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

PUERTO = 8770
DATOS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ComercialPlanner" / "data"
EXT = {".png", ".jpg", ".jpeg", ".webp"}
SANGRE = {"O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"}
COMBUSTIBLE = {"regular": "regular", "magna": "regular", "87": "regular", "gasolina": "regular", "premium": "premium", "91": "premium",
               "diesel": "diesel", "diésel": "diesel"}


# Idioma de los mensajes: LTX_LANG=es|en, o el de Windows. Los comandos, opciones y columnas CSV no cambian.
_LANG = (os.environ.get("LTX_LANG") or (locale.getlocale()[0] or locale.getdefaultlocale()[0] or "es"))[:2].lower()
EN = _LANG == "en" or (not _LANG.startswith("es") and not os.environ.get("LTX_LANG") and not (locale.getlocale()[0] or "").lower().startswith(("es", "spanish")))


def _(es: str, en: str) -> str:
    """Texto en el idioma de la consola."""
    return en if EN else es


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace(" ", "_")


def clave_temporal() -> str:
    """12 caracteres sin ambigüedades (sin 0/O ni 1/l), con letras y números: cumple la política del Planner."""
    abc = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
    while True:
        c = "".join(secrets.choice(abc) for _ in range(12))
        if any(x.isdigit() for x in c) and any(x.isalpha() for x in c):
            return c


# ---------------------------------------------------------------------------------------------- catálogo (CSV)
def leer_csv(path: Path) -> list[dict]:
    texto = path.read_text(encoding="utf-8-sig")
    dialecto = csv.Sniffer().sniff(texto.splitlines()[0], delimiters=",;")
    return [{norm(k): (v or "").strip() for k, v in f.items() if k} for f in csv.DictReader(io.StringIO(texto), dialect=dialecto)]


def num(fila: dict, clave: str, obligatorio: bool = False, defecto: float | None = None) -> float | None:
    v = fila.get(clave, "").replace(",", ".")
    if not v:
        if obligatorio:
            raise ValueError(_(f"falta {clave}", f"missing {clave}"))
        return defecto
    return float(v)


def vehiculo(fila: dict) -> dict:
    if not fila.get("nombre"):
        raise ValueError(_("falta nombre", "missing nombre"))
    L, W, H = (num(fila, k, True) for k in ("largo_cm", "ancho_cm", "alto_cm"))
    pct = max(1.0, min(100.0, num(fila, "capacidad_pct", defecto=100.0)))
    puertas_txt = norm(fila.get("puertas", ""))
    puertas = ["rear"] + [d for d, claves in (("left", ("izq", "izquierda")), ("right", ("der", "derecha")))
                          if any(c in puertas_txt for c in claves)]
    anio = fila.get("anio") or fila.get("ano") or ""
    comb = norm(fila.get("combustible", "")) or "regular"
    if comb not in COMBUSTIBLE:
        raise ValueError(_(f"combustible «{fila.get('combustible')}» (use regular, premium o diesel)", f"fuel “{fila.get('combustible')}” (use regular, premium or diesel)"))
    return {"name": fila["nombre"], "plate": fila.get("placa", ""), "brand": fila.get("marca", ""), "model": fila.get("modelo", ""),
            "model_year": int(anio) if anio else None, "cargo_length_cm": L, "cargo_width_cm": W, "cargo_height_cm": H,
            "max_volume_cm3": L * W * H * pct / 100, "max_weight_kg": num(fila, "carga_kg", True),
            "km_per_liter": num(fila, "km_por_litro", True), "doors": puertas, "fuel_type": COMBUSTIBLE[comb],
            "insurance_annual_mxn": num(fila, "seguro_anual", defecto=0), "depreciation_monthly_mxn": num(fila, "amortizacion_mensual", defecto=0),
            "maintenance_per_km_mxn": num(fila, "mantenimiento_km", defecto=0)}


def operario(fila: dict) -> dict:
    if not fila.get("nombre"):
        raise ValueError(_("falta nombre", "missing nombre"))
    dia = num(fila, "costo_jornada", defecto=0.0)
    nss = "".join(c for c in fila.get("nss", "") if c.isdigit())
    if nss and len(nss) != 11:
        raise ValueError(_("el NSS debe tener 11 dígitos", "the NSS must have 11 digits"))
    sangre = fila.get("tipo_sangre", fila.get("sangre", "")).upper().replace(" ", "")
    if sangre and sangre not in SANGRE:
        raise ValueError(_(f"tipo de sangre «{sangre}»", f"blood type “{sangre}”"))
    return {"name": fila["nombre"], "phone": fila.get("celular") or fila.get("telefono", ""), "cost_per_day_mxn": dia, "cost_per_hour_mxn": dia / 8,
            "emergency_phone": fila.get("emergencia", ""), "nss": nss, "blood_type": sangre}


# ---------------------------------------------------------------------------------------------- API con sesión
class Servidor:
    def __init__(self, base: str, usuario: str | None):
        self.base = base.rstrip("/")
        self.cookie = ""
        try:
            self.token = self._req("GET", "/api/runtime", token=False)["runtime_token"]
        except (urllib.error.URLError, ConnectionError) as exc:
            sys.exit(_(f"No hay Planner en {self.base}. Abra Comercial Planner y vuelva a intentar. ({exc})", f"No Planner at {self.base}. Open Comercial Planner and try again. ({exc})"))
        if usuario:
            clave = os.environ.get("LTX_CLAVE") or getpass.getpass(_(f"Contraseña de {usuario}: ", f"Password for {usuario}: "))
            r = self._req("POST", "/api/auth/login", {"username": usuario, "password": clave})
            if r["user"].get("must_change"):
                nueva = getpass.getpass(_("Es su primer ingreso: nueva contraseña (10+ caracteres, letras y números): ", "First sign-in: new password (10+ characters, letters and numbers): "))
                self._req("POST", "/api/auth/password", {"actual": clave, "nueva": nueva})
            self.user = r["user"]

    def _req(self, method: str, path: str, body=None, token=True, timeout: int = 120):
        h = {"Origin": self.base}
        if token:
            h["X-LATTIMEX-Runtime-Token"] = self.token
        if self.cookie:
            h["Cookie"] = self.cookie
        if body is not None:
            h["Content-Type"] = "application/json"
        r = urllib.request.Request(self.base + path, method=method, headers=h, data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                galleta = resp.headers.get("Set-Cookie")
                if galleta:
                    self.cookie = galleta.split(";")[0]
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise ValueError(json.loads(e.read() or b"{}").get("error", f"HTTP {e.code}")) from None

    get = lambda self, p: self._req("GET", p)
    post = lambda self, p, b: self._req("POST", p, b)
    put = lambda self, p, b: self._req("PUT", p, b)

    def cfg(self, titulo: str, accion: str, entidad: str, detalle: str) -> str:
        doc = self.post("/api/registro/documentos", {"type": "CFG", "title": titulo, "summary": {"origen": "implementador", "detalle": detalle}})
        self.post("/api/registro/bitacora", {"action": accion, "entity": entidad, "folio": doc["folio"], "detail": f"{detalle} · herramienta del implementador"})
        return doc["folio"]


# ---------------------------------------------------------------------------------------------- comandos
def cmd_inicial(a) -> int:
    """Primera cuenta del equipo. Va directo a la base (requiere acceso a la carpeta de datos, es decir, estar en el equipo)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from lattimex.store import LocalStore
    from lattimex.registro import Registro
    from lattimex.acceso import Acceso
    db = Path(a.datos) / "lattimex.sqlite3"
    if not db.exists():
        sys.exit(_(f"No encuentro {db}. Abra Comercial Planner una vez para crear la carpeta de datos, o indique --datos.", f"{db} not found. Open Comercial Planner once to create the data folder, or pass --datos."))
    store = LocalStore(db)
    reg = Registro(store, Path(a.datos) / "archivos")
    acc = Acceso(store)
    if any(u["role"] == "implementador" and u["active"] for u in acc.usuarios()) and not a.forzar:
        sys.exit(_("Ya hay un implementador activo. Use «restablecer» con su sesión, o --forzar para crear otro.", "There is already an active implementer. Use “restablecer” with that account, or --forzar to create another one."))
    clave = clave_temporal()
    u = acc.crear(a.usuario, a.nombre, "implementador", clave, a.correo or "", None, must_change=True)
    reg.auditar(u["id"], "crear", "usuario", u["id"], None, f"{u['username']} · implementador · herramienta inicial")
    print(_(f"Implementador creado: {u['username']}\nContraseña temporal: {clave}\n(Se cambia en el primer ingreso. No la guarde en archivos.)",
            f"Implementer created: {u['username']}\nTemporary password: {clave}\n(It is changed at first sign-in. Do not store it in files.)"))
    return 0


def cmd_estado(a, s: Servidor) -> int:
    est = s.get("/api/auth/estado")
    cfg = s.get("/api/config")
    red = (_("activo · ", "on · ") + ", ".join(cfg["red"].get("hosts", []))) if cfg["red"].get("activa") else _("sólo este equipo", "this computer only")
    print(_("Sesión", "Session") + f": {est['user']['username']} ({est['user']['role_txt']})\n" + _("Plaza", "City code") + f": {cfg['plaza']}\n"
          + _("Correo", "Email") + f": {cfg['smtp'].get('host') or _('sin configurar', 'not configured')}\n" + _("Modo red", "Network mode") + f": {red}")
    for u in s.get("/api/usuarios")["usuarios"]:
        print(f"  {u['username']:<20} {u['role_txt']:<15} {_('activo', 'active') if u['active'] else _('inactivo', 'inactive')}"
              f"{_(' · debe cambiar contraseña', ' · must change password') if u['must_change'] else ''}")
    print(_("Unidades", "Vehicles") + f": {len(s.get('/api/catalog/vehicles')['vehicles'])} · " + _("operarios", "drivers")
          + f": {len(s.get('/api/catalog/operators')['operators'])}")
    ced = [c for c in s.get("/api/cedis")["cedis"] if c["active"]]
    print(f"CEDIS: {', '.join(c['name'] for c in ced) or _('ninguno', 'none') + ' (implementador cedis --nuevo ...)'}")
    mapa = s.get("/api/map/info")
    print(_("Mapa", "Map") + f": {mapa.get('name')}" + (f" · {', '.join(f'{v:.4f}' for v in mapa['bbox'])}" if mapa.get("bbox") else ""))
    ver = s.get("/api/registro/verificar")
    print(_("Bitácora", "Audit log") + f": {_('íntegra', 'intact') if ver.get('integra') else _('ALTERADA', 'TAMPERED')} · {ver.get('filas', '?')} " + _("registros", "records"))
    return 0


def cmd_usuario(a, s: Servidor) -> int:
    clave = clave_temporal()
    u = s.post("/api/usuarios", {"username": a.nuevo, "name": a.nombre, "role": a.rol, "email": a.correo or "", "password": clave, "must_change": True})
    print(_(f"Usuario {u['username']} ({u['role_txt']}) · contraseña temporal: {clave}", f"User {u['username']} ({u['role_txt']}) · temporary password: {clave}"))
    return 0


def cmd_restablecer(a, s: Servidor) -> int:
    u = next((x for x in s.get("/api/usuarios")["usuarios"] if x["username"] == a.objetivo), None)
    if not u:
        sys.exit(_(f"No existe el usuario {a.objetivo}", f"User {a.objetivo} does not exist"))
    clave = clave_temporal()
    s.put(f"/api/usuarios/{u['id']}", {"password": clave, "must_change": True, "active": True})
    print(_(f"Contraseña temporal de {a.objetivo}: {clave}", f"Temporary password for {a.objetivo}: {clave}"))
    return 0


def cmd_cuenta(a, s: Servidor) -> int:
    u = next((x for x in s.get("/api/usuarios")["usuarios"] if x["username"] == a.objetivo), None)
    if not u:
        sys.exit(_(f"No existe el usuario {a.objetivo}", f"User {a.objetivo} does not exist"))
    cambios = {k: v for k, v in (("role", a.rol), ("name", a.nombre), ("email", a.correo)) if v is not None}
    if a.baja or a.alta:
        cambios["active"] = bool(a.alta)
    if not cambios:
        sys.exit(_("Indique qué cambiar: --rol, --nombre, --correo, --baja o --alta", "Say what to change: --rol, --nombre, --correo, --baja or --alta"))
    r = s.put(f"/api/usuarios/{u['id']}", cambios)
    print(f"{r['username']} · {r['role_txt']} · {_('activo', 'active') if r['active'] else _('dado de baja', 'removed')}")
    return 0


def _coord(v: str, campo: str) -> float:
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        sys.exit(_(f"{campo} inválida: {v}", f"invalid {campo}: {v}"))


def cmd_cedis(a, s: Servidor) -> int:
    lista = s.get("/api/cedis")["cedis"]
    buscar = lambda clave: next((c for c in lista if str(c["id"]) == str(clave) or norm(c["name"]) == norm(clave)), None)
    if a.csv:
        n = 0
        for fila in leer_csv(a.csv):
            body = {"name": fila.get("nombre", ""), "address": fila.get("direccion", ""), "lat": _coord(fila.get("latitud", ""), "latitud"),
                    "lng": _coord(fila.get("longitud", ""), "longitud")}
            previo = buscar(body["name"])
            c = s.put(f"/api/cedis/{previo['id']}", dict(body, active=True)) if previo else s.post("/api/cedis", body)
            print(f"  {_('actualizado', 'updated') if previo else _('alta', 'added')}: {c['name']} ({c['lat']:.5f}, {c['lng']:.5f})")
            n += 1
        s.cfg("CEDIS desde CSV", "importar", "cedis", f"{n} CEDIS")
        return 0
    if a.nuevo:
        c = s.post("/api/cedis", {"name": a.nuevo, "address": a.direccion or "", "lat": _coord(a.lat, "latitud"), "lng": _coord(a.lng, "longitud")})
        folio = s.cfg(f"Alta de CEDIS · {c['name']}", "crear", "cedis", f"{c['name']} · {c['lat']:.5f}, {c['lng']:.5f}")
        print(_(f"CEDIS {c['name']} dado de alta · {folio}", f"DC {c['name']} added · {folio}"))
        return 0
    objetivo = a.cambiar or a.baja
    if objetivo:
        c = buscar(objetivo)
        if not c:
            sys.exit(_(f"No existe el CEDIS {objetivo}", f"DC {objetivo} does not exist"))
        body = {"name": a.nombre or c["name"], "address": c["address"] if a.direccion is None else a.direccion,
                "lat": c["lat"] if a.lat is None else _coord(a.lat, "latitud"), "lng": c["lng"] if a.lng is None else _coord(a.lng, "longitud"),
                "active": not a.baja}
        r = s.put(f"/api/cedis/{c['id']}", body)
        folio = s.cfg(f"{'Baja' if a.baja else 'Cambio'} de CEDIS · {r['name']}", "editar", "cedis", f"{r['name']} · {'baja' if a.baja else 'cambio'}")
        print(f"CEDIS {r['name']} {_('dado de baja', 'removed') if a.baja else _('actualizado', 'updated')} · {folio}")
        return 0
    if not lista:
        print(_('Sin CEDIS. Dé de alta uno:', 'No DCs. Add one:') + ' implementador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899')
    for c in lista:
        print(f"  {c['id']:>3}  {c['name']:<28} {c['lat']:>10.5f} {c['lng']:>11.5f}  {_('activo', 'active') if c['active'] else _('baja', 'removed')}  {c['address']}")
    return 0


def cmd_mapa(a, s: Servidor) -> int:
    info = s.get("/api/map/info")
    actual = info.get("bbox")
    if not (a.bbox or a.ampliar_km):
        print(_(f"Mapa en uso: {info.get('name')} · {info.get('nodes', 0):,} nodos", f"Map in use: {info.get('name')} · {info.get('nodes', 0):,} nodes"))
        if actual:
            print(_("Rectángulo (sur, oeste, norte, este)", "Box (south, west, north, east)") + f": {', '.join(f'{v:.4f}' for v in actual)}")
        print(_("Mapas en la carpeta de datos:", "Maps in the data folder:"), ", ".join(info.get("mapas", [])) or _("ninguno", "none"))
        return 0
    if a.bbox:
        bbox = [_coord(v, "bbox") for v in a.bbox.split(",")]
        if len(bbox) != 4:
            sys.exit(_("--bbox lleva cuatro números: sur,oeste,norte,este", "--bbox takes four numbers: south,west,north,east"))
    else:
        if not actual:
            sys.exit(_("El mapa actual no informa su rectángulo; use --bbox", "The current map does not report its box; use --bbox"))
        import math
        dlat = a.ampliar_km / 111.32
        dlng = a.ampliar_km / (111.32 * math.cos(math.radians((actual[0] + actual[2]) / 2)))
        bbox = [actual[0] - dlat, actual[1] - dlng, actual[2] + dlat, actual[3] + dlng]
    nombre = a.nombre or f"{info.get('name') or 'mapa'}_ampliado"
    caja = ", ".join(f"{v:.4f}" for v in bbox)
    print(_(f"Descargando calles de OpenStreetMap para {caja} y construyendo «{nombre}»… (varios minutos)",
            f"Downloading OpenStreetMap streets for {caja} and building “{nombre}”… (several minutes)"))
    r = s._req("POST", "/api/map/construir", {"nombre": nombre, "bbox": bbox}, timeout=1800)
    print(_(f"Mapa {r['name']} listo · {r['nodes']:,} nodos", f"Map {r['name']} ready · {r['nodes']:,} nodes"))
    if a.servidor.startswith(("http://127.0.0.1", "http://localhost")) and (DATOS / "maps" / f"{r['name']}.json").exists():
        ajustes = DATOS.parent / "launcher.json"
        try:
            datos = json.loads(ajustes.read_text(encoding="utf-8")) if ajustes.exists() else {}
            datos["map"] = r["name"]
            ajustes.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
            print(_("El Planner usará este mapa al reiniciarlo (cierre la ventana de Comercial Planner y ábrala de nuevo).", "The Planner will use this map after a restart (close the Comercial Planner window and open it again)."))
        except OSError as exc:
            print(_(f"No se pudo fijar el mapa en {ajustes}: {exc}. Elíjalo al reiniciar.", f"Could not set the map in {ajustes}: {exc}. Choose it after restarting."))
    else:
        print(_("Reinicie Comercial Planner en el equipo servidor para usar el mapa nuevo.", "Restart Comercial Planner on the server computer to use the new map."))
    return 0


def cmd_plaza(a, s: Servidor) -> int:
    print(_("Plaza de los folios de guía:", "City code for shipment folios:"), s.post("/api/config/plaza", {"plaza": a.clave})["plaza"])
    return 0


def cmd_smtp(a, s: Servidor) -> int:
    clave = os.environ.get("LTX_SMTP_CLAVE") or getpass.getpass(_("Contraseña de la cuenta de correo (vacía: conservar): ", "Email account password (empty: keep): "))
    s.post("/api/config/smtp", {"host": a.host, "port": a.puerto, "user": a.cuenta, "from": a.remitente or a.cuenta, "tls": not a.sin_tls, "password": clave})
    print(_("Correo configurado. Los usuarios con correo ya pueden recuperar su contraseña.", "Email configured. Users with an email can now recover their password."))
    return 0


def cmd_red(a, s: Servidor) -> int:
    r = s.post("/api/config/red", {"activa": a.activar, "hosts": [h for h in (a.hosts or "").split(",") if h.strip()]})
    print((_("Modo red activo para: ", "Network mode on for: ") + ", ".join(r["hosts"])) if r["activa"] else _("Modo red desactivado (sólo este equipo).", "Network mode off (this computer only)."))
    print(r["aviso"])
    return 0


def cmd_catalogo(a, s: Servidor | None) -> int:
    lotes = []
    for path, conv, ruta, ent, etiqueta in ((a.vehiculos, vehiculo, "/api/catalog/vehicles", "vehiculo", "Alta de flota"),
                                            (a.operarios, operario, "/api/catalog/operators", "operario", "Alta de operario")):
        if not path:
            continue
        buenos, errores = [], []
        for i, fila in enumerate(leer_csv(path), start=2):
            try:
                buenos.append(conv(fila))
            except (ValueError, TypeError) as exc:
                errores.append(_(f"  fila {i}: {exc}", f"  row {i}: {exc}"))
        print(_(f"{path.name}: {len(buenos)} válidos, {len(errores)} con error", f"{path.name}: {len(buenos)} valid, {len(errores)} with errors"))
        if errores:
            print("\n".join(errores))
        lotes.append((buenos, ruta, ent, etiqueta))
    if s is None:
        return 0
    for buenos, ruta, ent, etiqueta in lotes:
        for cuerpo in buenos:
            try:
                s.post(ruta, cuerpo)
                nombre = cuerpo["name"]
                folio = s.cfg(f"{etiqueta} · {nombre}", "crear", ent, nombre)
                print(f"  {etiqueta} · {nombre} · {folio}")
            except ValueError as exc:
                print(f"  ERROR {cuerpo['name']}: {exc}")
    return 0


def cmd_imagenes(a, s: Servidor) -> int:
    """CARPETA/unidades/<placa o nombre>.png (y <placa>.glb, modelo 3D) y CARPETA/operarios/<celular o nombre>.jpg (ver las especificaciones)."""
    base = Path(a.carpeta)
    clave = lambda x: norm(x).replace("-", "").replace("_", "")
    total = modelos = 0
    for sub, lista, campos, ruta, max_mb in (("unidades", "/api/catalog/vehicles", ("plate", "name"), "imagen", 5),
                                            ("operarios", "/api/catalog/operators", ("phone", "name"), "foto", 3)):
        carpeta = base / sub
        if not carpeta.is_dir():
            continue
        registros = s.get(lista)["vehicles" if sub == "unidades" else "operators"]
        indice = {clave(r[c]): r for r in registros for c in campos if r.get(c)}
        for f in sorted(carpeta.iterdir()):
            if sub == "unidades" and f.suffix.lower() == ".glb":       # modelo 3D (docs/ESPECIFICACION_MODELO_3D.md)
                r = indice.get(clave(f.stem))
                if not r:
                    print(_(f"  SIN COINCIDENCIA {sub}/{f.name}: no hay placa ni nombre «{f.stem}»", f"  NO MATCH {sub}/{f.name}: no plate or name “{f.stem}”"))
                    continue
                if f.stat().st_size > 15 * 1024 * 1024:
                    print(_(f"  DEMASIADO GRANDE {sub}/{f.name} (máximo 15 MB)", f"  TOO LARGE {sub}/{f.name} (max. 15 MB)"))
                    continue
                try:
                    res = s._req("POST", f"{lista}/{r['id']}/modelo3d", {"data": base64.b64encode(f.read_bytes()).decode()}, timeout=300)
                    med = " × ".join(f"{x:.2f}" for x in res["medidas_m"]) + " m" if res.get("medidas_m") else _("sin medidas", "no size")
                    print(f"  {sub}/{f.name} → {r['name']} (" + _("modelo 3D", "3D model") + f": {res['triangulos']:,} " + _("triángulos", "triangles") + f" · {med})")
                    for aviso in res["avisos"]:
                        print("      " + _("aviso", "warning") + f": {aviso}")
                    modelos += 1
                except ValueError as exc:
                    print(f"  ERROR {sub}/{f.name}: {exc}")
                continue
            if f.suffix.lower() not in EXT:
                continue
            r = indice.get(clave(f.stem))
            if not r:
                que = _("placa ni nombre", "plate or name") if sub == "unidades" else _("celular ni nombre", "mobile or name")
                print(_(f"  SIN COINCIDENCIA {sub}/{f.name}: no hay {que} «{f.stem}»", f"  NO MATCH {sub}/{f.name}: no {que} “{f.stem}”"))
                continue
            if f.stat().st_size > max_mb * 1024 * 1024:
                print(_(f"  DEMASIADO GRANDE {sub}/{f.name} (máximo {max_mb} MB)", f"  TOO LARGE {sub}/{f.name} (max. {max_mb} MB)"))
                continue
            try:
                s.post(f"{lista}/{r['id']}/{ruta}", {"data": base64.b64encode(f.read_bytes()).decode()})
                print(f"  {sub}/{f.name} → {r['name']}")
                total += 1
            except ValueError as exc:
                print(f"  ERROR {sub}/{f.name}: {exc}")
    print(_(f"{total} imágenes y {modelos} modelos 3D cargados", f"{total} images and {modelos} 3D models uploaded"))
    return 0


def main(argv=None) -> int:
    for flujo in (sys.stdout, sys.stderr):        # la consola de Windows usa cp1252: acentos y flechas sin error
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="implementador", description=_(__doc__.split("\n")[0], "Comercial Planner 2.0 setup tool: accounts, DCs, map, catalog, images, email and network. Guide: docs/en/IMPLEMENTATION_GUIDE.md."))
    ap.add_argument("--servidor", default=f"http://127.0.0.1:{PUERTO}")
    ap.add_argument("--login", help=_("usuario implementador con el que se entra (no aplica a «inicial»)", "implementer user to sign in with (not for “inicial”)"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("inicial", help=_("crea la cuenta del implementador (directo en la carpeta de datos)", "creates the implementer account (directly in the data folder)"))
    p.add_argument("--usuario", required=True); p.add_argument("--nombre", required=True); p.add_argument("--correo")
    p.add_argument("--datos", default=str(DATOS)); p.add_argument("--forzar", action="store_true")
    sub.add_parser("estado", help=_("resumen del equipo", "summary of this computer"))
    p = sub.add_parser("usuario", help=_("crea un usuario con contraseña temporal", "creates a user with a temporary password"))
    p.add_argument("--nuevo", required=True); p.add_argument("--nombre", required=True); p.add_argument("--correo")
    p.add_argument("--rol", required=True, choices=["admin", "planeacion", "despacho", "consulta", "implementador"])
    p = sub.add_parser("restablecer", help=_("da una contraseña temporal nueva a un usuario", "gives a user a new temporary password")); p.add_argument("--objetivo", required=True)
    p = sub.add_parser("cuenta", help=_("cambia rol, nombre o correo de un usuario, o lo da de baja/alta", "changes a user’s role, name or email, or deactivates/reactivates them"))
    p.add_argument("--objetivo", required=True); p.add_argument("--rol", choices=["admin", "planeacion", "despacho", "consulta", "implementador"])
    p.add_argument("--nombre"); p.add_argument("--correo")
    g = p.add_mutually_exclusive_group(); g.add_argument("--baja", action="store_true"); g.add_argument("--alta", action="store_true")
    p = sub.add_parser("cedis", help=_("centros de distribución que se eligen al crear una operación", "distribution centers to choose when creating an operation"))
    g = p.add_mutually_exclusive_group(); g.add_argument("--nuevo"); g.add_argument("--cambiar"); g.add_argument("--baja"); g.add_argument("--csv", type=Path)
    p.add_argument("--lat"); p.add_argument("--lng"); p.add_argument("--direccion"); p.add_argument("--nombre")
    p = sub.add_parser("mapa", help=_("muestra el mapa en uso o construye uno con otro rectángulo", "shows the map in use or builds one with another box"))
    g = p.add_mutually_exclusive_group(); g.add_argument("--bbox", help=_("sur,oeste,norte,este en grados decimales", "south,west,north,east in decimal degrees")); g.add_argument("--ampliar-km", type=float)
    p.add_argument("--nombre", help=_("nombre del mapa nuevo (letras, números o _)", "name of the new map (letters, numbers or _)"))
    p = sub.add_parser("plaza", help=_("clave de plaza de los folios de guía (G-QRO-…)", "city code for shipment folios (G-QRO-…)")); p.add_argument("clave")
    p = sub.add_parser("smtp", help=_("correo saliente para recuperar contraseñas", "outgoing email for password recovery"))
    p.add_argument("--host", required=True); p.add_argument("--puerto", type=int, default=587); p.add_argument("--cuenta", required=True)
    p.add_argument("--remitente"); p.add_argument("--sin-tls", action="store_true")
    p = sub.add_parser("red", help=_("permite que otras computadoras de la red abran este Planner", "lets other computers on the network open this Planner"))
    g = p.add_mutually_exclusive_group(required=True); g.add_argument("--activar", action="store_true"); g.add_argument("--desactivar", action="store_true")
    p.add_argument("--hosts", help=_("IP o nombres de este equipo en la red, separados por coma", "IP or names of this computer on the network, comma-separated"))
    p = sub.add_parser("catalogo", help=_("carga unidades y operarios desde CSV", "loads vehicles and drivers from CSV"))
    p.add_argument("--vehiculos", type=Path); p.add_argument("--operarios", type=Path); p.add_argument("--probar", action="store_true")
    p = sub.add_parser("imagenes", help=_("carga imágenes de unidades y fotos de operarios desde una carpeta", "uploads vehicle images and driver photos from a folder")); p.add_argument("carpeta")
    a = ap.parse_args(argv)
    if a.cmd == "inicial":
        return cmd_inicial(a)
    if a.cmd == "catalogo" and a.probar:
        return cmd_catalogo(a, None)
    if a.cmd == "catalogo" and not (a.vehiculos or a.operarios):
        ap.error(_("indique --vehiculos y/o --operarios", "give --vehiculos and/or --operarios"))
    if a.cmd == "cedis" and a.nuevo and (a.lat is None or a.lng is None):
        ap.error(_("indique --lat y --lng del CEDIS", "give the DC’s --lat and --lng"))
    if a.cmd == "red" and a.activar and not a.hosts:
        ap.error(_("indique --hosts con la IP o el nombre de este equipo en la red", "give --hosts with this computer’s IP or network name"))
    usuario = a.login or input(_("Usuario implementador: ", "Implementer user: ")).strip()
    s = Servidor(a.servidor, usuario)
    try:
        return {"estado": cmd_estado, "usuario": cmd_usuario, "restablecer": cmd_restablecer, "cuenta": cmd_cuenta, "cedis": cmd_cedis,
                "mapa": cmd_mapa, "plaza": cmd_plaza, "smtp": cmd_smtp,
                "red": cmd_red, "catalogo": cmd_catalogo, "imagenes": cmd_imagenes}[a.cmd](a, s)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
