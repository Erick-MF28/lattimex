# -*- coding: utf-8 -*-
"""Motor LATTIMEX (PRIVADO — vive solo en el volumen /engine del worker).

Pipeline: routing SENDA5 C++ (SENDA 1.0 con pocas entregas por unidad; matriz vial + capacidad
efectiva alpha*V, con escalera de alpha si la carga no cabe en la flota exacta)
-> empaque 3D por ruta en la variante pedida (P3L desde 1.1.0; respaldo: ExtremePoint3D), y todo
   acomodo pasa por el verificador estricto (p3l_packer.verify)
-> mediacion con flota fija (invertir/rotar rutas, reubicar clientes fallidos)
-> solo si una ruta sigue sin caber: se relaja el orden de descarga en esa ruta y se informa
   (advertencias, lifo_respetado=False)
-> re-optimizacion warm-start con revalidacion de empaque.

Entrada/salida: dicts JSON del contrato pen3q.lattimex.solve.v1 (ver docs/API_LOCAL.md).
"""
from __future__ import annotations

import ctypes
import hashlib
import math
import os
import sys
import time
from array import array
from pathlib import Path

import loading3d
import p3l_packer
import h4_packer
from loading3d import ExtremePoint3D, LoadingOptions
from contracts import options_for_variant
from terminal_mediator import route_request, _items_by_customer
from effective_capacity import DEFAULT_ALPHAS, FALLBACK_ALPHA
from operational_access import evaluate_access, evaluate_stops

# H2: plan de descarga por entrega con tres puertas (trasera, laterales) y un
# maximo de cajas que el operador puede apartar temporalmente.
ACCESO_MAX_MOV = 3
# Rescate local: resecuencia rutas con entregas en exceso, re-empaca y
# re-evalua el acceso; nunca cambia la flota ni sube la ruta mas de 5 %.
RESCATE = os.environ.get("LATTIMEX_RESCATE", "1") != "0"
RESCATE_GUARDA_DIST = 1.05
RESCATE_RONDAS = 3
RESCATE_CANDIDATOS = {"fast": 6, "thorough": 12}

DIR = Path(__file__).resolve().parent
# Núcleos de ruteo. LATTIMEX_CORE2 = SENDA2 (desde 1.1.0) y LATTIMEX_CORE = SENDA (1.0.0); ambos
# exponen la misma interfaz C. lattimex.native.configure() fija las dos rutas.
LIB_PATH = Path(os.environ.get("LATTIMEX_CORE") or DIR / "libsenda.so")
# LATTIMEX_CORE3 = SENDA3 (desde 1.2.0): la misma interfaz y, con menos de 125 nodos, el mismo algoritmo
# que SENDA2; desde 125 nodos corre el bucle de cadenas vecinas (paper/guia_senda3.pdf). Si está, ocupa
# el lugar de SENDA2 y el motor lo informa como "senda3".
# SENDA5 (1.3.0) tiene prioridad; conserva la interfaz y la selección histórica de rutas cortas.
_CORE2 = os.environ.get("LATTIMEX_CORE5") or os.environ.get("LATTIMEX_CORE3") or os.environ.get("LATTIMEX_CORE2")
LIB2_PATH = Path(_CORE2) if _CORE2 else None
NUCLEO2 = "senda5" if os.environ.get("LATTIMEX_CORE5") else ("senda3" if os.environ.get("LATTIMEX_CORE3") else "senda2")
CORE_SHA = hashlib.sha256((LIB2_PATH or LIB_PATH).read_bytes()).hexdigest()[:12]
from lattimex import ENGINE_VERSION
import adaptativo
# Selección del núcleo: "auto" (predeterminado), "senda5", "senda3", "senda2" (sinónimos: el núcleo cargado) o "senda".
# En "auto" se usa ese núcleo salvo con
# menos de RUTAS_CORTAS entregas por unidad, donde SENDA 1.0 fue mejor (paper/guia_senda2.pdf, §2.4:
# +3.0 % de SENDA2 en X con menos de 6 clientes por ruta; -0.9 % con 12 o más).
ROUTER = os.environ.get("LATTIMEX_ROUTER", "auto").lower()
RUTAS_CORTAS = 6

# Perfiles de esfuerzo. 'fast' es el predeterminado: prioriza entregar una
# solucion factible en segundos. 'thorough' agota el esfuerzo de empaque para
# exprimir la ocupacion y respetar el orden de descarga siempre que sea posible.
PERFILES = {
    "fast":     {"reinicios": 1.0, "sondeo_lifo": 45,   "reloj": 3.0},
    "thorough": {"reinicios": 4.0, "sondeo_lifo": 10000, "reloj": 8.0},
}

# Reparto del presupuesto de ruteo (budget_sec). El empaque 3D corre con su
# propio reloj de pared (limite_total), derivado del perfil.
FRACCION_RUTEO = 0.55
REOPT_MIN, REOPT_MAX = 0.25, 0.45
# Escalera de capacidad efectiva: si la carga no cabe en k vehiculos con alpha*V
# se relaja alpha por pasos hasta 1.0 antes de rechazar el trabajo.
PASO_ALPHA = 0.10
# P3L: tope por ruta en ms (perfil fast; thorough lo multiplica por 4), medido en paper/guia_senda2.pdf.
P3L_MS = 50.0
# R3L (ruteo con revisión de carga en la búsqueda) sólo con fleet_mode="up_to" e instancias pequeñas:
# cada revisión re-acomoda la ruta completa y con rutas de 60-75 cajas cuesta 15-300 ms.
R3L_MAX_CLIENTES = 60
R3L_MAX_CAJAS_POR_UNIDAD = 30
R3L_FRAC_SENDA2 = 0.3
# Mediacion con flota fija: rondas y candidatos evaluados por ronda.
MEDIACION_RONDAS = 3
MEDIACION_CANDIDATOS = 24
MEDIACION_VECINDAD = 3

# Portafolio de ruteo (SENDA): rejilla config x semilla en hilos del nucleo con
# reduccion determinista entre candidatos; el presupuesto por corrida depende de los hilos. El
# worker tiene cpus: 2.0 en docker-compose. LATTIMEX_PORTAFOLIO=0 usa una
# sola corrida.
PORTAFOLIO = os.environ.get("LATTIMEX_PORTAFOLIO", "1") != "0"
HILOS = max(1, int(os.environ.get("LATTIMEX_THREADS", "2")))
# Dos configuraciones complementarias del ALNS: vecindad estrecha, reparacion
# dura y destrucciones medianas; vecindad amplia (+or-opt3), penalizacion
# adaptativa y destrucciones chicas. Medido 2026-09-01 (ruteo puro, 3 semillas,
# 6 s): -0.3..-0.6 % de distancia en 120-200 destinos y varianza casi nula
# entre semillas frente a la corrida unica; sin efecto bajo 60 destinos.
#            k   moves  penalty  d_min  d_max
CONFIGS = [(15,   3,      0,     0.10,  0.35),
           (25,   7,      1,     0.05,  0.20)]
# SENDA2: tres configuraciones (todas con or-opt3, por ser flota fija); pulido modo 3 = tope
# min(0.02 s, 20 % restante) por nuevo mejor, 2 pasadas de intercambio, 50 llamadas de pulido y sin
# corte por estancamiento (medido: el corte no cambia la calidad, sólo la latencia).
CONFIGS2 = [(15,   7,      0,     0.10,  0.35),
            (25,   7,      0,     0.10,  0.35),
            (25,   7,      1,     0.10,  0.35)]
SENDA2_POLISH, SENDA2_SWAP, SENDA2_CALLS, SENDA2_STAGNATION = 3, 2, 50, 0
SEMILLAS_POR_CONFIG = 2
# Normalizacion de la demanda escalar: capacidad = ESCALA sin importar si se
# rutea por peso o por volumen. El nucleo fija su penalizacion de capacidad con
# maxDist/maxDem (acotada a [0.5, 1000]); con volumenes en cm3 (~1e7) el
# cociente se saturaba en 0.5 y la busqueda operaba fuera de escala.
NORMALIZAR = os.environ.get("LATTIMEX_NORMALIZAR", "1") != "0"
ESCALA_DEMANDA = 100_000
# Experimental (H3): presupuesto del portafolio en ITERACIONES de ALNS por
# corrida en vez de segundos de pared. 0 = pared (comportamiento actual).
ITER_BUDGET = int(os.environ.get("LATTIMEX_ITER_BUDGET", "0"))

I32P = ctypes.POINTER(ctypes.c_int32)
I64P = ctypes.POINTER(ctypes.c_int64)
U64P = ctypes.POINTER(ctypes.c_uint64)
F64P = ctypes.POINTER(ctypes.c_double)


def _load_core(path: Path):
    lib = ctypes.CDLL(str(path))
    lib.senda_solve.restype = ctypes.c_int
    lib.senda_solve.argtypes = [ctypes.c_int, F64P, F64P, I32P, I32P,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, I32P, ctypes.c_int, I32P, ctypes.c_int,
        ctypes.c_double, ctypes.c_uint64, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        I32P, ctypes.c_int, I64P]
    multi = getattr(lib, "senda_solve_multi_par", None)
    if multi is not None:
        multi.restype = ctypes.c_int
        multi.argtypes = [ctypes.c_int, F64P, F64P, I32P, I32P,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, I32P, ctypes.c_int, I32P, ctypes.c_int,
            U64P, ctypes.c_int,
            I32P, I32P, I32P, I32P, I64P, I32P, I32P, I32P, F64P, F64P, F64P, F64P, I64P,
            ctypes.c_int, ctypes.c_int, ctypes.c_double, I32P, ctypes.c_int, I64P]
    return lib, multi


_LIB, _MULTI = _load_core(LIB_PATH)
_LIB2, _MULTI2 = _load_core(LIB2_PATH) if LIB2_PATH else (None, None)


def _elegir_nucleo(router: str | None, clientes: int, unidades: int) -> str:
    """Nombre del núcleo a usar: NUCLEO2 ('senda5', 'senda3' o 'senda2', según la biblioteca cargada) o 'senda'."""
    pedido = (router or ROUTER or "auto").lower()
    if _LIB2 is None or pedido == "senda":
        return "senda"
    if pedido in ("senda2", "senda3", "senda5"):
        return NUCLEO2
    return "senda" if unidades > 0 and clientes / unidades < RUTAS_CORTAS else NUCLEO2


def _variant(constraints: dict) -> str:
    sup = bool(constraints.get("support", True))
    fra = bool(constraints.get("fragility", True))
    lifo = bool(constraints.get("lifo", True))
    if sup and fra and lifo:
        return "all-constraints"
    if not sup and fra and lifo:
        return "no-support"
    if sup and not fra and lifo:
        return "no-fragility"
    if sup and fra and not lifo:
        return "no-lifo"
    if not sup and not fra and not lifo:
        return "loading-only"
    if not sup and fra and not lifo:
        return "fragility-only"
    if sup and not fra and not lifo:
        return "support-only"
    return "all-constraints"   # combinaciones no mapeadas: la mas conservadora


def _normalized_source(req: dict, relaxed_fleet: int) -> dict:
    veh = req["vehicle"]
    L, W, H = [float(x) for x in veh["cargo_cm"]]
    items = []
    for p in req["packages"]:
        l, w, h = [float(x) for x in p["dims_cm"]]
        items.append({
            "id": str(p["id"]),
            "customer_id": int(p["node"]),
            "dimensions_cm": [l, w, h],
            "volume_cm3": l * w * h,
            "weight_kg": float(p.get("weight_kg", 0)),
            "fragile": bool(p.get("fragile", False)),
            "stackable": bool(p.get("stackable", True)),
            "keep_upright": bool(p.get("keep_upright", False)),
            "load_bearing_strength": 0.0 if p.get("fragile") or not p.get("stackable", True) else 1.0,
        })
    nodes = [{"id": i} for i in range(len(req["matrix_m"]))]
    return {
        "_adaptive": req.get("_adaptive") if "rear" in (veh.get("doors") or ["rear"]) else None,
        "name": "lattimex-job",
        "vehicle": {
            "capacity": min(L * W * H, float(veh.get("max_volume_cm3", L * W * H))),
            "maxWeightKg": float(veh["max_weight_kg"]),
            "cargoDimensions": [L, W, H],
            "available": relaxed_fleet,
        },
        "nodes": nodes,
        "items": items,
    }


def _route_loads(source: dict, routes: list[list[int]]) -> list[tuple[float, float]]:
    per_v, per_w = {}, {}
    for it in source["items"]:
        per_v[it["customer_id"]] = per_v.get(it["customer_id"], 0.0) + it["volume_cm3"]
        per_w[it["customer_id"]] = per_w.get(it["customer_id"], 0.0) + it["weight_kg"]
    return [(sum(per_v.get(c, 0.0) for c in r), sum(per_w.get(c, 0.0) for c in r)) for r in routes]


def _dual_ok(source: dict, routes: list[list[int]], alpha_cap: float) -> bool:
    max_w = source["vehicle"]["maxWeightKg"]
    for vol, wei in _route_loads(source, routes):
        if vol > alpha_cap + 1e-6 or wei > max_w + 1e-6:
            return False
    return True


def _route_distance_m(matrix: list[list[float]], route: list[int]) -> float:
    d, prev = 0.0, 0
    for node in route:
        d += matrix[prev][node]; prev = node
    return d + matrix[prev][0]


def _total_distance(matrix, routes) -> float:
    return sum(_route_distance_m(matrix, r) for r in routes)


def _ensure_route_count(routes: list[list[int]], count: int) -> list[list[int]]:
    """Garantiza una ruta no vacia por unidad seleccionada.

    El nucleo interpreta vehicle_hint como maximo. Dividir la ruta mas larga
    conserva los limites individuales de volumen y peso de cada vehiculo.
    """
    routes = [list(route) for route in routes if route]
    target = min(max(1, int(count)), sum(len(route) for route in routes))
    while len(routes) < target:
        index = max(range(len(routes)), key=lambda i: len(routes[i]))
        route = routes[index]
        if len(route) < 2:
            break
        cut = len(route) // 2
        routes[index:index + 1] = [route[:cut], route[cut:]]
    return routes


def _exact_fleet_warm(matrix, demands, capacity, fleet_count):
    """Constructor de flota exacta; si no cabe en k rutas, respaldo con reparación de la asignación
    (exact_fleet_repair, desde 1.1.0)."""
    try:
        return _exact_fleet_greedy(matrix, demands, capacity, fleet_count)
    except ValueError:
        from exact_fleet_repair import repair_assignment
        routes = repair_assignment(matrix, demands, capacity, fleet_count)
        if routes is None:
            raise
        return routes


def _exact_fleet_greedy(matrix, demands, capacity, fleet_count):
    """Construye exactamente k rutas antes de optimizar, sin post-split."""
    nodes = sorted(demands, key=lambda node: (-demands[node], node))
    if len(nodes) < fleet_count:
        raise ValueError("No hay suficientes destinos para las unidades seleccionadas")
    seeds = [max(nodes, key=lambda node: matrix[0][node])]
    while len(seeds) < fleet_count:
        seeds.append(max((node for node in nodes if node not in seeds),
                         key=lambda node: min(matrix[node][seed] for seed in seeds)))
    routes = [[seed] for seed in seeds]
    loads = [demands[seed] for seed in seeds]
    target = sum(demands.values()) / fleet_count
    for node in nodes:
        if node in seeds:
            continue
        choices = [i for i in range(fleet_count) if loads[i] + demands[node] <= capacity]
        if not choices:
            raise ValueError("La carga no cabe en exactamente las unidades seleccionadas")
        index = min(choices, key=lambda i: (matrix[node][seeds[i]] +
                    matrix[0][seeds[i]] * 0.08 * (loads[i] / max(target, 1.0)), loads[i]))
        routes[index].append(node)
        loads[index] += demands[node]
    ordered = []
    for route in routes:
        remaining, current, sequence = set(route), 0, []
        while remaining:
            nxt = min(remaining, key=lambda node: matrix[current][node])
            sequence.append(nxt); remaining.remove(nxt); current = nxt
        ordered.append(sequence)
    return ordered


def _escalera_alpha(alpha: float):
    """alpha, alpha+paso, ..., 1.0 (siempre termina en la capacidad nominal)."""
    valor = alpha
    while valor < 1.0 - 1e-9:
        yield round(valor, 4)
        valor += PASO_ALPHA
    yield 1.0


def _normalizar_demandas(demands_map: dict, capacity: float) -> tuple[dict, int]:
    """Demanda entera relativa a la capacidad (= ESCALA). Redondeo hacia arriba:
    nunca declara factible una carga que no cabe (error <= n/ESCALA)."""
    if not NORMALIZAR:
        return {k: int(round(v)) for k, v in demands_map.items()}, int(capacity)
    factor = ESCALA_DEMANDA / float(capacity)
    return {k: max(1, int(math.ceil(v * factor - 1e-9))) for k, v in demands_map.items()}, ESCALA_DEMANDA


def _solve_routing(matrix, demands_map, capacity, n, seed, budget_sec, warm=None, fleet_hint=-1,
                   portafolio: bool | None = None, stats: dict | None = None, router: str | None = None):
    flat = array("i", [0] * (n * n))
    for a in range(n):
        base, row = a * n, matrix[a]
        for b in range(n):
            flat[base + b] = int(round(row[b]))
    dem_norm, cap_int = _normalizar_demandas(demands_map, capacity)
    dem = array("i", [0] * n)
    for node, value in dem_norm.items():
        dem[node] = int(value)
    customers = array("i", [i for i in range(1, n) if demands_map.get(i, 0) > 0])
    if warm:
        init = array("i", [])
        for r in warm:
            init.extend(r); init.append(-1)
        init.append(-2)
        init_len = len(init)
    else:
        init = array("i", [-2]); init_len = 0
    out_cap = 4 * n + 16
    out = array("i", [0] * out_cap)
    info = (ctypes.c_int64 * 10)()
    k_def = min(25, max(1, len(customers) - 1))
    nucleo = _elegir_nucleo(router, len(customers), int(fleet_hint))
    lib, multi = (_LIB2, _MULTI2) if nucleo == NUCLEO2 else (_LIB, _MULTI)
    configs = CONFIGS2 if nucleo == NUCLEO2 else CONFIGS
    usar_multi = (PORTAFOLIO if portafolio is None else portafolio) and multi is not None \
        and len(customers) >= 8
    if usar_multi:
        nconf = len(configs)
        nseeds = SEMILLAS_POR_CONFIG
        trabajos = nconf * nseeds
        # SENDA5 ya cuenta el pulido inicial dentro de cada corrida. Los núcleos
        # anteriores conservan el descuento por ese 12 % de trabajo adicional.
        factor_pulido = 1.0 if nucleo == "senda5" else 1.12
        por_corrida = max(0.05, float(budget_sec) * HILOS / trabajos / factor_pulido)
        seeds = (ctypes.c_uint64 * nseeds)(*[(int(seed) + 7919 * i) & 0x7FFFFFFF for i in range(nseeds)])
        cfg_k = (ctypes.c_int32 * nconf)(*[min(c[0], k_def) for c in configs])
        cfg_mv = (ctypes.c_int32 * nconf)(*[c[1] for c in configs])
        cfg_pen = (ctypes.c_int32 * nconf)(*[c[2] for c in configs])
        modo = 1 if ITER_BUDGET > 0 else 0
        cfg_mode = (ctypes.c_int32 * nconf)(*([modo] * nconf))       # 0 pared, 1 iteraciones
        cfg_iters = (ctypes.c_int64 * nconf)(*([ITER_BUDGET] * nconf))
        if nucleo == NUCLEO2:
            cfg_polish = (ctypes.c_int32 * nconf)(*([SENDA2_POLISH] * nconf))
            cfg_swap = (ctypes.c_int32 * nconf)(*([SENDA2_SWAP] * nconf))
            cfg_calls = (ctypes.c_int32 * nconf)(*([SENDA2_CALLS] * nconf))
            cfg_stag = (ctypes.c_int64 * nconf)(*([SENDA2_STAGNATION] * nconf))
        else:
            cfg_polish = (ctypes.c_int32 * nconf)(*([1] * nconf))    # pulido temporizado
            cfg_swap = (ctypes.c_int32 * nconf)(*([-1] * nconf))
            cfg_calls = (ctypes.c_int32 * nconf)(*([-1] * nconf))
            cfg_stag = I64P()
        cfg_dmin = (ctypes.c_double * nconf)(*[c[3] for c in configs])
        cfg_dmax = (ctypes.c_double * nconf)(*[c[4] for c in configs])
        cfg_cand = (ctypes.c_double * nconf)(*([0.08] * nconf))
        cfg_bpb = (ctypes.c_double * nconf)(*([0.15] * nconf))
        rc = multi(n, F64P(), F64P(),
            (ctypes.c_int32 * len(flat)).from_buffer(flat),
            (ctypes.c_int32 * n).from_buffer(dem), cap_int, 0, int(fleet_hint),
            (ctypes.c_int32 * len(customers)).from_buffer(customers), len(customers),
            (ctypes.c_int32 * len(init)).from_buffer(init), init_len,
            seeds, nseeds,
            cfg_k, cfg_mv, cfg_pen, cfg_mode, cfg_iters, cfg_polish, cfg_swap, cfg_calls,
            cfg_dmin, cfg_dmax, cfg_cand, cfg_bpb, cfg_stag,
            HILOS, nconf, por_corrida,
            (ctypes.c_int32 * out_cap).from_buffer(out), out_cap, info)
    else:
        rc = lib.senda_solve(n, F64P(), F64P(),
            (ctypes.c_int32 * len(flat)).from_buffer(flat),
            (ctypes.c_int32 * n).from_buffer(dem), cap_int, 0, int(fleet_hint),
            (ctypes.c_int32 * len(customers)).from_buffer(customers), len(customers),
            (ctypes.c_int32 * len(init)).from_buffer(init), init_len,
            float(budget_sec), int(seed) & 0x7FFFFFFF,
            k_def, 3, 0,
            (ctypes.c_int32 * out_cap).from_buffer(out), out_cap, info)
    if rc != 0:
        raise RuntimeError(f"routing rc={rc}")
    if stats is not None:
        stats.update({"iters": int(info[1]), "evals": int(info[2]), "dist": int(info[3]),
                      "multi": bool(usar_multi), "router": nucleo})
    routes, cur = [], []
    for i in range(int(info[0])):
        v = out[i]
        if v == -2:
            break
        if v == -1:
            if cur:
                routes.append(cur)
            cur = []
        else:
            cur.append(v)
    if cur:
        routes.append(cur)
    return routes


def _sin_lifo(variant: str) -> str:
    """Variante equivalente pero sin exigir orden de descarga."""
    mapa = {"all-constraints": "no-lifo", "no-support": "fragility-only",
            "no-fragility": "no-lifo", "no-lifo": "no-lifo", "loading-only": "loading-only"}
    mapa.update({"fragility-only": "fragility-only", "support-only": "support-only"})
    return mapa.get(variant, "no-lifo")


def _con_lifo(variant: str) -> str | None:
    """La misma variante exigiendo además el orden de descarga (None si ya lo exige)."""
    return {"no-lifo": "all-constraints", "loading-only": "lifo-only",
            "fragility-only": "no-support", "support-only": "no-fragility"}.get(variant)


def _restarts_por_tamano(n_items: int, apurado: bool, factor: float = 1.0) -> tuple:
    """Esfuerzo de empaque segun el tamano de la ruta y el tiempo restante.

    El empacador es O(items^2) por reinicio: con rutas de 100 bultos, 16
    reinicios cuestan minutos. Las rutas grandes ya vienen holgadas por la
    capacidad efectiva alpha, asi que necesitan menos intentos.
    """
    if apurado:
        return (2,)
    if n_items > 80:
        base = (2, 8)
    elif n_items > 40:
        base = (4, 12)
    elif n_items > 20:
        base = (8, 24)
    else:
        base = (16, 64)
    if factor == 1.0:
        return base
    return tuple(min(64, max(1, int(round(r * factor)))) for r in base)


def _pack_route(source, route, index, items_idx, variant, cache, restarts=None,
                deadline=None, perfil=None, relajar=False):
    """Empaca una ruta en la variante pedida (o sin LIFO si relajar=True).

    1. P3L (native/p3l.cpp) con rotación horizontal. Si la variante no exige orden de descarga, P3L
       lo intenta de todos modos: sin él coloca las cajas sin mirar el orden de entrega y el
       operador tendría que mover muchas en cada parada;
    2. si no coloca todo, el empacador de puntos extremos de 1.0.0 en la MISMA variante (puede usar
       las 6 orientaciones de cajas sin keep_upright; sin LIFO acerca a la puerta lo que se entrega
       primero);
    3. sin LIFO y si 2 tampoco coloca todo, P3L sin orden de descarga;
    4. todo acomodo pasa por p3l_packer.verify (semántica de Gendreau/Krebs, incluido el caso de una
       caja posterior encima de una anterior); si no la cumple, la ruta queda sin resolver.
    Nunca relaja el orden de descarga por su cuenta: eso lo decide _solve_uniform al final."""
    var_actual = _sin_lifo(variant) if relajar else variant
    inicio = time.perf_counter()
    key = hashlib.sha256(repr((var_actual, tuple(route), source["vehicle"])).encode()).hexdigest()
    cfg = PERFILES.get(perfil or "fast", PERFILES["fast"])
    n_items = sum(len(items_idx.get(c, ())) for c in route)
    apurado = bool(deadline and time.perf_counter() > deadline)
    if restarts is None:
        restarts = _restarts_por_tamano(n_items, apurado, cfg["reinicios"])
    esfuerzo = int(max(restarts))
    cached = cache.get(key)
    if cached and (cached.get("status") == "heuristic-feasible" or cached.get("_esfuerzo", 0) >= esfuerzo):
        return cached
    veh = source["vehicle"]
    cargo = list(veh["cargoDimensions"])
    rank = {c: k + 1 for k, c in enumerate(route)}
    meta = {it["id"]: it for c in route for it in items_idx.get(c, ())}
    total_v = sum(it["volumeCm3"] for it in meta.values())
    total_w = sum(it["weightKg"] for it in meta.values())
    def exhausted():
        return deadline is not None and time.perf_counter() >= deadline
    def unfinished():
        # No almacenar como prueba de imposibilidad el agotamiento del reloj.
        return dict(status="heuristic-unresolved", certified=False,
                    conflicts=[{"reason": "tiempo-agotado"}], placements=[],
                    unplacedItems=[dict(guideId=it["guideId"], clientIndex=it["clientIndex"],
                                        volumeCm3=it["volumeCm3"]) for it in meta.values()],
                    unplacedVolumeCm3=total_v, variant_used=var_actual, lifo_respetado=not relajar,
                    packer="sin-tiempo")
    if exhausted():
        return unfinished()
    report = None
    if p3l_packer.AVAILABLE and total_v <= float(veh["capacity"]) + 1e-6 \
            and total_w <= float(veh["maxWeightKg"]) + 1e-6:
        items = [{"id": it["id"], "dims": it["dimensionsCm"], "rank": rank[it["clientIndex"]], "fragile": it["fragile"]}
                 for it in meta.values()]
        seed = int(hashlib.sha256(repr(tuple(route)).encode()).hexdigest()[:8], 16)
        report = adaptativo.lateral_report(sys.modules[__name__], items, cargo, var_actual, meta, rank,
                                            seed, total_v, total_w, veh, deadline, source.get("_adaptive"))
        if report is None and not exhausted():
            report = _acomodo_piso(items, cargo, var_actual, meta, rank, P3L_MS * cfg["reinicios"], seed, total_v, total_w, veh, deadline)
        if report is None:
            report = _p3l_report(items, cargo, _con_lifo(var_actual) or var_actual, var_actual, meta, rank,
                                 P3L_MS * cfg["reinicios"], seed, total_v, total_w, veh, deadline)
    if report is None:
        if exhausted():
            return unfinished()
        report = _pack_route_ep(source, route, index, items_idx, var_actual, {}, restarts=restarts,
                                deadline=deadline, perfil=perfil)
        if report.get("status") == "heuristic-feasible":
            if report.get("variant_used") != var_actual:
                motivo = "variante-relajada"
            else:
                motivo = _verificar(report.get("placements") or [], cargo, var_actual)
            if motivo is not None:
                report = dict(report, status="heuristic-unresolved", certified=False,
                              conflicts=[{"reason": motivo}],
                              unplacedItems=[{"guideId": it["guideId"], "clientIndex": it["clientIndex"],
                                              "volumeCm3": it["volumeCm3"]} for it in meta.values()],
                              unplacedVolumeCm3=total_v)
        report["packer"] = "extreme-point-3d"
        if report.get("status") != "heuristic-feasible" and _con_lifo(var_actual) and p3l_packer.AVAILABLE                 and total_v <= float(veh["capacity"]) + 1e-6 and total_w <= float(veh["maxWeightKg"]) + 1e-6:
            report = _p3l_report(items, cargo, var_actual, var_actual, meta, rank,
                                 P3L_MS * cfg["reinicios"], seed, total_v, total_w, veh, deadline) or report
    if exhausted() and report.get("status") != "heuristic-feasible":
        return unfinished()
    report["variant_used"] = var_actual
    report["lifo_respetado"] = var_actual == variant
    report["_esfuerzo"] = esfuerzo
    report["_segundos"] = time.perf_counter() - inicio
    cache[key] = report
    return report


PISO_FRACCION = 0.85        # 2.0.8: bases que se esperan por capa, como fracción del piso
PISO_INTENTOS = 4           # techos que se prueban antes del acomodo normal (2.0.11: 4, antes 3)


def _acomodo_piso(items, cargo, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh, deadline=None):
    """Con ocupación baja (2.0.8), un acomodo que facilite la descarga: lo más bajo posible, usando todo el piso, y lo
    que se entrega primero hacia la puerta. Es el mismo P3L (con orden de descarga) con el techo bajado: primero al
    número de capas de la caja más alta que pide el volumen total (con PISO_FRACCION del piso por capa), luego
    una capa más, hasta PISO_INTENTOS. Si ninguno coloca todo, None y sigue el acomodo normal. El acomodo cabe en la
    caja real y se verifica igual que cualquier otro."""
    L, W, H = (float(c) for c in cargo)
    alto = max(float(it["dims"][2]) for it in items)
    # 2.0.11: el primer techo sale del volumen (cajas bajas se apilan dentro de una capa de la más alta); antes, del
    # área de las bases, que pedía una capa por cada base aunque las cajas bajas cupieran dos en una capa.
    capas = max(1, math.ceil(total_v / (PISO_FRACCION * L * W * alto)))
    var_orden = _con_lifo(var_actual) or var_actual
    for k in range(capas, capas + PISO_INTENTOS):
        techo = k * alto
        if techo >= H - 1e-6 or total_v > PISO_FRACCION * L * W * techo:
            if techo >= H - 1e-6:
                return None
            continue
        rep = _p3l_report(items, [L, W, techo], var_orden, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh, deadline)
        if rep is not None and _verificar(rep["placements"], cargo, var_actual) is None:
            rep["packer"] += "-bajo"
            rep["techo_cm"] = techo
            return rep
    return None


P3L_MS_ORDEN = 500.0        # último intento con orden de descarga, sólo sobre las rutas finales
P3L_ORDEN_TOPE_S = 3.0      # tope total de ese intento por solución


def _pulir_orden(source, route, report, items_idx, variant, deadline=None):
    """Si el acomodo final de una ruta no respeta el orden de descarga (porque se relajó o porque la
    variante no lo exige), reintenta P3L con orden y más tiempo. Devuelve el reporte nuevo o None."""
    var_orden = variant if _sin_lifo(variant) != variant else _con_lifo(variant)
    if not (p3l_packer.AVAILABLE and var_orden and report.get("status") == "heuristic-feasible"):
        return None
    veh = source["vehicle"]
    cargo = list(veh["cargoDimensions"])
    if _verificar(report.get("placements") or [], cargo, var_orden) is None:
        return None
    rank = {c: k + 1 for k, c in enumerate(route)}
    meta = {it["id"]: it for c in route for it in items_idx.get(c, ())}
    items = [{"id": it["id"], "dims": it["dimensionsCm"], "rank": rank[it["clientIndex"]], "fragile": it["fragile"]}
             for it in meta.values()]
    seed = int(hashlib.sha256(repr(tuple(route)).encode()).hexdigest()[:8], 16)
    nuevo = _p3l_report(items, cargo, var_orden, variant, meta, rank, P3L_MS_ORDEN, seed,
                        report.get("totalVolumeCm3") or sum(it["volumeCm3"] for it in meta.values()),
                        report.get("totalWeightKg") or sum(it["weightKg"] for it in meta.values()), veh, deadline)
    if nuevo is None:
        return None
    return dict(nuevo, variant_used=variant, lifo_respetado=True, _esfuerzo=report.get("_esfuerzo", 0))


def _pulir_orden_rutas(sources, routes, reports, items_idx, variant, deadline=None):
    """_pulir_orden sobre todas las rutas, con tope de tiempo. Devuelve los índices mejorados."""
    fin = time.perf_counter() + P3L_ORDEN_TOPE_S
    if deadline is not None:
        fin = min(fin, deadline)
    mejoradas = []
    for i, (r, rep) in enumerate(zip(routes, reports)):
        if time.perf_counter() > fin:
            break
        nuevo = _pulir_orden(sources[i], r, rep, items_idx, variant, fin)
        if nuevo is not None:
            reports[i] = nuevo
            mejoradas.append(i)
    return mejoradas


# H4 (Comercial Planner v2.0): segundo intento cuando P3L no coloca todo. Medido en rutas de 50–100 bultos puede
# pasar de su presupuesto nominal (1.9 s con 98 cajas y 50 ms), así que cada optimización le da un tope total.
H4_TOPE_S = float(os.environ.get("LATTIMEX_H4_TOPE_S", "6"))
H4_MS = 50.0
P3L_PRIMERA_MS = 2000.0     # 2.1: plazo para terminar la primera pasada de P3L; nunca rebasa el límite de la solicitud
_H4_GASTO = [0.0]


def reiniciar_h4() -> None:
    """Pone en cero el tiempo gastado por H4 (al empezar cada optimización)."""
    _H4_GASTO[0] = 0.0


def _p3l_report(items, cargo, var_p3l, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh, deadline=None):
    """Acomodo P3L en var_p3l, verificado en var_actual; si P3L no coloca todo, H4 con las mismas cajas.
    None si ninguno coloca todo o el acomodo no verifica.

    P3L y H4 no conocen «no apilable». Si el acomodo pone algo encima de un paquete no apilable (2.0.11), se repite
    con esos paquetes tan altos como la caja (se reserva la columna de encima) y luego se les devuelve su altura."""
    rep, motivo = _p3l_report_una(items, cargo, var_p3l, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh, deadline=deadline)
    if rep is not None or motivo != "encima-de-no-apilable":
        return rep
    techo = float(cargo[2])
    altos = {it["id"]: float(it["dims"][2]) for it in items if not meta[it["id"]].get("stackable", True)
             and float(it["dims"][2]) < techo}
    if not altos:
        return None
    reservados = [dict(it, dims=[it["dims"][0], it["dims"][1], techo]) if it["id"] in altos else it for it in items]
    return _p3l_report_una(reservados, cargo, var_p3l, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh,
                           altos=altos, deadline=deadline)[0]


def _p3l_report_una(items, cargo, var_p3l, var_actual, meta, rank, time_ms, seed, total_v, total_w, veh, altos=None, deadline=None):
    """Un intento de _p3l_report: (reporte, None) o (None, motivo del rechazo). `altos`: altura real de los paquetes
    que se pasaron con la altura de la caja."""
    def remaining_ms(limit):
        return limit if deadline is None else min(limit, 1000 * (deadline - time.perf_counter()))
    # El primer recorrido de una ruta grande puede tardar más que un reinicio
    # pequeño. El coste por piso crece con el número de pares de cajas.
    # Este margen nunca amplía el plazo global de solve ni los intentos cortos.
    if len(items) > 80 and time_ms >= P3L_MS:
        time_ms = max(time_ms, min(400., P3L_MS*(len(items)/50.)**2))
    ms = remaining_ms(time_ms)
    if ms <= 0:
        return None, "tiempo-agotado"
    primera = remaining_ms(P3L_PRIMERA_MS) if time_ms >= P3L_MS else 0.
    ok, pl = p3l_packer.pack(items, cargo, var_p3l, time_ms=ms, seed=seed, first_ms=primera)
    packer = "p3l" if var_p3l == var_actual else "p3l-con-orden"
    ms = remaining_ms(min(H4_MS, 1000 * (H4_TOPE_S - _H4_GASTO[0])))
    if not ok and h4_packer.AVAILABLE and ms > 0:
        t0 = time.perf_counter()
        ok, pl = h4_packer.pack(items, cargo, var_p3l, time_ms=ms, seed=seed)
        _H4_GASTO[0] += time.perf_counter() - t0
        packer = "h4" if var_p3l == var_actual else "h4-con-orden"
    if not ok:
        return None, "sin-colocar"
    if altos:
        pl = [dict(b, h=altos[b["id"]]) if b["id"] in altos else b for b in pl]
    placements = _colocaciones_motor(pl, meta, rank)
    motivo = _verificar(placements, cargo, var_actual)
    if motivo is not None:
        return None, motivo
    return {"status": "heuristic-feasible", "certified": True, "totalVolumeCm3": total_v,
            "totalWeightKg": total_w, "physicalCapacityCm3": float(veh["capacity"]),
            "utilization": total_v / float(veh["capacity"]) if veh["capacity"] else 0.0,
            "placements": placements, "unplacedItems": [], "unplacedVolumeCm3": 0.0,
            "conflicts": [], "packer": packer + ("-reserva" if altos else "")}, None


def _colocaciones_motor(pl, meta, rank):
    """Colocaciones de P3L ({'id','x','y','z','l','w','h'}) en el formato de placements del motor."""
    out = []
    for b in pl:
        it = meta[b["id"]]
        rotada = abs(b["l"] - it["dimensionsCm"][0]) > 1e-9
        out.append({"guideId": it["guideId"], "clientIndex": it["clientIndex"],
                    "trackingCode": it.get("trackingCode") or str(it["guideId"]),
                    "deliveryRank": rank[it["clientIndex"]],
                    "x": b["x"], "y": b["y"], "z": b["z"], "xCm": b["x"], "yCm": b["y"], "zCm": b["z"],
                    "lengthCm": b["l"], "widthCm": b["w"], "heightCm": b["h"],
                    "orientation": 2 if rotada else 0, "volumeCm3": it["volumeCm3"],
                    "weightKg": it["weightKg"], "fragile": it["fragile"], "stackable": it["stackable"]})
    return out


def _verificar(placements, cargo, variant):
    """Motivo por el que el acomodo no cumple la variante, o None."""
    boxes = [{"x": p["x"], "y": p["y"], "z": p["z"], "l": p["lengthCm"], "w": p["widthCm"], "h": p["heightCm"],
              "rank": p["deliveryRank"], "fragile": p.get("fragile", False),
              "stackable": p.get("stackable", True)} for p in placements]
    return p3l_packer.verify(boxes, cargo, variant)


def _pack_route_ep(source, route, index, items_idx, variant, cache, restarts=None,
                   deadline=None, perfil=None):
    """Empacador de puntos extremos de la versión 1.0.0 (cadena variante -> sin LIFO)."""
    key = hashlib.sha256(repr((variant, tuple(route), source["vehicle"])).encode()).hexdigest()
    n_items = sum(len(items_idx.get(c, ())) for c in route)
    apurado = bool(deadline and time.perf_counter() > deadline)
    cfg = PERFILES.get(perfil or "fast", PERFILES["fast"])
    if restarts is None:
        restarts = _restarts_por_tamano(n_items, apurado, cfg["reinicios"])
    esfuerzo = int(max(restarts))
    # La cache guarda el esfuerzo con que se obtuvo cada veredicto: un rechazo
    # conseguido con 2 reinicios (modo apurado) no bloquea un reintento con 16.
    cached = cache.get(key)
    if cached and (cached.get("status") == "heuristic-feasible"
                   or cached.get("_esfuerzo", 0) >= esfuerzo):
        return cached
    report = None
    # Cadena de esfuerzo: variante pedida -> misma sin LIFO. En rutas largas el
    # orden estricto de descarga suele ser imposible geometricamente; degradar
    # el requisito es mucho mejor que partir la ruta y duplicar vehiculos.
    relajada = _sin_lifo(variant)
    if relajada != variant and n_items > cfg["sondeo_lifo"]:
        # En rutas largas el LIFO estricto casi nunca es geometricamente posible:
        # se sondea con un solo reinicio (barato) y se pasa a la variante relajada.
        intentos = [(variant, (1,)), (relajada, restarts)]
    else:
        intentos = [(variant, restarts)]
        if relajada != variant:
            intentos.append((relajada, (max(restarts),)))
    for var_actual, secuencia in intentos:
      for r in secuencia:
        opts = options_for_variant(var_actual)
        solver = ExtremePoint3D(LoadingOptions(
            max_restarts=int(r),
            support_ratio=float(opts["supportRatio"]),
            enforce_unload_order=bool(opts["enforceUnloadOrder"]),
            orientation_policy=str(opts["orientationPolicy"]),
            enforce_fragility=bool(opts["enforceFragility"]),
        ))
        report = solver.evaluate(route_request(source, route, index, items_idx))
        report["variant_used"] = var_actual
        report["lifo_respetado"] = (var_actual == variant)
        if report.get("status") == "heuristic-feasible":
            break
        if deadline and time.perf_counter() > deadline:
            break          # sin tiempo para escalar el esfuerzo
      if report and report.get("status") == "heuristic-feasible":
          break
    report["_esfuerzo"] = esfuerzo
    cache[key] = report
    return report


def _clave_solucion(matrix, routes, reports) -> tuple:
    """Orden lexicografico de la mediacion: rutas sin resolver, volumen sin
    colocar, bultos sin colocar, distancia. Menor es mejor."""
    malos = [rep for rep in reports if rep.get("status") != "heuristic-feasible"]
    return (len(malos),
            sum(float(rep.get("unplacedVolumeCm3") or 0.0) for rep in malos),
            sum(len(rep.get("unplacedItems") or []) for rep in malos),
            _total_distance(matrix, routes))


def _candidatos_mediacion(routes, reports, items_idx):
    """Vecindad de reparacion con flota fija: nunca agrega ni quita rutas."""
    for i, rep in enumerate(reports):
        if rep.get("status") == "heuristic-feasible":
            continue
        ruta = routes[i]
        if len(ruta) > 1:
            cand = [list(r) for r in routes]
            cand[i] = list(reversed(ruta))
            yield "invertir-ruta", cand
            for shift in range(1, min(len(ruta), MEDIACION_VECINDAD + 1)):
                cand = [list(r) for r in routes]
                cand[i] = ruta[shift:] + ruta[:shift]
                yield "rotar-ruta", cand
        if len(ruta) < 2:
            continue    # reubicar dejaria la ruta vacia y cambiaria la flota
        fallidos = {int(it.get("clientIndex")) for it in rep.get("unplacedItems") or []
                    if it.get("clientIndex") is not None}
        clientes = [c for c in ruta if c in fallidos] or list(ruta)
        for cliente in clientes[:2]:
            for j, destino in enumerate(routes):
                if j == i:
                    continue
                posiciones = list(range(min(len(destino), MEDIACION_VECINDAD) + 1))
                if len(destino) not in posiciones:
                    posiciones.append(len(destino))     # tambien al final
                for pos in posiciones:
                    cand = [list(r) for r in routes]
                    cand[i].remove(cliente)
                    cand[j].insert(pos, cliente)
                    yield "reubicar-cliente", cand


def _mediar(source, matrix, routes, reports, items_idx, variant, cache, alpha_cap,
            deadline, perfil, rondas=MEDIACION_RONDAS, max_candidatos=MEDIACION_CANDIDATOS):
    """Reparacion local de rutas no empacables sin cambiar el numero de vehiculos.

    Evalua vecinos (invertir, rotar, reubicar clientes fallidos), acepta solo
    mejoras lexicograficas y se detiene al lograr factibilidad, agotar rondas
    o vencer el reloj. Devuelve (routes, reports, bitacora)."""
    best_routes, best_reports = routes, reports
    best_key = _clave_solucion(matrix, routes, reports)
    bitacora = {"rondas": 0, "candidatos": 0, "acciones": []}
    vistos = {tuple(tuple(r) for r in routes)}
    for _ in range(rondas):
        if best_key[0] == 0 or (deadline and time.perf_counter() > deadline):
            break
        bitacora["rondas"] += 1
        ronda_routes, ronda_reports, ronda_key, accion = None, None, best_key, None
        evaluados = 0
        for nombre, cand in _candidatos_mediacion(best_routes, best_reports, items_idx):
            firma = tuple(tuple(r) for r in cand)
            if firma in vistos or any(not r for r in cand):
                continue
            vistos.add(firma)
            if not _dual_ok(source, cand, alpha_cap):
                continue
            cand_reports = [_pack_route(source, r, k, items_idx, variant, cache,
                                        deadline=deadline, perfil=perfil)
                            for k, r in enumerate(cand)]
            evaluados += 1
            key = _clave_solucion(matrix, cand, cand_reports)
            if key < ronda_key:
                ronda_routes, ronda_reports, ronda_key, accion = cand, cand_reports, key, nombre
            if ronda_key[0] == 0 or evaluados >= max_candidatos:
                break
            if deadline and time.perf_counter() > deadline:
                break
        bitacora["candidatos"] += evaluados
        if ronda_routes is None:
            break
        bitacora["acciones"].append({"accion": accion,
                                     "sin_resolver": [best_key[0], ronda_key[0]],
                                     "distancia_m": [round(best_key[3], 1), round(ronda_key[3], 1)]})
        best_routes, best_reports, best_key = ronda_routes, ronda_reports, ronda_key
    return best_routes, best_reports, bitacora


def _evaluar_acceso(route, placements, puertas=None):
    """Plan de descarga por entrega (cliente): puerta y cajas a apartar.
    Se evalua sobre el acomodo ya verificado; no lo modifica.

    `puertas` son las que existen en la unidad (contrato: vehicle.doors). Solo
    se proponen salidas por puertas declaradas: un plan por una puerta que el
    vehiculo no tiene no es ejecutable."""
    if not placements:
        return None
    rango = {c: i + 1 for i, c in enumerate(route)}
    pl = [dict(p, deliveryRank=rango.get(p["clientIndex"], p["deliveryRank"])) for p in placements]
    # Sin puertas declaradas se asume solo la trasera: un plan pesimista es
    # ejecutable, uno optimista por una puerta inexistente no lo es.
    return evaluate_stops(pl, max_temporary_moves=ACCESO_MAX_MOV, doors=puertas or ["rear"])


def _clave_acceso(acc, dist):
    """Menor es mejor: entregas en exceso, maximo de movimientos, total, distancia."""
    return (len(set(acc["entregas_con_exceso"]) | set(acc.get("entregas_sin_orden", []))), acc["movimientos_max"],
            sum(e["movimientos"] for e in acc["plan"]), dist)


def _acepta_rescate(base, candidate, base_dist, candidate_dist, original_dist):
    """Independent guards; lexicographic improvement alone is insufficient."""
    return bool(candidate and
        candidate_dist <= original_dist * RESCATE_GUARDA_DIST + 1e-6 and
        len(candidate["entregas_con_exceso"]) <= len(base["entregas_con_exceso"]) and
        len(candidate.get("entregas_sin_orden", [])) <= len(base.get("entregas_sin_orden", [])) and
        candidate["movimientos_max"] <= base["movimientos_max"] and
        _clave_acceso(candidate, candidate_dist) < _clave_acceso(base, base_dist))


def _candidatos_rescate(route, acc, cliente_de_guia):
    """Vecindad de resecuenciacion alrededor de las entregas con exceso."""
    vistos = {tuple(route)}
    out = []

    def add(nombre, r):
        t = tuple(r)
        if t not in vistos:
            vistos.add(t); out.append((nombre, r))

    plan = {e["cliente"]: e for e in acc["plan"]}
    for c in sorted(set(acc["entregas_con_exceso"]) | set(acc.get("entregas_sin_orden", []))):
        i = route.index(c)
        for k in (1, 2, 3):
            if i - k >= 0:
                r = list(route); r.pop(i); r.insert(i - k, c); add(f"adelantar-{k}", r)
        if i > 0:
            r = list(route); r[i - 1], r[i] = r[i], r[i - 1]; add("intercambiar-anterior", r)
        mover = plan[c]["mover"]
        cb = cliente_de_guia.get(mover[0]) if mover else None
        if cb is not None and cb in route and cb != c:
            a, b = sorted((i, route.index(cb)))
            add("invertir-segmento", route[:a] + list(reversed(route[a:b + 1])) + route[b + 1:])
    return out


def _rescatar_acceso(source, matrix, routes, reports, accesos, items_idx, variant, cache,
                     deadline, perfil, puertas=None):
    """Para cada ruta con entregas en exceso, busca una resecuencia que empaque,
    no suba la distancia mas de RESCATE_GUARDA_DIST y mejore la clave de acceso.
    Devuelve (routes, reports, accesos, bitacora)."""
    routes, reports, accesos = list(routes), list(reports), list(accesos)
    bit = {"rutas_con_exceso": 0, "rutas_rescatadas": 0, "candidatos": 0, "acciones": []}
    max_cand = RESCATE_CANDIDATOS.get(perfil, 6)
    cliente_de_guia = {it["guideId"]: c for c, its in items_idx.items() for it in its}
    for i, acc in enumerate(accesos):
        if not acc or acc["factible"]:
            continue
        bit["rutas_con_exceso"] += 1
        base_dist = _route_distance_m(matrix, routes[i])
        limite = base_dist * RESCATE_GUARDA_DIST
        best_route, best_rep, best_acc = routes[i], reports[i], acc
        best_key = _clave_acceso(acc, base_dist)
        mejoro = False
        for _ in range(RESCATE_RONDAS):
            if best_acc["factible"] or (deadline and time.perf_counter() > deadline):
                break
            evaluados, avance = 0, None
            for nombre, cand in _candidatos_rescate(best_route, best_acc, cliente_de_guia):
                if evaluados >= max_cand or (deadline and time.perf_counter() > deadline):
                    break
                dist = _route_distance_m(matrix, cand)
                if dist > limite:
                    continue
                rep = _pack_route(source, cand, i, items_idx, variant, cache, deadline=deadline, perfil=perfil)
                evaluados += 1
                if rep.get("status") != "heuristic-feasible":
                    continue
                cacc = _evaluar_acceso(cand, rep.get("placements") or [], puertas)
                key = _clave_acceso(cacc, dist)
                if _acepta_rescate(best_acc, cacc, _route_distance_m(matrix, best_route), dist, base_dist):
                    avance = (nombre, cand, rep, cacc, key, dist)
                    break
            bit["candidatos"] += evaluados
            if avance is None:
                break
            nombre, best_route, best_rep, best_acc, best_key, dist = avance
            mejoro = True
            bit["acciones"].append({"ruta": i, "accion": nombre,
                                    "exceso": [len(acc["entregas_con_exceso"]), len(best_acc["entregas_con_exceso"])],
                                    "max_mov": [acc["movimientos_max"], best_acc["movimientos_max"]],
                                    "distancia_m": [round(base_dist, 1), round(dist, 1)]})
        if mejoro:
            bit["rutas_rescatadas"] += 1
            routes[i], reports[i], accesos[i] = best_route, best_rep, best_acc
    return routes, reports, accesos, bit


def _resumen_acceso(accesos, puertas=None):
    validos = [a for a in accesos if a]
    return {"puertas_disponibles": list(puertas or []),
            "entregas": sum(a["entregas"] for a in validos),
            "con_exceso": sum(len(a["entregas_con_exceso"]) for a in validos),
            "sin_movimientos": sum(a["entregas_sin_movimientos"] for a in validos),
            "max_movimientos": max((a["movimientos_max"] for a in validos), default=0)}


def huella(variable):
    path = os.environ.get(variable)
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12] if path else None


def _estado_despacho(req, result):
    """Separar el éxito del cálculo, la cobertura y la autorización para despachar."""
    routes = result["routes"]
    expected = {int(p["node"]) for p in req["packages"]}
    fleet_count = len(req.get("fleet") or []) or int(req.get("fleet_count", 1))
    exact = req.get("fleet_mode", "exact") == "exact"
    used = [r.get("vehicle_index", i) for i, r in enumerate(routes)]
    if len(set(used)) != len(used) or any(not 0 <= i < fleet_count for i in used):
        raise ValueError("Asignación de unidades inválida")
    fleet_ok = not exact or len(used) == fleet_count
    warnings = result.setdefault("advertencias", [])
    if not fleet_ok:
        warnings.append({"codigo": "flota-exacta-incompleta",
                         "mensaje": "No se logró usar cada unidad solicitada con una ruta no vacía."})
    pending = result.setdefault("sin_asignar", [])
    seen = [c for r in routes for c in r["sequence"]]
    omitted = [x["node"] for x in pending]
    if len(set(seen + omitted)) != len(seen + omitted) or not set(seen + omitted) <= expected:
        raise ValueError("La solución contiene destinos desconocidos o duplicados")
    for c in sorted(expected - set(seen + omitted)):
        pending.append({"node": c, "codigo": "sin-ruta-verificada",
                        "motivo": "No se encontró una asignación verificada.",
                        "packages": [p["id"] for p in req["packages"] if p["node"] == c]})
    overtime = {d["ruta"] for w in warnings if w["codigo"] == "jornada-excedida" for d in w["rutas"]}
    ready = 0
    by_node = {}
    for package in req["packages"]:
        by_node.setdefault(int(package["node"]), []).append(package)
    for i, r in enumerate(routes):
        if not r["sequence"]:
            raise ValueError("El plan contiene una ruta vacía")
        if r.get("packing_feasible"):
            vehicle = req["fleet"][used[i]] if req.get("fleet") else req["vehicle"]
            load = [p for node in r["sequence"] for p in by_node[node]]
            ids = {str(p["id"]): p["node"] for p in load}
            boxes = r.get("placements") or []
            capacity = math.prod(vehicle["cargo_cm"])
            if (len(boxes) != len(load) or len(ids) != len(load)
                    or {str(b["guideId"]): b["clientIndex"] for b in boxes} != ids
                    or sum(p.get("weight_kg", 0) for p in load) > vehicle["max_weight_kg"] + 1e-6
                    or sum(math.prod(p["dims_cm"]) for p in load) > min(capacity, vehicle.get("max_volume_cm3", capacity)) + 1e-6):
                raise ValueError("El acomodo no coincide con los bultos o la capacidad de la unidad")
        r["despachable"] = bool(r.get("packing_feasible") and r.get("operational_feasible")
                                and r.get("lifo_respetado", True) and i not in overtime)
        if r["despachable"]:
            ready += len(r["sequence"])
    packed = bool(routes) and all(r["packing_feasible"] for r in routes)
    complete = packed and not pending and len(seen) == len(expected)
    feasible = complete and fleet_ok and bool(result["feasible"])
    dispatch = feasible and ready == len(expected)
    state = ("sin-rutas" if not routes else "parcial" if pending else
             "listo" if dispatch else "requiere-revision")
    result.update(completo=complete, feasible=feasible, packing_feasible=packed,
                  flota_cumplida=fleet_ok, estado_despacho=state, despachable=dispatch,
                  cobertura={"recibidas": len(expected), "asignadas": len(seen),
                             "verificadas": ready, "pendientes": len(expected)-ready},
                  solution_status="feasible" if feasible else "heuristic-unresolved")
    if not routes:
        result["operational_feasible"] = None
        result["lifo_estricto"] = None
    return result


def solve(req: dict) -> dict:
    import ventanas
    reiniciar_h4()
    start = time.perf_counter()
    budget = float(req.get("budget_sec", 10))
    profile = PERFILES.get(req.get("perfil"), PERFILES["fast"])
    limit = float(req.get("max_wall_sec", max(budget * profile["reloj"], budget + 30.0)))
    # Reservar tiempo para cerrar el plan, calcular accesos y devolverlo.
    reserve = min(0.6, 0.05 * limit)
    if not math.isfinite(limit) or limit <= 0 or not math.isfinite(budget) or budget <= 0:
        raise ValueError("El presupuesto debe ser finito y positivo")
    matrix = req.get("matrix_m")
    if not matrix or any(len(row) != len(matrix) for row in matrix):
        raise ValueError("matrix_m debe ser cuadrada")
    trace = adaptativo.policy(req)
    req = dict(req, _deadline=start + limit - reserve, _adaptive=trace)
    if req.get("strict_lifo"):
        req["constraints"] = dict(req.get("constraints") or {}, lifo=True)
    if ventanas.aplica(req):
        result = ventanas.solve_tw(req, sys.modules[__name__])
    else:
        fleet = req.get("fleet") or []
        mixta = isinstance(fleet, list) and any(v != fleet[0] for v in fleet[1:])
        result = _plan_con_jornada(req, ventanas, .5) if mixta else None
        if result is None:
            result = _solve_sin_ventanas(req) if mixta else _repartir(req)
            if req.get("matrix_m") and result["routes"]:
                result = _ajustar_a_jornada(req, result, ventanas)
            if not mixta and not _completo(req, result):
                result = _plan_con_jornada(req, ventanas, 1.) or result
    result = _estado_despacho(req, result)
    result = _cerrar_plan(req, result, ventanas)
    trace["selected_loads"] = [r.get("packer") for r in result["routes"]]
    trace["cutoff_reached"] = time.perf_counter() >= req["_deadline"]
    result.setdefault("metrics", {}).update(adaptive=trace, tiempos="matrix_sec" if req.get("matrix_sec") is not None else "speed_kmh",
                                             runtime_sec=round(time.perf_counter()-start, 4),
                                             seed=int(req.get("seed", 20260726)), budget_sec=budget,
                                             wall_limit_sec=limit, wall_exceeded=time.perf_counter() > start + limit)
    if result["metrics"].get("nucleo") == "senda":
        result["engine"]["core"] = huella("LATTIMEX_CORE")
    return result


def _completo(req: dict, result: dict) -> bool:
    """Todas las entregas, con acomodo, acceso y orden de descarga, y sin rutas fuera de la jornada."""
    routes = result.get("routes") or []
    k = len(req.get("fleet") or []) or int(req.get("fleet_count", 1))
    return bool(routes and result.get("feasible") and not result.get("sin_asignar")
                and all(r.get("packing_feasible") and r.get("operational_feasible") and r.get("lifo_respetado", True)
                        for r in routes)
                and (req.get("fleet_mode", "exact") != "exact" or len(routes) == k)
                and not any(w["codigo"] == "jornada-excedida" for w in result.get("advertencias") or []))


def _repartir(req: dict) -> dict:
    """2.1, unidades iguales: si alguna ruta no acomoda en orden de descarga, otro reparto con otra semilla mientras quede
    tiempo (a lo más dos). Ajustar la jornada de un plan que no se puede cargar consumía el resto del límite."""
    def faltan(res):
        return sum(not (r.get("packing_feasible") and r.get("operational_feasible") and r.get("lifo_respetado", True))
                   for r in res.get("routes") or []) if res.get("routes") else math.inf
    inicio = time.perf_counter()
    mejor = _solve_sin_ventanas(req)
    trace = req["_adaptive"]
    if not trace["enabled"].get("persist") or not mejor.get("routes"):
        return mejor
    duracion, intentos = time.perf_counter() - inicio, 0
    while faltan(mejor) and intentos < 2 and req["_deadline"] - time.perf_counter() > duracion + 1.0:
        intentos += 1
        otro = _solve_sin_ventanas(dict(req, seed=int(req.get("seed", 1)) + 7919 * intentos))
        if faltan(otro) < faltan(mejor):
            mejor = otro
    if intentos:
        trace["repartos_extra"] = intentos
    return mejor


def _plan_con_jornada(req: dict, ventanas, fraccion: float) -> dict | None:
    """2.1, sin ventanas: SENDA-TW con la jornada como único horario. Reparte y mejora las rutas de todas las unidades a
    la vez, con la capacidad de cada una; el reparto de fleet_runtime fija las entregas por unidad y sólo ordena cada ruta.
    Usa a lo más esa fracción del tiempo que queda y devuelve el plan sólo si está completo; si no, None."""
    trace = req["_adaptive"]
    fleet = req.get("fleet") or [None] * int(req.get("fleet_count", 1))
    clientes = {p["node"] for p in req["packages"]}
    if (not trace["enabled"].get("shift_core") or ventanas._lib() is None or not isinstance(fleet, list)
            or not 0 < len(fleet) <= 64 or req.get("fleet_count", len(fleet)) != len(fleet) or len(fleet) > len(clientes)):
        return None
    ahora = time.perf_counter()
    limite = ahora + fraccion * (req["_deadline"] - ahora)
    if limite - ahora < 1.0:
        return None
    previo = {k: trace.get(k) for k in ("selected", "reason")}
    try:
        plan = ventanas.solve_tw(dict(req, _deadline=limite), sys.modules[__name__])
    except ValueError as exc:                    # p. ej. salida posterior al cierre: decide el camino de siempre
        plan, motivo = None, str(exc)
    if plan is not None and _completo(req, plan):
        plan["metrics"]["sin_ventanas"] = "senda-tw-jornada"
        return plan
    trace["shift_core"] = motivo if plan is None else {"pendientes": len(plan.get("sin_asignar") or [])}
    trace.update(previo)
    return None


def _cerrar_plan(req: dict, result: dict, ventanas) -> dict:
    """2.1: mejora verificada de un plan ya despachable y salida sugerida por unidad. Si algo no se puede comprobar,
    queda el plan de entrada."""
    import cierre
    me = sys.modules[__name__]
    if result["despachable"] and req["_adaptive"]["enabled"].get("closing"):
        nuevo, stats = cierre.mejorar(req, result, me, ventanas)
        if nuevo is not None:
            nuevo = _estado_despacho(req, nuevo)
            if nuevo["despachable"] and not (ventanas.excede_jornada(req, nuevo)
                                             and not ventanas.excede_jornada(req, result)):
                result = nuevo
            else:
                stats["descartado"] = True
        result.setdefault("metrics", {})["cierre"] = stats
    return cierre.salida_sugerida(req, result, ventanas)


def _ajustar_a_jornada(req: dict, result: dict, ventanas) -> dict:
    """Sin ventanas (2.0.8). SENDA5 sólo mira la capacidad; con la caja holgada puede dejar una ruta mucho más larga
    que la jornada (118/1/1 con tres Estaquitas). Nunca quita guías ni agrega unidades:
    1. si todas las rutas vuelven antes del fin de la jornada, queda la solución de SENDA5;
    2. si no, SENDA-TW sin ventanas con el fin de la jornada como cierre; si así entran todas, queda esa;
    3. si no, se busca (bisección) el menor tiempo extra con que todas entran con las unidades elegidas, es decir, la
       ruta más larga termina lo antes posible, y se avisa qué rutas se pasan, por cuánto y con qué supuestos;
    4. sin SENDA-TW compilado, queda SENDA5 con el mismo aviso."""
    largas = ventanas.excede_jornada(req, result)
    base = {"rutas_largas_senda5": largas, "entregas_senda5": [len(r["sequence"]) for r in result["routes"]]}
    if not largas:
        return result
    me = sys.modules[__name__]
    trace = req.get("_adaptive")
    if trace and trace["enabled"]["local_shift"]:
        from jornada_local import repair
        local, stats = repair(req, result, me, ventanas, largas)
        trace["local_shift"] = stats
        if local is not None:
            trace.update(selected="jornada-local",reason="ajuste-de-regreso")
            local["metrics"]["por_jornada"] = dict(base,extra_min=0.,local=True)
            local["advertencias"].append({"codigo":"jornada","mensaje":
                "Se ajustaron las rutas afectadas para regresar dentro de la jornada."})
            return local
    # Evitar lanzar otra construcción si no queda tiempo para validarla.
    # Preservar la solución de entrada con su advertencia de jornada.
    deadline = req["_deadline"]
    margin = min(1.5, max(0.25, len(req["packages"]) * 0.004))
    def fallback():
        aviso = ventanas.horas_extra(req, ventanas.regresos_sin_ventanas(req, result), ventanas.salidas_de_rutas(req, result))
        if aviso:
            result.setdefault("advertencias", []).insert(0, aviso)
        result.setdefault("metrics", {})["por_jornada"] = dict(base, extra_min=None, sin_tiempo=True)
        return result
    if ventanas._lib() is None or time.perf_counter() + margin >= deadline:
        return fallback()
    faltan, _ = ventanas.solve_tw(req, me, solo_ruteo=True)
    extra = 0.0
    if faltan:
        sch = dict(ventanas.SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
        alto = max(ventanas.regresos_sin_ventanas(req, result)) - float(sch["return_min"]) + 1.0
        bajo, prueba = 0.0, dict(req, budget_sec=max(1.0, float(req.get("budget_sec", 10)) / 3))
        for _ in range(6):                      # resolución: (alto - bajo) / 64
            if time.perf_counter() + margin + prueba["budget_sec"] * ventanas.FRACCION_RUTEO >= deadline:
                break
            medio = (bajo + alto) / 2
            if ventanas.solve_tw(prueba, me, extra_min=medio, solo_ruteo=True)[0]:
                bajo = medio
            else:
                alto = medio
        extra = alto
    if time.perf_counter() + margin >= deadline:
        return fallback()
    tw = ventanas.solve_tw(req, me, extra_min=extra)
    if tw.get("sin_asignar") or not tw["feasible"] or (req.get("fleet_mode", "exact") == "exact" and len(tw["routes"]) != len(result["routes"])):                   # defensa: nunca dejar guías fuera por la jornada
        aviso = ventanas.horas_extra(req, ventanas.regresos_sin_ventanas(req, result), ventanas.salidas_de_rutas(req, result))
        result.setdefault("advertencias", []).insert(0, aviso)
        result.setdefault("metrics", {})["por_jornada"] = dict(base, extra_min=None)
        return result
    if extra > 0 and trace and trace["enabled"].get("persist") and _dominado(req, tw, result, ventanas):
        return fallback()
    tw.setdefault("metrics", {})["por_jornada"] = dict(base, extra_min=round(extra, 1))
    tw["sugerencias"] = []
    if extra > 0:
        aviso = ventanas.horas_extra(req, [r["horario"]["regreso_min"] for r in tw["routes"]],
                                     [r["horario"]["salida_min"] for r in tw["routes"]])
        if aviso:
            tw.setdefault("advertencias", []).insert(0, aviso)
    else:
        tw.setdefault("advertencias", []).insert(0, {
            "codigo": "jornada", "mensaje": "La ruta más corta para las unidades elegidas se pasaba de la jornada; "
                                            "se repartieron las entregas para que todas las rutas vuelvan antes del fin."})
    return tw


def _dominado(req: dict, plan: dict, otro: dict, ventanas) -> bool:
    """2.1: con horas extra en los dos, `otro` se puede cargar, no recorre más y su último regreso no es más tarde."""
    return (all(r.get("packing_feasible") and r.get("operational_feasible") and r.get("lifo_respetado", True) for r in otro["routes"])
            and otro["total_distance_m"] <= plan["total_distance_m"]
            and max(ventanas.regresos_sin_ventanas(req, otro)) <= max(ventanas.regresos_sin_ventanas(req, plan)))


def _solve_sin_ventanas(req: dict) -> dict:
    fleet = req.get("fleet")
    if fleet is not None:
        if not isinstance(fleet, list) or not fleet or len(fleet) > 64:
            raise ValueError("fleet invalida")
        if req.get("fleet_count", len(fleet)) != len(fleet):
            raise ValueError("fleet_count no coincide con fleet")
        if req.get("fleet_mode","exact") == "exact" and len(fleet) > len({p["node"] for p in req["packages"]}):
            raise ValueError("Mas unidades que destinos")
        if any(v != fleet[0] for v in fleet[1:]):
            from fleet_runtime import solve_fleet
            return solve_fleet(req, sys.modules[__name__])
        req = dict(req, vehicle=fleet[0], fleet_count=min(len(fleet), len(req["matrix_m"])-1))
        req.pop("fleet")
    if str(req.get("fleet_mode", "exact")).lower() == "up_to" and _r3l_aplica(req):
        result = _solve_r3l(req)
    else:
        result = _solve_uniform(req)
    for i, route in enumerate(result["routes"]):
        route["vehicle_index"] = i
    result["solution_status"] = "feasible" if result["feasible"] else "heuristic-unresolved"
    return result


def _r3l_aplica(req: dict) -> bool:
    if not p3l_packer.AVAILABLE:
        return False
    clientes = {int(p["node"]) for p in req["packages"]}
    k = max(1, int(req.get("fleet_count", 1)))
    return len(clientes) <= R3L_MAX_CLIENTES and len(req["packages"]) <= R3L_MAX_CAJAS_POR_UNIDAD * k


def _solve_r3l(req: dict) -> dict:
    """Flota "hasta k" en instancias pequeñas: SENDA2 + P3L con R3L_FRAC_SENDA2 del presupuesto y R3L con
    el resto, partiendo de esas rutas. Devuelve la mejor solución válida; puede usar menos de k unidades."""
    import r3l
    started = time.perf_counter()
    budget = float(req.get("budget_sec", 10))
    variant = _variant(req.get("constraints") or {})
    k = max(1, int(req.get("fleet_count", 1)))
    seed = int(req.get("seed", 20260726))
    base, warm = None, None
    try:
        base = _solve_uniform(dict(req, budget_sec=budget * R3L_FRAC_SENDA2,
                                   max_wall_sec=max(1.0, 1.5 * budget * R3L_FRAC_SENDA2)))
        warm = [r["sequence"] for r in base["routes"]]
    except ValueError:
        pass                                 # p. ej. la carga no cabe en exactamente k unidades
    veh = req["vehicle"]
    por_cliente = {}
    for pk in req["packages"]:
        por_cliente.setdefault(int(pk["node"]), []).append(
            {"id": str(pk["id"]), "dims": [float(d) for d in pk["dims_cm"]], "mass": float(pk.get("weight_kg", 0)),
             "fragile": bool(pk.get("fragile", False)), "stackable": pk.get("stackable", True)})
    P = r3l.Problem(req["matrix_m"], por_cliente, veh["cargo_cm"], veh["max_weight_kg"], variant, k, seed=seed)
    P.cap_vol = min(P.cap_vol, veh.get("max_volume_cm3", P.cap_vol))
    # La ruta base es una alternativa ya disponible. Con muchas cajas por ruta,
    # comprobarla antes de empezar una construcción desde cero.
    trace = req.get("_adaptive") or adaptativo.policy(req)
    base_valid = bool(base and base["feasible"] and base.get("lifo_estricto") and base.get("operational_feasible"))
    largest = max((sum(len(por_cliente.get(c, ())) for c in r) for r in warm or []), default=0)
    P.warm_first = bool(trace["enabled"]["warm_start"] and warm and largest > 30 and not base_valid)
    trace.update(reason="validar-base" if P.warm_first else "construccion", warm_first=P.warm_first,
                 max_route_items=largest, base_valid=base_valid)
    deadline = min(req.get("_deadline", float("inf")), started + budget)
    restante = max(0.0, deadline - time.perf_counter())
    out = r3l.solve(P, time_limit=restante, seed=seed, init_routes=warm, deadline=deadline)
    S = out["best"]
    matrix = req["matrix_m"]
    import ventanas
    if S is None or (base_valid and not ventanas.excede_jornada(req, base)
                     and base["total_distance_m"] <= sum(_route_distance_m(matrix, r) for r in S.routes) + 1e-6):
        if base is None:
            raise ValueError("No se encontró una asignación que quepa en las unidades seleccionadas")
        base["metrics"]["fleet_mode"] = "up_to"
        base["metrics"]["r3l"] = {"iters": out["iters"], "usada": False,
                                 "deadline_stage": out["stats"].get("deadline_stage"),
                                 "reason": "no-complete" if S is None else "base-shorter-or-equal",
                                 "restarted": out["stats"].get("restarted", False)}
        return base
    source = _normalized_source(req, relaxed_fleet=k)
    items_idx = _items_by_customer(source)
    cargo = list(source["vehicle"]["cargoDimensions"])
    puertas = veh.get("doors") or ["rear"]
    out_routes = []
    for r in S.routes:
        rank = {c: p + 1 for p, c in enumerate(r)}
        meta = {it["id"]: it for c in r for it in items_idx.get(c, ())}
        placements = _colocaciones_motor(P.placements(r), meta, rank)
        motivo = _verificar(placements, cargo, variant)
        if motivo is not None:                # defensa: R3L sólo guarda acomodos de P3L
            raise RuntimeError(f"R3L produjo un acomodo inválido ({motivo})")
        acceso = _evaluar_acceso(r, placements, puertas)
        vol = sum(it["volumeCm3"] for it in meta.values())
        out_routes.append({
            "acceso": acceso, "packing_feasible": True, "operational_feasible": acceso["factible"],
            "sequence": [int(c) for c in r], "distance_m": round(_route_distance_m(matrix, r), 1),
            "packages": [it["id"] for c in r for it in items_idx.get(c, [])],
            "loading_status": "heuristic-feasible", "packer": "p3l", "utilization": vol / source["vehicle"]["capacity"],
            "placements": placements, "lifo_respetado": True, "restricciones_aplicadas": variant})
    accesos = [r["acceso"] for r in out_routes]
    # Si se pierde el acceso o la jornada, conservar la base operativa.
    if base_valid and (not all(a["factible"] for a in accesos) or
                       (not ventanas.excede_jornada(req, base) and
                        ventanas.excede_jornada(req, {"routes": out_routes}))):
        base["metrics"]["r3l"] = {"iters": out["iters"], "usada": False, "reason": "acceso"}
        return base
    trace["selected"] = "r3l"
    return {
        "contract": "pen3q.lattimex.solve.v1",
        "feasible": True, "packing_feasible": True,
        "operational_feasible": all(a["factible"] for a in accesos),
        "lifo_estricto": True, "advertencias": [],
        "vehicles": len(out_routes),
        "total_distance_m": round(sum(r["distance_m"] for r in out_routes), 1),
        "routes": out_routes,
        "metrics": {"runtime_sec": round(time.perf_counter() - started, 2), "variant": variant, "fleet_mode": "up_to",
                    "unidades_usadas": len(out_routes), "unidades_disponibles": k,
                    "acceso": _resumen_acceso(accesos, puertas), "nucleo": NUCLEO2 + "+r3l",
                    "r3l": {"iters": out["iters"], "usada": True, "segundos": round(out["wall"], 2),
                            "deadline_stage": out["stats"].get("deadline_stage"),
                            "reason": "selected", "restarted": out["stats"].get("restarted", False)}},
        "engine": {"version": ENGINE_VERSION, "perfil": str(req.get("perfil", "fast")), "core": CORE_SHA,
                   "packer": "p3l+h4" if h4_packer.AVAILABLE else "p3l", "router": NUCLEO2 + "+r3l"},
    }


def _probar_inversas(req, matrix, source, routes, reports, items_idx, variant, cache, deadline, perfil) -> int:
    """2.1: antes de mover guías entre rutas, la que no cabe se prueba en sentido contrario si no alarga el recorrido.
    Modifica routes y reports; devuelve cuántas rutas se invirtieron."""
    trace = req.get("_adaptive")
    if trace and not trace["enabled"].get("turn"):
        return 0
    cambios = 0
    # Sondeo corto, según lo que tardó un acomodo bueno: con cientos de cajas uno que falla cuesta segundos.
    tope = max([.25] + [4 * rep.get("_segundos", 0.) for rep in reports if rep.get("status") == "heuristic-feasible"])
    for i, rep in enumerate(reports):
        r = routes[i]
        if rep.get("status") == "heuristic-feasible" or len(r) < 2 or time.perf_counter() >= deadline:
            continue
        rev = list(r)[::-1]
        if _route_distance_m(matrix, rev) > _route_distance_m(matrix, r) + 1e-6:
            continue
        nuevo = _pack_route(source, rev, i, items_idx, variant, cache, perfil=perfil,
                            deadline=min(deadline, time.perf_counter() + tope))
        if nuevo.get("status") == "heuristic-feasible":
            routes[i], reports[i] = rev, nuevo
            cambios += 1
    return cambios


def _solve_uniform(req: dict) -> dict:
    started = time.perf_counter()
    matrix = req["matrix_m"]
    n = len(matrix)
    if n < 2 or any(len(row) != n for row in matrix):
        raise ValueError("matrix_m debe ser cuadrada, indice 0 = deposito")
    budget = float(req.get("budget_sec", 10))
    perfil = str(req.get("perfil", "fast")).lower()
    if perfil not in PERFILES:
        perfil = "fast"
    cfg_perfil = PERFILES[perfil]
    seed = int(req.get("seed", 20260726))
    fleet_count = max(1, int(req.get("fleet_count", 1)))
    fleet_count = min(fleet_count, n - 1)
    variant = _variant(req.get("constraints") or {})
    alpha_base = float(DEFAULT_ALPHAS.get(variant, FALLBACK_ALPHA))

    source = _normalized_source(req, relaxed_fleet=fleet_count)
    veh = source["vehicle"]
    nominal_cap = veh["capacity"]

    per_v, per_w = {}, {}
    for it in source["items"]:
        per_v[it["customer_id"]] = per_v.get(it["customer_id"], 0.0) + it["volume_cm3"]
        per_w[it["customer_id"]] = per_w.get(it["customer_id"], 0.0) + it["weight_kg"]
    # Un solo destino no puede exceder la caja fisica ni el peso maximo.
    if any(v > nominal_cap for v in per_v.values()) or any(w > veh["maxWeightKg"] for w in per_w.values()):
        raise ValueError("Hay un nodo cuya carga excede un vehiculo (imposible sin dividir entregas)")

    vol_pressure = sum(per_v.values()) / (nominal_cap * alpha_base)
    wei_pressure = sum(per_w.values()) / veh["maxWeightKg"]
    if wei_pressure > vol_pressure:
        demands = {k: v * 100.0 for k, v in per_w.items()}
        capacity = veh["maxWeightKg"] * 100.0
        scalar = "weight"
        alpha = alpha_base
        alpha_cap = nominal_cap * alpha
        exact_warm = _exact_fleet_warm(matrix, demands, capacity, fleet_count)
    else:
        demands = dict(per_v)
        scalar = "volume-effective"
        # Escalera de alpha: la capacidad efectiva es una heuristica de
        # empacabilidad, no un limite fisico. Si con alpha*V la carga no cabe en
        # la flota exacta, se relaja por pasos; el empacador 3D y la mediacion
        # deciden despues si la geometria realmente cabe.
        exact_warm, alpha = None, alpha_base
        for alpha in _escalera_alpha(alpha_base):
            capacity = nominal_cap * alpha
            try:
                exact_warm = _exact_fleet_warm(matrix, demands, capacity, fleet_count)
                break
            except ValueError as exc:
                ultimo_error = exc
        if exact_warm is None:
            raise ValueError(str(ultimo_error))
        alpha_cap = capacity

    router_req = req.get("router")
    nucleo = _elegir_nucleo(router_req, sum(1 for v in demands.values() if v > 0), fleet_count)
    route_budget = min(budget * FRACCION_RUTEO, req.get("_deadline", math.inf)-time.perf_counter())
    routes = (_solve_routing(matrix, demands, capacity, n, seed, route_budget,
                             warm=exact_warm, fleet_hint=fleet_count, router=nucleo,
                             portafolio=False if route_budget < .25 else None)
              if route_budget >= .01 else exact_warm)
    rutas_nucleo = len(routes)
    exact = req.get('fleet_mode', 'exact') == 'exact'
    if exact and len(routes) < fleet_count:
        # El nucleo trata la flota como maximo: conservar su solucion optimizada
        # y repartirla en las unidades pedidas, en vez de descartarla.
        routes = _ensure_route_count(routes, fleet_count)
    if not routes or len(routes) > fleet_count or (exact and len(routes) != fleet_count) or not _dual_ok(source, routes, alpha_cap):
        routes = exact_warm
    ajuste_flota = ("nucleo" if rutas_nucleo == fleet_count and routes is not exact_warm
                    else ("division" if routes is not exact_warm else "construccion"))

    # A partir de aqui todo respeta un reloj comun: el empaque 3D crece muy
    # rapido con el numero de bultos y sin esta cota una instancia grande puede
    # tardar horas.
    limite_total = float(req.get("max_wall_sec",
                                 max(budget * cfg_perfil["reloj"], budget + 30.0)))
    deadline = min(started + limite_total, req.get("_deadline", float("inf")))
    dl_empaque = min(deadline, started + limite_total * 0.75)

    items_idx = _items_by_customer(source)
    cache: dict = {}
    reports = [_pack_route(source, r, i, items_idx, variant, cache, deadline=dl_empaque,
                          perfil=perfil)
               for i, r in enumerate(routes)]
    routes = [list(r) for r in routes]
    invertidas = _probar_inversas(req, matrix, source, routes, reports, items_idx, variant, cache, dl_empaque, perfil)

    mediacion = {"rondas": 0, "candidatos": 0, "acciones": []}
    if any(rep.get("status") != "heuristic-feasible" for rep in reports):
        routes, reports, mediacion = _mediar(source, matrix, routes, reports, items_idx,
                                             variant, cache, alpha_cap, dl_empaque, perfil)

    feasible = all(rep.get("status") == "heuristic-feasible" for rep in reports)
    # Último recurso, y siempre informado: las rutas que siguen sin caber con orden de descarga se
    # empacan sin él (lifo_respetado=False). La versión 1.0.0 lo hacía en silencio, ruta por ruta,
    # antes de intentar la mediación.
    relajadas = []
    if not feasible and not req.get("strict_lifo") and _sin_lifo(variant) != variant:
        for i, rep in enumerate(reports):
            if rep.get("status") != "heuristic-feasible":
                rel = _pack_route(source, routes[i], i, items_idx, variant, cache, perfil=perfil, relajar=True, deadline=deadline)
                if rel.get("status") == "heuristic-feasible":
                    reports[i] = rel
                    relajadas.append(i)
        feasible = all(rep.get("status") == "heuristic-feasible" for rep in reports)

    # re-optimizacion warm-start (nunca empeora; solo si ya es factible). Usa lo
    # que quede del presupuesto de ruteo, con un minimo garantizado.
    reopt_gain = 0.0
    reopt_sec = 0.0
    if feasible and time.perf_counter() < started + limite_total * 0.8:
        transcurrido = time.perf_counter() - started
        reopt_sec = min(budget * REOPT_MAX, max(budget * REOPT_MIN, budget - transcurrido))
        reopt_sec = min(reopt_sec, deadline - time.perf_counter() - 0.1)
        if reopt_sec >= 0.2:
            base_dist = _total_distance(matrix, routes)
            cand = _solve_routing(matrix, demands, capacity, n, seed + 7919,
                                  reopt_sec, warm=routes, fleet_hint=len(routes), router=nucleo)
            if cand and len(cand) == len(routes) and _dual_ok(source, cand, alpha_cap):
                cand_reports = [_pack_route(source, r, i, items_idx, variant, cache,
                                            deadline=dl_empaque, perfil=perfil)
                                for i, r in enumerate(cand)]
                cand = [list(r) for r in cand]
                invertidas += _probar_inversas(req, matrix, source, cand, cand_reports, items_idx, variant, cache,
                                               dl_empaque, perfil)
                if all(rep.get("status") == "heuristic-feasible" for rep in cand_reports):
                    cand_dist = _total_distance(matrix, cand)
                    if (cand_dist < base_dist - 1e-6 and
                            all(_evaluar_acceso(r, rep["placements"], req["vehicle"].get("doors") or ["rear"])["factible"]
                                for r, rep in zip(cand, cand_reports))):
                        reopt_gain = base_dist - cand_dist
                        routes, reports = cand, cand_reports
        else:
            reopt_sec = 0.0

    if feasible:
        pulidas = _pulir_orden_rutas([source] * len(routes), routes, reports, items_idx, variant, deadline)
        relajadas = [i for i in relajadas if i not in pulidas]
    puertas = req["vehicle"].get("doors") or ["rear"]
    accesos = [_evaluar_acceso(r, rep.get("placements") or [], puertas)
               if rep.get("status") == "heuristic-feasible" else None
               for r, rep in zip(routes, reports)]
    rescate = {"rutas_con_exceso": 0, "rutas_rescatadas": 0, "candidatos": 0, "acciones": []}
    if RESCATE and feasible and any(a and not a["factible"] for a in accesos):
        routes, reports, accesos, rescate = _rescatar_acceso(
            source, matrix, routes, reports, accesos, items_idx, variant, cache, dl_empaque,
            perfil, puertas)
    out_routes = []
    for i, (r, rep) in enumerate(zip(routes, reports)):
        out_routes.append({
            "acceso": accesos[i],
            "packing_feasible": rep.get("status") == "heuristic-feasible",
            "operational_feasible": accesos[i]["factible"] if accesos[i] else None,
            "sequence": [int(c) for c in r],
            "distance_m": round(_route_distance_m(matrix, r), 1),
            "packages": [it["id"] for c in r for it in items_idx.get(c, [])],
            "loading_status": rep.get("status"), "packer": rep.get("packer"),
            "utilization": rep.get("utilization"),
            "placements": rep.get("placements"),
            "lifo_respetado": rep.get("lifo_respetado", True),
            "restricciones_aplicadas": rep.get("variant_used", variant),
        })
    advertencias = []
    if relajadas:
        advertencias.append({"codigo": "orden-de-descarga-relajado", "rutas": relajadas,
                             "mensaje": "Estas rutas no caben respetando el orden de descarga; su acomodo "
                                        "lo ignora y el operador tendrá que mover cajas al entregar."})
    return {
        "contract": "pen3q.lattimex.solve.v1",
        "feasible": bool(feasible),
        "lifo_estricto": all(r["lifo_respetado"] for r in out_routes) if feasible else None,
        "advertencias": advertencias,
        "packing_feasible": bool(feasible),
        "operational_feasible": (all(a["factible"] for a in accesos)
                                 if feasible and all(accesos) else None),
        "vehicles": len(routes),
        "total_distance_m": round(sum(r["distance_m"] for r in out_routes), 1),
        "routes": out_routes,
        "metrics": {
            "runtime_sec": round(time.perf_counter() - started, 2),
            "variant": variant,
            "scalarization": scalar,
            "alpha_base": alpha_base,
            "alpha_used": round(alpha, 4),
            "rutas_nucleo": rutas_nucleo,
            "ajuste_flota": ajuste_flota,
            "mediacion": mediacion,
            "rutas_invertidas": invertidas,
            "reopt_sec": round(reopt_sec, 2),
            "reopt_gain_m": round(reopt_gain, 1),
            "acceso": _resumen_acceso(accesos, puertas),
            "acceso_rescate": rescate,
            "portafolio": bool(PORTAFOLIO and _MULTI is not None and (n - 1) >= 8),
            "nucleo": nucleo,
            "hilos": HILOS,
            "demanda_normalizada": bool(NORMALIZAR),
        },
        "engine": {"version": ENGINE_VERSION, "perfil": perfil, "core": CORE_SHA,
                   "packer": ("p3l+" if p3l_packer.AVAILABLE else "") + ("h4+" if h4_packer.AVAILABLE else "") +
                             ("extreme-point-3d/native+gravedad" if loading3d._NATIVE is not None
                              else "extreme-point-3d/python+gravedad"),
                   "router": ("%s-portfolio/%dx%d" % (nucleo, len(CONFIGS2 if nucleo == NUCLEO2 else CONFIGS),
                                                       SEMILLAS_POR_CONFIG)
                              if PORTAFOLIO and _MULTI is not None else "%s-single" % nucleo)},
    }
