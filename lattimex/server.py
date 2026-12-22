# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""Servidor local de LATTIMEX.

Escucha solo en 127.0.0.1 (o en la red local, en modo red). Desde la versión 2.0 entrega el Planner
(lattimex/planner_v2) en la misma dirección; no depende de ningún sitio externo.
El Planner es solo la interfaz: la base de datos, el mapa y el motor viven en esta
computadora y ningún dato de la operación se envía a LATTIMEX.

Seguridad (ver docs/SECURITY.md):
  * Host debe ser 127.0.0.1:<puerto> o localhost:<puerto> (evita DNS rebinding).
  * Origin debe ser el del propio Planner (o uno agregado con --allow-origin).
  * Cada petición lleva un token de sesión que cambia en cada arranque.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import secrets
import socket
import sqlite3
import threading
import time
import traceback
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import __version__, ENGINE_VERSION, fuel as fuel_mod, native
from .network import RoadNetwork
from .store import LocalStore, RevisionConflict, package_flag
from .registro import Registro
from .acceso import Acceso, ROLES
import base64

DEFAULT_PORT = 8765
DEFAULT_ORIGINS: tuple[str, ...] = ()   # el Planner web de lattimex.com se retiró en la 2.0
MAX_BODY_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_BYTES = 22 * 1024 * 1024          # /imagen, /foto y /modelo3d: el archivo viaja en base64 (+33 %)
MAX_NODES = 1000
MAX_BUDGET_SEC = 300.0
RUNTIME_ID = secrets.token_urlsafe(18)
RUNTIME_TOKEN = secrets.token_urlsafe(32)
PLANNER_DIR = Path(__file__).resolve().parent / "planner_v2"
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".ttf": "font/ttf",
         ".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8", ".glb": "model/gltf-binary"}
COOKIE = "ltx_sesion"
# Escrituras permitidas por rol (lectura: cualquier sesión). El orden importa: gana el primer prefijo que coincide.
TODOS = set(ROLES)
PLANEA = {"implementador", "admin", "planeacion"}
ESCRITURA = (("/api/auth/", TODOS), ("/api/registro/avisos-leidos", TODOS), ("/api/network/", TODOS), ("/api/planning-state", TODOS),
             ("/api/results-state", TODOS), ("/api/config/", {"implementador"}), ("/api/usuarios", {"implementador"}), ("/api/cedis", {"implementador"}), ("/api/map/", {"implementador"}),
             ("/api/catalog/", {"implementador", "admin"}), ("/api/settings/", {"implementador", "admin"}),
             ("/api/registro/asignaciones", {"implementador", "admin", "despacho"}),
             ("/api/registro/", {"implementador", "admin", "planeacion", "despacho"}), ("/api/instances", PLANEA),
             ("/api/engine/", PLANEA), ("/api/planning-runs", PLANEA), ("/api/capture-draft", PLANEA))
DOCS_ROL = {"despacho": {"A", "HC", "HD", "ARC"}, "planeacion": {"OPE", "IMP", "OPT", "ED", "ARC"}}
IMG_MAX = {"vehicles": 5 * 1024 * 1024, "operators": 3 * 1024 * 1024}
JORNADA_DEFAULT = {"depart_min": 480, "return_min": 1200, "speed_kmh": 25.0, "service_min": 5.0, "route_start_min": None, "vehicle_start_min": None}


def validate_schedule(raw) -> dict:
    """Jornada de los operarios (inicio y fin, minutos del día), hora de salida de las rutas, velocidad promedio y
    servicio por omisión. 2.0.8: la salida de las rutas va aparte del inicio de la jornada (carga, revisión);
    sin ella, las rutas salen al inicio de la jornada."""
    raw = raw or {}
    out = dict(JORNADA_DEFAULT)
    for key, lo, hi in (("depart_min", 0, 1439), ("return_min", 1, 1440), ("speed_kmh", 5, 90), ("service_min", 0, 120),
                        ("route_start_min", 0, 1439)):
        if key in raw and raw[key] is not None:
            out[key] = finite_number(raw[key], minimum=lo, maximum=hi, field=f"schedule.{key}")
    if out["return_min"] <= out["depart_min"]:
        raise ValueError("La jornada debe terminar despues de su inicio")
    if out["route_start_min"] is None:
        out["route_start_min"] = out["depart_min"]
    if not out["depart_min"] <= out["route_start_min"] < out["return_min"]:
        raise ValueError("Las rutas deben salir dentro de la jornada (entre su inicio y su fin)")
    # 2.0.9: hora de salida de cada unidad (en el orden de fleet); la salida general queda como la más temprana
    vs = raw.get("vehicle_start_min")
    if vs is not None:
        if not isinstance(vs, list) or not vs or len(vs) > 64:
            raise ValueError("schedule.vehicle_start_min: una hora por unidad")
        vs = [finite_number(v, minimum=0, maximum=1439, field="schedule.vehicle_start_min") for v in vs]
        if any(not out["depart_min"] <= v < out["return_min"] for v in vs):
            raise ValueError("Cada unidad debe salir dentro de la jornada (entre su inicio y su fin)")
        out["vehicle_start_min"] = vs
        out["route_start_min"] = min(vs)
    return out


# ---------------------------------------------------------------------------
# Validación de la solicitud de optimización (mismo contrato que producción).
# ---------------------------------------------------------------------------
def finite_number(value, *, minimum=0.0, maximum=10_000_000.0, field="valor") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field}: numero invalido")
    result = float(value)
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise ValueError(f"{field}: fuera de rango")
    return result


def validate_vehicle(vehicle: dict) -> dict:
    if not isinstance(vehicle, dict):
        raise ValueError("vehicle debe ser un objeto")
    cargo = vehicle.get("cargo_cm")
    if not isinstance(cargo, list) or len(cargo) != 3:
        raise ValueError("vehicle.cargo_cm necesita tres dimensiones")
    dims = [finite_number(v, minimum=0.1, maximum=100_000, field="vehicle.cargo_cm") for v in cargo]
    weight = finite_number(vehicle.get("max_weight_kg"), minimum=0.1, maximum=1_000_000,
                           field="vehicle.max_weight_kg")
    doors = vehicle.get("doors", ["rear"])
    if (not isinstance(doors, list) or not 1 <= len(doors) <= 3 or
            any(not isinstance(d, str) or d not in ("rear", "left", "right") for d in doors)):
        raise ValueError('vehicle.doors: lista no vacia con "rear", "left" y/o "right"')
    clean = {"cargo_cm": dims, "max_weight_kg": weight,
             "doors": [d for d in ("rear", "left", "right") if d in doors]}
    if "max_volume_cm3" in vehicle:
        clean["max_volume_cm3"] = finite_number(vehicle["max_volume_cm3"], minimum=0.001,
                                                maximum=math.prod(dims), field="vehicle.max_volume_cm3")
    return clean


def validate_solve(payload: dict) -> dict:
    points = payload.get("points")
    if not isinstance(points, list) or not 2 <= len(points) <= MAX_NODES:
        raise ValueError(f"points: lista de 2..{MAX_NODES} coordenadas")
    clean_points = [{"lat": finite_number((p or {}).get("lat"), minimum=-90, maximum=90, field="lat"),
                     "lng": finite_number((p or {}).get("lng"), minimum=-180, maximum=180, field="lng")}
                    for p in points]
    n = len(clean_points)
    fleet = payload.get("fleet")
    if not isinstance(fleet, list) or not 1 <= len(fleet) <= 64 or (
            len(fleet) >= n and str(payload.get("fleet_mode", "exact")).lower() != "up_to"):
        raise ValueError("fleet: lista de 1..64 unidades, sin exceder destinos en modo exact")
    clean_fleet = [validate_vehicle(v) for v in fleet]
    packages = payload.get("packages")
    if not isinstance(packages, list) or not 1 <= len(packages) <= 20_000:
        raise ValueError("packages: lista de 1..20000 elementos")
    clean_packages = []
    for index, pk in enumerate(packages):
        if not isinstance(pk, dict) or isinstance(pk.get("node"), bool) or not isinstance(pk.get("node"), int) \
                or not 1 <= pk["node"] < n:
            raise ValueError("cada paquete necesita node en 1..n-1")
        dims = pk.get("dims_cm")
        if not isinstance(dims, list) or len(dims) != 3:
            raise ValueError("cada paquete necesita dims_cm=[l,w,h] > 0")
        clean_packages.append({
            "id": str(pk.get("id", f"P{index + 1}"))[:120], "node": pk["node"],
            "dims_cm": [finite_number(x, minimum=0.01, maximum=100_000, field="dims_cm") for x in dims],
            "weight_kg": finite_number(pk.get("weight_kg", 0.1), minimum=0, maximum=1_000_000, field="weight_kg"),
            "fragile": package_flag(pk, "fragile"), "stackable": package_flag(pk, "stackable", True),
            "keep_upright": package_flag(pk, "keep_upright"),
        })
    ids = [pk["id"] for pk in clean_packages]
    if any(not gid for gid in ids) or len(ids) != len(set(ids)):
        raise ValueError("packages.id debe ser unico y no vacio")
    if {pk["node"] for pk in clean_packages} != set(range(1, n)):
        raise ValueError("Cada destino necesita al menos un paquete")
    constraints = payload.get("constraints") or {}
    perfil = str(payload.get("perfil", "fast")).lower()
    if perfil not in ("fast", "thorough"):
        raise ValueError("perfil debe ser 'fast' o 'thorough'")
    fleet_mode = str(payload.get("fleet_mode", "exact")).lower()
    if fleet_mode not in ("exact", "up_to"):
        raise ValueError("fleet_mode debe ser 'exact' o 'up_to'")
    # Comercial Planner v2.0: ventana de entrega por destino (minutos del día) y servicio por destino.
    from .policy import options
    adaptive = options(payload.get("adaptive"))
    strict_lifo = payload.get("strict_lifo", False)
    if not isinstance(strict_lifo, bool):
        raise ValueError("strict_lifo debe ser booleano")
    matrix_sec = payload.get("matrix_sec")
    if matrix_sec is not None:
        if not isinstance(matrix_sec, list) or len(matrix_sec) != n or any(
                not isinstance(row, list) or len(row) != n for row in matrix_sec):
            raise ValueError("matrix_sec debe tener una fila y una columna por punto")
        matrix_sec = [[finite_number(x, maximum=86400, field="matrix_sec") for x in row] for row in matrix_sec]
        if any(row[i] != 0 for i, row in enumerate(matrix_sec)):
            raise ValueError("matrix_sec debe tener diagonal cero")
    seed = payload.get("seed", 20260726)
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2147483647:
        raise ValueError("seed debe ser un entero entre 0 y 2147483647")
    tw_raw, sv_raw = payload.get("time_windows"), payload.get("service_min")
    time_windows = None
    if tw_raw is not None:
        if not isinstance(tw_raw, list) or len(tw_raw) != n:
            raise ValueError("time_windows: una entrada por punto (null = sin ventana)")
        time_windows = []
        for w in tw_raw:
            if w is None:
                time_windows.append(None); continue
            if not isinstance(w, list) or len(w) != 2:
                raise ValueError("time_windows: [inicio, fin] en minutos del dia")
            a = finite_number(w[0], minimum=0, maximum=1440, field="time_windows")
            b = finite_number(w[1], minimum=0, maximum=1440, field="time_windows")
            if b <= a:
                raise ValueError("time_windows: el fin debe ser mayor que el inicio")
            time_windows.append([a, b])
    service = None
    if sv_raw is not None:
        if not isinstance(sv_raw, list) or len(sv_raw) != n:
            raise ValueError("service_min: una entrada por punto")
        service = [None if v is None else finite_number(v, minimum=0, maximum=480, field="service_min") for v in sv_raw]
    schedule = validate_schedule(payload.get("schedule"))
    if schedule.get("vehicle_start_min") is not None and len(schedule["vehicle_start_min"]) != len(clean_fleet):
        raise ValueError("schedule.vehicle_start_min: una hora por unidad de fleet")
    router = str(payload.get("router", "auto")).lower()
    if router not in ("auto", "senda5", "senda3", "senda2", "senda"):
        raise ValueError("router debe ser 'auto', 'senda5', 'senda3', 'senda2' o 'senda'")
    return {
        "points": clean_points, "fleet": clean_fleet, "fleet_count": len(clean_fleet),
        "packages": clean_packages,
        "constraints": {k: bool(constraints.get(k, k == "support")) for k in ("support", "fragility", "lifo")},  # soporte por omisión: gravedad
        "budget_sec": finite_number(payload.get("budget_sec", 15), minimum=1, maximum=MAX_BUDGET_SEC,
                                    field="budget_sec"),
        "perfil": perfil, "fleet_mode": fleet_mode, "router": router, "strict_lifo": strict_lifo,
        "matrix_sec": matrix_sec, "seed": seed, "adaptive": adaptive,
        "time_windows": time_windows, "service_min": service, "schedule": schedule,
    }


# ---------------------------------------------------------------------------
# Motor: un trabajo a la vez, en un hilo, igual que el worker de producción.
# ---------------------------------------------------------------------------
class Engine:
    def __init__(self, graph_path: Path):
        # El portafolio de ruteo lanza 4 corridas; el servidor de producción las repartía en 2 hilos
        # (contenedor de 2 CPU). En la computadora del usuario se usan hasta 4: mismo resultado
        # determinista, más búsqueda por segundo. LATTIMEX_THREADS sigue teniendo prioridad.
        os.environ.setdefault("LATTIMEX_THREADS", str(max(1, min(4, os.cpu_count() or 2))))
        native.configure()
        import engine_runtime                      # noqa: PLC0415  (módulos del motor sin cambios)
        from map_preparation import MapPreparation  # noqa: PLC0415
        self.runtime = engine_runtime
        self.maps = MapPreparation(graph_path)
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.busy = threading.Semaphore(1)
        # Matrices de distancias ya calculadas (Dijkstra sobre todo el mapa: ~10 s con 300 puntos).
        self._prep: dict[tuple, tuple] = {}
        self._prep_lock = threading.Lock()
        self._prep_running: dict[tuple, threading.Event] = {}

    @staticmethod
    def _points_key(points: list) -> tuple:
        return tuple((float(p["lat"]), float(p["lng"])) for p in points)

    def prepare(self, points: list) -> tuple:
        """Matriz y puntos ubicados; reutiliza la última si los puntos no cambiaron."""
        key = self._points_key(points)
        while True:
            with self._prep_lock:
                if key in self._prep:
                    return self._prep[key]
                pending = self._prep_running.get(key)
                if pending is None:
                    pending = self._prep_running[key] = threading.Event()
                    owner = True
                else:
                    owner = False
            if not owner:
                pending.wait()
                continue
            try:
                value = self.maps.prepare(points)
                with self._prep_lock:
                    if len(self._prep) >= 4:
                        self._prep.pop(next(iter(self._prep)))
                    self._prep[key] = value
                return value
            finally:
                with self._prep_lock:
                    self._prep_running.pop(key, None)
                pending.set()

    def warm(self, points: list) -> None:
        """Calcula la matriz en segundo plano (al ubicar las guías), antes de pulsar Optimizar."""
        def run():
            try:
                self.prepare(points)
            except Exception:                        # noqa: BLE001 (el error se verá al resolver)
                pass
        threading.Thread(target=run, daemon=True).start()

    def submit(self, payload: dict) -> dict:
        job_id = str(uuid.uuid4())
        with self.lock:
            self.jobs[job_id] = {"status": "queued", "phase": "map", "progress": 0, "created": time.time()}
            for old in [k for k, v in self.jobs.items() if time.time() - v["created"] > 6 * 3600]:
                self.jobs.pop(old, None)
        threading.Thread(target=self._run, args=(job_id, payload), daemon=True).start()
        return {"id": job_id, "status": "queued", "budget_sec": payload["budget_sec"], "plan": "local"}

    def _set(self, job_id: str, **values) -> None:
        with self.lock:
            self.jobs[job_id].update(values)

    def _run(self, job_id: str, payload: dict) -> None:
        with self.busy:
            started = time.time()
            tick = time.perf_counter()
            self._set(job_id, status="running", phase="map", progress=10, started=started)
            try:
                matrix, snapped = self.prepare(payload.pop("points"))
                prepared = time.perf_counter()
                payload["matrix_m"] = matrix
                self._set(job_id, phase="solver", progress=5)
                result = self.runtime.solve(payload)
                result["map_points"] = snapped
                result["depot_distances_m"] = [round(float(v), 1) for v in matrix[0]]
                solved = time.perf_counter()
                result["total_distance_m"] = self.maps.check_routes(snapped, matrix, result["routes"])
                result.setdefault("engine", {}).update(name=ENGINE_VERSION, map_sha256=self.maps.graph_sha,
                                                        directed=self.maps.directed)
                if not self.maps.directed:
                    if result.get("despachable"):
                        result.update(despachable=False, estado_despacho="requiere-revision")
                    result.setdefault("advertencias", []).append({
                        "codigo": "mapa-anterior",
                        "mensaje": "Mapa anterior sin sentidos de circulación. Reconstruya el mapa para aplicarlos."})
                result.setdefault("metrics", {}).update(map_sec=round(prepared-tick, 4),
                                                       post_route_sec=round(time.perf_counter()-solved, 4),
                                                       total_sec=round(time.perf_counter()-tick, 4))
                self._set(job_id, status="done", phase="solver", progress=100, result=result,
                          finished=time.time())
            except Exception as exc:                # noqa: BLE001
                traceback.print_exc()
                self._set(job_id, status="error", error=f"El motor no pudo completar el trabajo: {exc}",
                          finished=time.time())

    def job(self, job_id: str) -> dict:
        with self.lock:
            row = dict(self.jobs[job_id])
        phase, status = row["phase"], row["status"]
        map_p = 100 if phase == "solver" or status == "done" else int(row["progress"])
        sol_p = 100 if status == "done" else (int(row["progress"]) if phase == "solver" else 0)
        out = {"id": job_id, "status": status, "phase": phase, "stages": {
            "map": {"progress": map_p, "status": "error" if status == "error" and phase == "map"
                    else ("done" if map_p == 100 else "running")},
            "solver": {"progress": sol_p, "status": "error" if status == "error" and phase == "solver"
                       else ("done" if sol_p == 100 else ("running" if phase == "solver" else "pending"))}}}
        if status == "done":
            out["result"] = row["result"]
        if status == "error":
            out["error"] = row.get("error")
            out["stages"][phase]["error"] = row.get("error")
        if row.get("finished") and row.get("started"):
            out["runtime_sec"] = round(row["finished"] - row["started"], 2)
        return out


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"lattimex-local/{__version__}"
    network: RoadNetwork
    store: LocalStore
    engine: Engine
    registro: Registro
    acceso: Acceso
    hosts_red: tuple[str, ...] = ()
    user: dict | None = None
    origins: tuple[str, ...] = DEFAULT_ORIGINS
    roads_path: Path | None = None
    map_meta: dict = {}

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[local] {self.command} {urlparse(self.path).path} {args[1] if len(args) > 1 else ''}")

    # --- origen y autorización -------------------------------------------
    def origin(self) -> str:
        return self.headers.get("Origin", "").rstrip("/")

    def valid_host(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host", "").lower() in {f"127.0.0.1:{port}", f"localhost:{port}", *(f"{h}:{port}" for h in self.hosts_red)}

    def allowed_origin(self) -> bool:
        if self.origin() in self.origins:
            return True
        port = self.server.server_address[1]
        if self.origin() in (f"http://127.0.0.1:{port}", f"http://localhost:{port}", *(f"http://{h}:{port}" for h in self.hosts_red)):
            return True                       # Planner v2.0 servido por este mismo servidor
        # GET del mismo origen: el navegador no manda Origin, pero sí Sec-Fetch-Site
        return not self.origin() and self.headers.get("Sec-Fetch-Site", "") in ("same-origin", "none")

    def cors(self) -> None:
        if self.allowed_origin():
            self.send_header("Access-Control-Allow-Origin", self.origin())
            self.send_header("Vary", "Origin")

    def token_sesion(self) -> str:
        for parte in self.headers.get("Cookie", "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k == COOKIE:
                return v
        return self.headers.get("X-LTX-Sesion", "")

    def cliente(self) -> str:
        return f"{self.client_address[0]} · {self.headers.get('User-Agent', '')[:120]}"

    def authorize(self, bootstrap: bool = False, publica: bool = False) -> bool:
        """Host y origen permitidos, token de arranque y, salvo en las rutas públicas de acceso, una sesión válida."""
        self.user = None
        if not self.valid_host() or not self.allowed_origin():
            self.discard_body()
            self.send_json({"error": "origen no autorizado"}, HTTPStatus.FORBIDDEN)
            return False
        if bootstrap:
            return True
        supplied = self.headers.get("X-LATTIMEX-Runtime-Token", "")
        if not supplied or not secrets.compare_digest(supplied, RUNTIME_TOKEN):
            self.discard_body()
            self.send_json({"error": "sesion local invalida"}, HTTPStatus.UNAUTHORIZED)
            return False
        self.user = self.acceso.sesion(self.token_sesion())
        if publica:
            return True
        if self.user is None:
            self.discard_body()
            self.send_json({"error": "Inicie sesión", "login": True}, HTTPStatus.UNAUTHORIZED)
            return False
        return True

    def permitido(self, path: str) -> bool:
        for prefijo, roles in ESCRITURA:
            if path.startswith(prefijo):
                return self.user["role"] in roles
        return self.user["role"] in {"implementador", "admin"}

    def uid(self) -> int:
        return self.user["id"] if self.user else None

    # --- utilidades ---------------------------------------------------------
    def body_limit(self) -> int:
        return MAX_UPLOAD_BYTES if urlparse(self.path).path.endswith(("/imagen", "/foto", "/modelo3d")) else MAX_BODY_BYTES

    def discard_body(self) -> None:
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if 0 < size <= self.body_limit():
            self.rfile.read(size)
        elif size > self.body_limit():
            self.close_connection = True

    def send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if getattr(self, "_cookie", None):
            self.send_header("Set-Cookie", self._cookie)
        self.cors()
        if self.allowed_origin() and self.origin():
            self.send_header("Access-Control-Allow-Credentials", "true")
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path: str) -> None:
        """Archivos del Planner v2.0 (sólo lectura, sin salir de su carpeta)."""
        if not self.valid_host():
            return self.send_json({"error": "host no autorizado"}, HTTPStatus.FORBIDDEN)
        rel = path.lstrip("/") or "index.html"
        target = (PLANNER_DIR / rel).resolve()
        if PLANNER_DIR.resolve() not in target.parents or not target.is_file() or target.suffix.lower() not in TIPOS:
            return self.send_json({"error": "No encontrado"}, HTTPStatus.NOT_FOUND)
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", TIPOS[target.suffix.lower()])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        size = int(self.headers.get("Content-Length", "0") or 0)
        if size <= 0 or size > self.body_limit():
            raise ValueError("Cuerpo JSON vacio o demasiado grande")
        payload = json.loads(self.rfile.read(size).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("El cuerpo debe ser un objeto JSON")
        return payload

    # --- métodos --------------------------------------------------------------
    def do_OPTIONS(self) -> None:
        if not self.valid_host() or not self.allowed_origin():
            self.send_response(HTTPStatus.FORBIDDEN)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(HTTPStatus.NO_CONTENT)
        self.cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-LATTIMEX-Runtime-Token, X-LTX-Sesion")
        self.send_header("Access-Control-Max-Age", "600")
        if self.headers.get("Access-Control-Request-Private-Network") == "true":
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health" or (path == "/" and not PLANNER_DIR.exists()):
            return self.send_json({"lattimex": __version__, "engine": ENGINE_VERSION, "status": "ok"})
        if not path.startswith("/api/"):
            return self.send_static(path)
        try:
            if path == "/api/runtime":
                if self.authorize(bootstrap=True):
                    self.send_json({"runtime_id": RUNTIME_ID, "runtime_token": RUNTIME_TOKEN,
                                    "version": __version__, "engine": ENGINE_VERSION,
                                    "map": self.map_meta})
                return
            if path == "/api/auth/estado":
                if self.authorize(publica=True):
                    self.send_json({"hay_usuarios": self.acceso.hay_usuarios(), "user": self.user,
                                    "correo": bool((self.store.get_setting("smtp", {}) or {}).get("host")), "plaza": self.store.plaza()})
                return
            # Las imágenes las pide el navegador con <img>, sin encabezados propios: basta la cookie de sesión (SameSite=Strict).
            imagen = path.startswith(("/api/catalog/vehicles/", "/api/catalog/operators/")) and path.endswith(("/imagen", "/foto", "/modelo3d"))
            if imagen:
                self.user = self.acceso.sesion(self.token_sesion()) if self.valid_host() else None
                if self.user is None:
                    return self.send_json({"error": "Inicie sesión", "login": True}, HTTPStatus.UNAUTHORIZED)
            elif not self.authorize():
                return
            if path == "/api/map/roads":
                if not self.roads_path or not self.roads_path.exists():
                    raise KeyError("Este mapa no tiene capa de calles; reconstruyalo con `lattimex map`")
                body = self.roads_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.cors()
                self.end_headers()
                self.wfile.write(body)
                return
            if path.startswith("/api/engine/v1/jobs/"):
                return self.send_json(self.engine.job(path.rsplit("/", 1)[1]))
            if path == "/api/engine/v1/me":
                return self.send_json({"plan": "local", "limites": {"budget_sec": MAX_BUDGET_SEC, "max_nodes": MAX_NODES},
                                       "funciones": ["routing", "packing3d"]})
            if path == "/api/sample-instances":
                return self.send_json({"instances": []})
            if path == "/api/network/status":
                return self.send_json(self.network.metadata())
            if path == "/api/catalog/vehicles":
                return self.send_json({"vehicles": self.store.list_vehicles()})
            if path == "/api/catalog/operators":
                return self.send_json({"operators": self.store.list_operators()})
            if path == "/api/instances":
                return self.send_json({"instances": self.store.list_instances()})
            if path.startswith("/api/instances/"):
                return self.send_json(self.store.get_instance(int(path.rsplit("/", 1)[1])))
            if path == "/api/planning-state":
                return self.send_json(self.store.get_planning_state())
            if path == "/api/results-state":
                return self.send_json(self.store.get_results_state())
            if path == "/api/capture-draft":
                return self.send_json(self.store.get_capture_draft())
            if path == "/api/settings/fuel":
                return self.send_json(self.store.get_fuel())
            if path == "/api/settings/jornada":
                return self.send_json(validate_schedule(self.store.get_setting("jornada", {})))
            if path == "/api/registro":
                return self.send_json(self.registro.snapshot(self.uid()))
            if path == "/api/registro/verificar":
                return self.send_json(self.registro.verificar_bitacora())
            if path.startswith("/api/catalog/vehicles/") and path.endswith("/modelo3d"):
                archivo = self.store.ruta_modelo3d(int(path[len("/api/catalog/vehicles/"):-len("/modelo3d")]), self.data_dir / "modelos3d")
                cuerpo = archivo.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "model/gltf-binary")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.send_header("Cache-Control", "private, max-age=86400")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(cuerpo)
                return
            for base, tabla, sub in (("/api/catalog/vehicles/", "vehicles", "/imagen"), ("/api/catalog/operators/", "operators", "/foto")):
                if path.startswith(base) and path.endswith(sub):
                    archivo = self.store.ruta_imagen(tabla, int(path[len(base):-len(sub)]), self.data_dir / "imagenes")
                    cuerpo = archivo.read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}[archivo.suffix])
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.send_header("Cache-Control", "private, max-age=86400")
                    self.end_headers()
                    self.wfile.write(cuerpo)
                    return
            if path == "/api/usuarios":
                if self.user["role"] not in ("implementador", "admin"):
                    return self.send_json({"error": "Sin permiso"}, HTTPStatus.FORBIDDEN)
                return self.send_json({"usuarios": self.acceso.usuarios()})
            if path == "/api/cedis":
                return self.send_json({"cedis": self.store.list_cedis(solo_activos=False)})
            if path == "/api/map/info":
                return self.send_json(dict(self.map_meta, mapas=sorted(p.stem for p in (self.data_dir / "maps").glob("*.json")
                                                                      if not p.name.endswith(".roads.json"))))
            if path == "/api/config":
                if self.user["role"] != "implementador":
                    return self.send_json({"error": "Sin permiso"}, HTTPStatus.FORBIDDEN)
                smtp = dict(self.store.get_setting("smtp", {}) or {})
                if smtp.get("password"):
                    smtp["password"] = "********"
                return self.send_json({"plaza": self.store.plaza(), "smtp": smtp, "red": self.store.get_setting("red", {}) or {}})
            if path.startswith("/api/registro/archivos/"):
                nombre, contenido = self.registro.leer_archivo(path.rsplit("/", 1)[1])
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
                self.send_header("Content-Length", str(len(contenido)))
                self.cors()
                self.end_headers()
                self.wfile.write(contenido)
                return
            if path == "/api/planning-runs":
                return self.send_json({"runs": self.store.list_runs()})
            if path.startswith("/api/planning-runs/"):
                return self.send_json(self.store.get_run(int(path.rsplit("/", 1)[1])))
            self.send_json({"error": "Ruta API inexistente"}, HTTPStatus.NOT_FOUND)
        except (KeyError, ValueError) as exc:
            self.send_json({"error": str(exc).strip("'")}, HTTPStatus.NOT_FOUND)

    def set_cookie(self, token: str, max_age: int) -> None:
        self._cookie = f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}"

    def _write(self, method: str) -> None:
        path = urlparse(self.path).path
        self._cookie = None
        try:
            publica = path in ("/api/auth/login", "/api/auth/recuperar", "/api/auth/restablecer")
            if not self.authorize(publica=publica):
                return
            payload = self.read_json() if method != "DELETE" else {}
            if path == "/api/auth/login":
                try:
                    user, token = self.acceso.entrar(payload.get("username", ""), payload.get("password", ""), self.cliente())
                except PermissionError as exc:
                    self.registro.auditar(None, "login_fallido", "sesion", None, None, str(payload.get("username", ""))[:40])
                    return self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                self.registro.auditar(user["id"], "login", "sesion", None, None, self.cliente()[:80])
                self.set_cookie(token, 12 * 3600)
                return self.send_json({"user": user})
            if path == "/api/auth/recuperar":
                try:
                    msg = self.acceso.pedir_codigo(payload.get("username", ""), self.store.get_setting("smtp", {}))
                except OSError as exc:
                    return self.send_json({"error": f"No se pudo enviar el correo: {exc}"}, HTTPStatus.BAD_GATEWAY)
                return self.send_json({"mensaje": msg})
            if path == "/api/auth/restablecer":
                try:
                    self.acceso.restablecer(payload.get("username", ""), payload.get("codigo", ""), payload.get("password", ""))
                except PermissionError as exc:
                    return self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                return self.send_json({"ok": True})
            if path == "/api/auth/logout":
                self.acceso.salir(self.token_sesion())
                self.registro.auditar(self.uid(), "logout", "sesion")
                self.set_cookie("", 0)
                return self.send_json({"ok": True})
            if path == "/api/auth/password":
                try:
                    self.acceso.cambiar(self.uid(), payload.get("actual", ""), payload.get("nueva", ""))
                except PermissionError as exc:
                    return self.send_json({"error": str(exc)}, HTTPStatus.UNAUTHORIZED)
                self.registro.auditar(self.uid(), "cambiar_contrasena", "usuario", self.uid())
                return self.send_json({"ok": True})
            if not self.permitido(path):
                return self.send_json({"error": f"Su rol ({self.user['role_txt']}) no permite esta acción"}, HTTPStatus.FORBIDDEN)
            if self.user.get("must_change") and not path.startswith("/api/auth/"):
                return self.send_json({"error": "Cambie su contraseña antes de continuar", "cambiar": True}, HTTPStatus.FORBIDDEN)
            # usuarios
            if path == "/api/usuarios" and method == "POST":
                rol = payload.get("role", "consulta")
                if rol == "implementador" and self.user["role"] != "implementador":
                    return self.send_json({"error": "Sólo el implementador crea implementadores"}, HTTPStatus.FORBIDDEN)
                u = self.acceso.crear(payload.get("username", ""), payload.get("name", ""), rol, payload.get("password", ""),
                                      payload.get("email", ""), self.uid(), bool(payload.get("must_change", True)))
                self.registro.auditar(self.uid(), "crear", "usuario", u["id"], None, f"{u['username']} · {u['role']}")
                return self.send_json(u, HTTPStatus.CREATED)
            if path.startswith("/api/usuarios/") and method == "PUT":
                uid = int(path.rsplit("/", 1)[1])
                objetivo = self.acceso.usuario(uid)
                if self.user["role"] != "implementador" and (objetivo["role"] == "implementador" or payload.get("role") == "implementador"):
                    return self.send_json({"error": "Sólo el implementador modifica implementadores"}, HTTPStatus.FORBIDDEN)
                u = self.acceso.editar(uid, payload)
                self.registro.auditar(self.uid(), "editar", "usuario", uid, None,
                                      ", ".join(k for k in payload if k != "password") + (" · contraseña restablecida" if payload.get("password") else ""))
                return self.send_json(u)
            # CEDIS (los da de alta el implementador; las operaciones los eligen de la lista)
            if path == "/api/cedis" and method == "POST":
                c = self.store.save_cedis(payload)
                self.registro.auditar(self.uid(), "crear", "cedis", c["id"], None, f"{c['name']} · {c['lat']:.5f}, {c['lng']:.5f}")
                return self.send_json(c, HTTPStatus.CREATED)
            if path.startswith("/api/cedis/") and method == "PUT":
                c = self.store.save_cedis(payload, int(path.rsplit("/", 1)[1]))
                self.registro.auditar(self.uid(), "editar", "cedis", c["id"], None,
                                      f"{c['name']} · {'activo' if c['active'] else 'baja'}")
                return self.send_json(c)
            # mapa: descarga y construye otro rectángulo (se usa al reiniciar el Planner)
            if path == "/api/map/construir" and method == "POST":
                from . import maps as maps_mod
                nombre = "".join(c for c in str(payload.get("nombre", "")).lower() if c.isalnum() or c == "_")[:40]
                bbox = payload.get("bbox")
                if not nombre:
                    raise ValueError("Indique el nombre del mapa (letras, números o _)")
                if not (isinstance(bbox, list) and len(bbox) == 4):
                    raise ValueError("bbox debe ser [sur, oeste, norte, este]")
                bbox = [finite_number(v, minimum=-180.0, maximum=180.0, field="bbox") for v in bbox]
                if not (bbox[0] < bbox[2] and bbox[1] < bbox[3] and -90 <= bbox[0] and bbox[2] <= 90):
                    raise ValueError("Rectángulo inválido: sur < norte y oeste < este")
                fuente = self.data_dir / "osm" / f"{nombre}.osm"
                try:
                    maps_mod.download_osm(tuple(bbox), fuente)
                except ConnectionError as exc:
                    return self.send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
                meta = maps_mod.build_map(fuente, nombre, self.data_dir / "maps")
                self.registro.auditar(self.uid(), "construir", "mapa", nombre, None, ", ".join(f"{v:.4f}" for v in bbox))
                return self.send_json(dict(meta, bbox=bbox, aviso="Mapa listo. Reinicie Comercial Planner para usarlo."), HTTPStatus.CREATED)
            # configuración del implementador
            if path == "/api/config/plaza":
                plaza = "".join(c for c in str(payload.get("plaza", "")).upper() if c.isalnum())[:6]
                if not plaza:
                    raise ValueError("Clave de plaza inválida (letras o números, hasta 6)")
                self.store.set_setting("plaza", plaza)
                self.registro.auditar(self.uid(), "editar", "ajuste", "plaza", None, plaza)
                return self.send_json({"plaza": plaza})
            if path == "/api/config/smtp":
                actual = self.store.get_setting("smtp", {}) or {}
                nuevo = {k: payload.get(k, actual.get(k)) for k in ("host", "port", "user", "from", "tls")}
                nuevo["password"] = actual.get("password", "") if payload.get("password") in (None, "", "********") else payload["password"]
                self.store.set_setting("smtp", nuevo)
                self.registro.auditar(self.uid(), "editar", "ajuste", "smtp", None, str(nuevo.get("host")))
                return self.send_json({"ok": True})
            if path == "/api/config/red":
                hosts = [h.strip().lower() for h in payload.get("hosts", []) if h and all(c.isalnum() or c in ".-" for c in h.strip())]
                red = {"activa": bool(payload.get("activa")), "hosts": hosts}
                self.store.set_setting("red", red)
                self.registro.auditar(self.uid(), "editar", "ajuste", "red", None, f"{red['activa']} · {', '.join(hosts)}")
                return self.send_json(dict(red, aviso="Reinicie Comercial Planner para aplicar el modo red."))
            # modelo 3D de la unidad: GLB (glTF 2.0 binario) en base64; {"data": null} lo quita (ver docs/ESPECIFICACION_MODELO_3D.md)
            if path.startswith("/api/catalog/vehicles/") and path.endswith("/modelo3d") and method == "POST":
                ident = int(path[len("/api/catalog/vehicles/"):-len("/modelo3d")])
                crudo = payload.get("data")
                datos = None
                if crudo is not None:
                    try:
                        datos = base64.b64decode(str(crudo).split(",")[-1], validate=True)
                    except ValueError:
                        raise ValueError("El modelo debe venir en base64") from None
                r = self.store.guardar_modelo3d(ident, datos, self.data_dir / "modelos3d")
                self.registro.auditar(self.uid(), "cargar_modelo3d" if datos else "quitar_modelo3d", "vehiculo", ident, None,
                                      f"{r['archivo']} · {r.get('triangulos', 0):,} triángulos" if datos else "sin modelo 3D")
                return self.send_json(r, HTTPStatus.CREATED if datos else HTTPStatus.OK)
            # imágenes de unidad y fotos de operario
            for base, tabla, sub in (("/api/catalog/vehicles/", "vehicles", "/imagen"), ("/api/catalog/operators/", "operators", "/foto")):
                if path.startswith(base) and path.endswith(sub) and method == "POST":
                    ident = int(path[len(base):-len(sub)])
                    try:
                        datos = base64.b64decode(str(payload.get("data", "")).split(",")[-1], validate=True)
                    except ValueError:
                        raise ValueError("La imagen debe venir en base64") from None
                    r = self.store.guardar_imagen(tabla, ident, datos, self.data_dir / "imagenes", IMG_MAX[tabla])
                    self.registro.auditar(self.uid(), "cargar_imagen", "vehiculo" if tabla == "vehicles" else "operario", ident, None, r["archivo"])
                    return self.send_json(r, HTTPStatus.CREATED)
            if method == "POST":
                if path == "/api/engine/v1/solve":
                    return self.send_json(self.engine.submit(validate_solve(payload)), HTTPStatus.ACCEPTED)
                if path == "/api/network/snap":
                    points = payload.get("points")
                    if not isinstance(points, list):
                        raise ValueError("points debe ser una lista")
                    snapped = self.network.snap_points(points)[1]
                    if 2 <= len(points) <= MAX_NODES:
                        self.engine.warm(points)      # la matriz queda lista al pulsar Optimizar
                    return self.send_json({"snapped_points": snapped})
                if path == "/api/network/paths":
                    points, routes = payload.get("points"), payload.get("routes")
                    if not isinstance(points, list) or not isinstance(routes, list):
                        raise ValueError("points y routes deben ser listas")
                    return self.send_json(self.network.route_geometries(points, routes))
                if path == "/api/catalog/vehicles":
                    return self.send_json(self.store.save_vehicle(payload), HTTPStatus.CREATED)
                if path == "/api/catalog/operators":
                    return self.send_json(self.store.save_operator(payload), HTTPStatus.CREATED)
                if path == "/api/instances":
                    return self.send_json(self.store.create_instance(payload), HTTPStatus.CREATED)
                if path.startswith("/api/instances/") and path.endswith("/pendientes"):
                    ident = int(path.removeprefix("/api/instances/").removesuffix("/pendientes"))
                    return self.send_json(self.registro.mover_pendientes(ident, payload, self.uid()), HTTPStatus.CREATED)
                if path == "/api/planning-runs":
                    if "opt" in payload:
                        return self.send_json(self.registro.guardar_optimizacion(payload, self.uid()), HTTPStatus.CREATED)
                    return self.send_json(self.store.save_run(payload), HTTPStatus.CREATED)
                if path == "/api/settings/fuel/refresh":
                    return self.refresh_fuel(payload)
                if path == "/api/registro/documentos":
                    clase = str(payload.get("type", "")).upper()
                    if self.user["role"] in DOCS_ROL and clase not in DOCS_ROL[self.user["role"]]:
                        return self.send_json({"error": f"Su rol no emite documentos {clase}"}, HTTPStatus.FORBIDDEN)
                    return self.send_json(self.registro.crear_documento(payload, self.uid()), HTTPStatus.CREATED)
                if path == "/api/registro/bitacora":
                    self.registro.auditar(self.uid(), payload.get("action", ""), payload.get("entity", ""), payload.get("entity_id"),
                                          payload.get("folio"), payload.get("detail", ""))
                    return self.send_json({"ok": True}, HTTPStatus.CREATED)
                if path == "/api/registro/avisos":
                    self.registro.aviso(payload); return self.send_json({"ok": True}, HTTPStatus.CREATED)
                if path == "/api/registro/asignaciones":
                    self.registro.asignar(payload, self.uid()); return self.send_json({"ok": True}, HTTPStatus.CREATED)
                if path == "/api/registro/archivos":
                    return self.send_json(self.registro.guardar_archivo(payload, self.uid()), HTTPStatus.CREATED)
            elif method == "PUT":
                ident = path.rsplit("/", 1)[1]
                if path.startswith("/api/catalog/vehicles/"):
                    return self.send_json(self.store.save_vehicle(payload, int(ident)))
                if path.startswith("/api/catalog/operators/"):
                    return self.send_json(self.store.save_operator(payload, int(ident)))
                if path.startswith("/api/instances/"):
                    return self.send_json(self.store.update_instance(int(ident), payload))
                if path == "/api/planning-state":
                    return self.send_json(self.store.set_planning_state(payload))
                if path == "/api/results-state":
                    return self.send_json(self.store.set_results_state(payload))
                if path == "/api/capture-draft":
                    return self.send_json(self.store.set_capture_draft(payload))
                if path == "/api/settings/fuel":
                    return self.send_json(self.store.set_fuel(payload))
                if path == "/api/settings/jornada":
                    clean = validate_schedule(payload)
                    clean["vehicle_start_min"] = None      # la salida de cada unidad se elige al optimizar
                    self.store.set_setting("jornada", clean)
                    return self.send_json(clean)
                if path == "/api/registro/avisos-leidos":
                    self.registro.marcar_leidos(self.uid()); return self.send_json({"ok": True})
                if path.startswith("/api/registro/documentos/"):
                    return self.send_json(self.registro.cambiar_estado(ident, str(payload.get("status", ""))))
            elif method == "DELETE":
                if path == "/api/capture-draft":
                    return self.send_json(self.store.set_capture_draft({"draft": None}))
                if path == "/api/planning-runs":
                    return self.send_json({"ok": True, "deleted": self.store.delete_all_runs()})
                parts = path.strip("/").split("/")
                if len(parts) == 5 and parts[:2] == ["api", "instances"] and parts[3] == "guides":
                    self.store.delete_guide(int(parts[2]), int(parts[4])); return self.send_json({"ok": True})
                ident = int(path.rsplit("/", 1)[1])
                if path.startswith("/api/planning-runs/"):
                    self.store.delete_run(ident); return self.send_json({"ok": True})
                if path.startswith("/api/catalog/vehicles/"):
                    self.store.delete_vehicle(ident); return self.send_json({"ok": True})
                if path.startswith("/api/catalog/operators/"):
                    self.store.delete_operator(ident); return self.send_json({"ok": True})
                if path.startswith("/api/instances/"):
                    self.store.delete_instance(ident); return self.send_json({"ok": True})
            self.send_json({"error": "Ruta API inexistente"}, HTTPStatus.NOT_FOUND)
        except KeyError as exc:
            self.send_json({"error": str(exc).strip("'")}, HTTPStatus.NOT_FOUND)
        except RevisionConflict as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
        except sqlite3.IntegrityError as exc:
            self.send_json({"error": f"Datos incompatibles: {exc}"}, HTTPStatus.BAD_REQUEST)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:                    # noqa: BLE001
            traceback.print_exc()
            self.send_json({"error": f"Error interno: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def refresh_fuel(self, payload: dict) -> None:
        """Consulta los precios públicos de la CRE (solo en modo automático) y los guarda."""
        if self.store.get_fuel()["mode"] != "auto":
            return self.send_json({"error": "El combustible está en modo manual; no se consulta la CRE."},
                                  HTTPStatus.CONFLICT)
        lat, lng = payload.get("lat"), payload.get("lng")
        center = (float(lat), float(lng)) if isinstance(lat, (int, float)) and isinstance(lng, (int, float)) \
            else self.store.fuel_center()
        try:
            summary = fuel_mod.fetch_summary(center)
        except Exception as exc:                    # noqa: BLE001 - red, formato o servicio caído
            return self.send_json({"error": f"No se pudo consultar la CRE: {exc}"}, HTTPStatus.BAD_GATEWAY)
        self.send_json(self.store.set_fuel({"auto": summary}))

    def do_POST(self) -> None:
        self._write("POST")

    def do_PUT(self) -> None:
        self._write("PUT")

    def do_DELETE(self) -> None:
        self._write("DELETE")


def load_map(maps_dir: Path, name: str | None) -> tuple[Path, Path, dict]:
    """Localiza el mapa y comprueba su huella antes de deserializarlo."""
    metas = sorted(maps_dir.glob("*.json"))
    metas = [m for m in metas if not m.name.endswith(".roads.json")]
    if name:
        metas = [m for m in metas if m.stem == name]
    if not metas:
        raise FileNotFoundError(
            f"No hay mapas en {maps_dir}. Construya uno con:\n"
            "  python -m lattimex map --osm su_ciudad.osm --name su_ciudad")
    meta = json.loads(metas[0].read_text(encoding="utf-8"))
    graph = maps_dir / f"{meta['name']}.gpickle"
    digest = hashlib.sha256(graph.read_bytes()).hexdigest()
    if not secrets.compare_digest(digest, meta["graph_sha256"]):
        raise RuntimeError(f"La huella de {graph.name} no coincide con {metas[0].name}; reconstruya el mapa.")
    return graph, maps_dir / f"{meta['name']}.roads.json", meta


def map_bbox(roads: Path, meta: dict) -> list[float] | None:
    """Rectángulo (sur, oeste, norte, este) que cubre el mapa: el de la metadata o, en mapas anteriores, el de la capa de calles."""
    if meta.get("bbox"):
        return meta["bbox"]
    try:
        with roads.open("rb") as fh:
            cabeza = fh.read(4096).decode("utf-8", "ignore")
        i = cabeza.index('"bbox":[') + 8
        return [float(x) for x in cabeza[i:cabeza.index("]", i)].split(",")]
    except (OSError, ValueError):
        return None


class ExclusiveHTTPServer(ThreadingHTTPServer):
    """Un solo servidor por puerto. En Windows, SO_REUSEADDR permite que dos procesos escuchen en el
    mismo puerto sin error y el navegador puede terminar hablando con el equivocado."""

    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def serve(data_dir: Path, port: int = DEFAULT_PORT, map_name: str | None = None,
          origins: tuple[str, ...] = DEFAULT_ORIGINS) -> ThreadingHTTPServer:
    data_dir.mkdir(parents=True, exist_ok=True)
    graph, roads, meta = load_map(data_dir / "maps", map_name)
    print(f"Datos: {data_dir.resolve()}  (otra carpeta: --data CARPETA)")
    print(f"Mapa: {meta['name']} ({meta['nodes']:,} nodos) · {meta['attribution']}")
    Handler.store = LocalStore(data_dir / "lattimex.sqlite3")
    Handler.registro = Registro(Handler.store, data_dir / "archivos")
    Handler.acceso = Acceso(Handler.store)
    Handler.data_dir = data_dir
    red = Handler.store.get_setting("red", {}) or {}
    Handler.hosts_red = tuple(red.get("hosts") or ()) if red.get("activa") else ()
    Handler.engine = Engine(graph)
    Handler.network = Handler.engine.maps
    Handler.origins = tuple(o.rstrip("/") for o in origins)
    Handler.roads_path, Handler.map_meta = roads, {k: meta[k] for k in ("name", "nodes", "attribution")}
    Handler.map_meta["bbox"] = map_bbox(roads, meta)
    # Modo red (lo activa el implementador): escucha en la red de la empresa y sólo atiende los nombres o IP autorizados.
    server = ExclusiveHTTPServer(("0.0.0.0" if Handler.hosts_red else "127.0.0.1", port), Handler)
    if Handler.hosts_red:
        print(f"Modo red: también en {', '.join(f'http://{h}:{server.server_address[1]}/' for h in Handler.hosts_red)}")
    print(f"LATTIMEX local {__version__} · motor {ENGINE_VERSION} · core {Handler.engine.runtime.CORE_SHA}")
    print(f"Escuchando en http://127.0.0.1:{server.server_address[1]}  ·  origenes: {', '.join(Handler.origins)}")
    print(f"Planner: http://127.0.0.1:{server.server_address[1]}/" if PLANNER_DIR.exists()
          else "No se encontró el Planner (lattimex/planner_v2).")
    return server
