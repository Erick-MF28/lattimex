# -*- coding: utf-8 -*-
"""Ruteo con ventanas de entrega (Comercial Planner v2.0).

Cuándo se usa: si al menos una guía trae ventana (req["time_windows"]) y la biblioteca SENDA-TW está compilada.
Sin ventanas el motor sigue con SENDA5 como siempre (engine_runtime._solve_uniform).

Núcleo: native/senda_tw_core.cpp (evaluado en Solomon y Homberger; ver paper/guia_senda_tw.pdf), configuración SENDA-TW2: vecinos temporales, H7 cada 3 iteraciones, sin eliminación de rutas
ni patada. Ventanas duras: el vehículo puede llegar antes y esperar; debe EMPEZAR la entrega dentro de la ventana
y volver al CEDIS antes del cierre de la jornada.

Tiempo de viaje: el grafo vial sólo guarda distancias, así que el tiempo es distancia / velocidad promedio de
reparto (req["schedule"]["speed_kmh"], 25 km/h por omisión). Es una estimación sin tráfico; con velocidad fija,
minimizar tiempo es minimizar distancia.

Política del autor (23-nov-2026): si con las unidades y capacidades disponibles una ventana no se puede respetar,
la guía se informa como NO ENTREGABLE en esta operación, con su motivo, y se sugiere agregar una unidad o dejarla
pendiente para el día siguiente o la siguiente operación. Nunca se entrega fuera de ventana en silencio.

Flota mixta: el núcleo propone secuencias. PlanFisico valida kg, cm³, orientación, horario y acomodo
por unidad, con reinserción e intercambio antes de dejar guías pendientes.
"""
from __future__ import annotations

from array import array
import ctypes
import os
import time
from pathlib import Path

ESCALA = 100_000
SCHEDULE_DEFAULT = {"depart_min": 8 * 60, "return_min": 20 * 60, "speed_kmh": 25.0, "service_min": 5.0}


def salida_rutas(sch: dict) -> float:
    """Hora de salida de las rutas (2.0.8); sin ella, el inicio de la jornada."""
    v = sch.get("route_start_min")
    return float(sch["depart_min"] if v is None else v)


def salidas_unidades(req: dict) -> list[float]:
    """Hora de salida de cada unidad (2.0.9), en el orden de fleet; sin ellas, todas a la salida de las rutas."""
    sch = dict(SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
    k = len(req.get("fleet") or []) or max(1, int(req.get("fleet_count", 1)))
    vs = sch.get("vehicle_start_min")
    if vs and len(vs) == k:
        return [float(x) for x in vs]
    return [salida_rutas(sch)] * k


def salidas_de_rutas(req: dict, result: dict) -> list[float]:
    """Salida de cada ruta de una solución: la de su horario o la de su unidad."""
    su = salidas_unidades(req)
    out = []
    for r in result.get("routes") or []:
        h = r.get("horario") or {}
        v = int(r.get("vehicle_index") or 0)
        out.append(float(h["salida_min"]) if h.get("salida_min") is not None else su[v if v < len(su) else 0])
    return out
CFG = dict(h7Every=3, reOn=0, kickOn=0, legacy=0, vecinos_temporales=1)
FRACCION_RUTEO = 0.6
NUCLEO = "senda-tw2"

_LIB = None


def _lib():
    global _LIB
    if _LIB is None:
        path = os.environ.get("LATTIMEX_TW")
        if not path or not Path(path).exists():
            return None
        lib = ctypes.CDLL(path)
        I, P, D = ctypes.c_int, ctypes.POINTER(ctypes.c_int), ctypes.c_double
        lib.stw_solve.restype = I
        lib.stw_solve.argtypes = [I, P, P, P, P, P, I, I, P, I, D, ctypes.c_ulonglong, I, I, I, I,
                                  ctypes.POINTER(D), I, P, I, ctypes.POINTER(ctypes.c_longlong)]
        lib.stw_vecinos_temporales.argtypes = [I]
        lib.stw_vecinos_temporales.restype = None
        _LIB = lib
    return _LIB


def aplica(req: dict) -> bool:
    tw = req.get("time_windows") or []
    if not any(tw[1:]):
        return False
    if _lib() is None:
        raise RuntimeError("Se requieren ventanas de entrega y falta SENDA-TW. Repare la instalación o compile el motor.")
    return True


def excede_jornada(req: dict, result: dict) -> list[int]:
    """Rutas (índices) de una solución SIN ventanas que no vuelven al CEDIS antes del cierre de la jornada.

    SENDA5 sólo mira la capacidad: si la carga cabe en una unidad, la ruta más corta puede durar más que la jornada
    (2.0.7: 118 entregas en una ruta de unas 16 h). Mismo cálculo de tiempo que solve_tw: distancia / velocidad
    promedio más el servicio de cada entrega."""
    return [i for i, m in enumerate(regresos_sin_ventanas(req, result)) if m > _cierre(req) + 1 / 60]


def _cierre(req: dict) -> float:
    return float(dict(SCHEDULE_DEFAULT, **(req.get("schedule") or {}))["return_min"])


def regresos_sin_ventanas(req: dict, result: dict) -> list[float]:
    """Hora de regreso al CEDIS (minutos del día) de cada ruta de una solución sin ventanas."""
    sch = dict(SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
    salidas = salidas_de_rutas(req, result)
    speed = max(1.0, float(sch["speed_kmh"])) / 3.6
    matrix, svc = req["matrix_m"], list(req.get("service_min") or [])
    out = []
    for i, r in enumerate(result.get("routes") or []):
        salida = salidas[i]
        seq = [int(c) for c in r.get("sequence") or []]
        path = [0, *seq, 0]
        t = sum(req["matrix_sec"][a][b] if req.get("matrix_sec") is not None else float(matrix[a][b]) / speed
                for a, b in zip(path, path[1:]))
        t += sum(60 * float(svc[c] if c < len(svc) and svc[c] is not None else sch["service_min"]) for c in seq)
        out.append(salida + t / 60)
    return out


def horas_extra(req: dict, regresos: list[float], salidas: list[float] | None = None) -> dict | None:
    """Aviso «jornada-excedida»: qué rutas vuelven después del fin de la jornada, por cuánto y con qué supuestos.
    salidas: hora de salida de cada ruta (2.0.9, la de su unidad); sin ellas, la salida de las rutas."""
    sch = dict(SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
    salidas = list(salidas) if salidas else [salida_rutas(sch)] * max(1, len(regresos))
    if len({round(x, 1) for x in salidas}) <= 1:
        txt_salida = f"las rutas salen a las {hhmm(salidas[0])}"
    else:
        txt_salida = "cada unidad sale a su hora (" + ", ".join(f"R-{i + 1:02d} {hhmm(m)}" for i, m in enumerate(salidas)) + ")"
    fin = float(sch["return_min"])
    rutas = [{"ruta": i, "regreso_min": round(m, 1), "extra_min": round(m - fin, 1)} for i, m in enumerate(regresos) if m > fin + 1 / 60]
    if not rutas:
        return None
    svc = [v for v in (req.get("service_min") or [])[1:] if v is not None]
    servicio = f"{float(sch['service_min']):g} min por entrega" if not svc else \
        f"el servicio de cada guía ({min(svc):g}–{max(svc):g} min; {float(sch['service_min']):g} min si no trae)"
    dur = lambda m: f"{int(m // 60)} h {int(round(m % 60)):02d} min"
    detalle = ", ".join(f"R-{r['ruta'] + 1:02d} por {dur(r['extra_min'])} (regreso {hhmm(r['regreso_min'])})" for r in rutas)
    return {"codigo": "jornada-excedida", "rutas": rutas,
            "supuestos": {"salida_rutas": hhmm(min(salidas)), "salidas": [hhmm(m) for m in salidas], "fin_jornada": hhmm(fin),
                          "servicio_min": float(sch["service_min"]), "velocidad_kmh": float(sch["speed_kmh"])},
            "mensaje": f"Con las unidades elegidas, la operación sobrepasa la jornada (termina a las {hhmm(fin)}): {detalle}. "
                       f"Supuestos: {txt_salida}, {servicio} y "
                       f"{float(sch['speed_kmh']):g} km/h de velocidad promedio, sin tráfico. "
                       "Para no pasarse: agregue una unidad, adelante la salida o deje guías para la siguiente operación."}


def hhmm(m: float) -> str:
    m = int(round(m))
    return f"{m // 60:02d}:{m % 60:02d}"


# ---------------------------------------------------------------------------------------------------------------
# Instancia en segundos: e/l = ventana relativa a la salida del CEDIS, s = servicio, t = tiempo de viaje
# ---------------------------------------------------------------------------------------------------------------
class Inst:
    def __init__(self, t, dem, e, l, s, cap, H):
        self.t, self.dem, self.e, self.l, self.s, self.cap, self.H = t, dem, e, l, s, cap, H

    def labels(self, route, start=0):
        """a[k] = inicio más temprano en la posición k (0 = salida, último = regreso); b[k] = inicio más tardío
        que deja factible el resto de la ruta. start (2.0.9): salida de la unidad de la ruta, en segundos después de
        la salida más temprana; el origen es el primer punto de la ruta, con esa hora fija."""
        path = [0, *route, 0]
        a = [0] * len(path)
        a[0] = start
        for k in range(1, len(path)):
            u, v = path[k - 1], path[k]
            arr = a[k - 1] + self.s[u] + self.t[u][v]
            a[k] = max(self.e[v] if k < len(path) - 1 else 0, arr)
        b = [0] * len(path)
        b[-1] = self.H
        for k in range(len(path) - 2, -1, -1):
            u, v = path[k], path[k + 1]
            b[k] = min(self.l[u] if k > 0 else self.H, b[k + 1] - self.s[u] - self.t[u][v])
        return path, a, b

    def feasible(self, route, start=0) -> bool:
        path, a, _ = self.labels(route, start)
        return all(a[k] <= (self.l[path[k]] if 0 < k < len(path) - 1 else self.H) for k in range(1, len(path)))

    def best_insertion(self, route, labels, j, cap):
        """(incremento, posición) más barato que respeta ventanas y capacidad, o None."""
        if sum(self.dem[c] for c in route) + self.dem[j] > cap:
            return None
        path, a, b = labels
        best = None
        for k in range(len(path) - 1):
            u, w = path[k], path[k + 1]
            start = max(self.e[j], a[k] + self.s[u] + self.t[u][j])
            if start > self.l[j] or start + self.s[j] + self.t[j][w] > b[k + 1]:
                continue
            inc = self.t[u][j] + self.t[j][w] - self.t[u][w]
            if best is None or inc < best[0]:
                best = (inc, k)
        return best


def _construir(I: Inst, clientes, k, cap):
    """Inserción por cierre de ventana (la construcción inicial común), sin abortar: lo que no cabe queda pendiente."""
    routes, labs, pendientes = [], [], []
    for j in sorted(clientes, key=lambda c: (I.l[c], c)):
        best = None
        for r, route in enumerate(routes):
            ins = I.best_insertion(route, labs[r], j, cap)
            if ins and (best is None or ins[0] < best[0]):
                best = (ins[0], r, ins[1])
        alone = I.feasible([j]) and I.dem[j] <= cap
        if len(routes) < k and alone and (best is None or I.t[0][j] + I.t[j][0] < best[0]):
            routes.append([j]); labs.append(I.labels([j]))
        elif best is not None:
            _, r, pos = best
            routes[r].insert(pos, j); labs[r] = I.labels(routes[r])
        else:
            pendientes.append(j)
    return routes, pendientes


def _reinsertar(I: Inst, routes, caps, pendientes, starts=None):
    """Intenta meter cada pendiente en la ruta más barata (capacidad y salida de la unidad de esa ruta, y ventanas)."""
    starts = starts or [0] * len(routes)
    quedan = []
    for j in sorted(pendientes, key=lambda c: (I.l[c], c)):
        best = None
        for r, route in enumerate(routes):
            ins = I.best_insertion(route, I.labels(route, starts[r]), j, caps[r])
            if ins and (best is None or ins[0] < best[0]):
                best = (ins[0], r, ins[1])
        if best is None:
            quedan.append(j)
        else:
            routes[best[1]].insert(best[2], j)
    return quedan


def _senda_tw(I: Inst, clientes, routes, k, cap, seconds, seed):
    """Optimiza con el núcleo sobre los clientes servidos. Devuelve rutas en índices originales."""
    deadline = min(time.perf_counter() + seconds, getattr(I, 'deadline', float('inf')))
    lib = _lib()
    nodes = [0, *clientes]
    def respaldo(motivo):
        I.fallback = motivo
        return routes

    if len(clientes) < 3:
        return respaldo("menos-de-tres-entregas")
    if seconds < 0.05 or deadline <= time.perf_counter():
        return respaldo("presupuesto-de-ruteo")
    loc = {c: i for i, c in enumerate(nodes)}
    n = len(nodes)
    arr = lambda xs: (ctypes.c_int * len(xs))(*[int(x) for x in xs])
    raw = array("i", (I.t[a][b] for a in nodes for b in nodes))
    dist = (ctypes.c_int * len(raw)).from_buffer(raw)
    flat = [x for r in routes if r for x in ([loc[c] for c in r] + [-1])]
    stride = 2 * n + 8
    out = (ctypes.c_int * stride)()
    stats = (ctypes.c_longlong * 13)()
    args = (n, dist, arr([I.dem[c] for c in nodes]), arr([I.e[c] for c in nodes]),
            arr([I.l[c] if c else I.H for c in nodes]), arr([I.s[c] for c in nodes]), int(cap), int(k),
            arr(flat), len(flat))
    lib.stw_vecinos_temporales(CFG["vecinos_temporales"])
    seconds = deadline - time.perf_counter() - 0.005
    if seconds < 0.01:
        return respaldo("presupuesto-de-ruteo")
    cut = (ctypes.c_double * 1)(seconds)
    code = lib.stw_solve(*args, seconds, int(seed), CFG["h7Every"], CFG["reOn"], CFG["kickOn"],
                         CFG["legacy"], cut, 1, out, stride, stats)
    if code != 0:
        return respaldo(f"codigo-nativo-{code}")
    sol, cur = [], []
    for v in out:
        if v == -2:
            break
        if v == -1:
            if cur:
                sol.append(cur)
            cur = []
        else:
            if not 0 < v < n:
                return respaldo("indice-nativo-invalido")
            cur.append(nodes[v])
    servidos = sorted(c for r in sol for c in r)
    if len(sol) > k or servidos != sorted(clientes) or not all(I.feasible(r) for r in sol) or \
            any(sum(I.dem[c] for c in r) > cap for r in sol):
        return respaldo("solucion-nativa-invalida")
    I.native_used = True
    return sol


def _construir_unidades(I: Inst, clientes, caps, starts):
    """Inserción por cierre de ventana con cada ruta ligada a su unidad (capacidad y hora de salida propias).
    Una ruta nueva se abre en la unidad libre que sale más temprano (y, a igual hora, la más grande)."""
    k = len(caps)
    routes, labs, pendientes = [None] * k, [None] * k, []
    for j in sorted(clientes, key=lambda c: (I.l[c], c)):
        best = None
        for v in range(k):
            if routes[v] is None:
                continue
            ins = I.best_insertion(routes[v], labs[v], j, caps[v])
            if ins and (best is None or ins[0] < best[0]):
                best = (ins[0], v, ins[1])
        libres = [v for v in range(k) if routes[v] is None and I.dem[j] <= caps[v] and I.feasible([j], starts[v])]
        if libres and (best is None or I.t[0][j] + I.t[j][0] < best[0]):
            v = min(libres, key=lambda v: (starts[v], -caps[v], v))
            routes[v] = [j]
            labs[v] = I.labels([j], starts[v])
        elif best is not None:
            _, v, pos = best
            routes[v].insert(pos, j)
            labs[v] = I.labels(routes[v], starts[v])
        else:
            pendientes.append(j)
    return [r or [] for r in routes], pendientes


def _reubicar(I: Inst, routes, caps, starts, deadline):
    """Búsqueda local entre rutas de unidades con distinta salida (el núcleo optimiza cada grupo por separado):
    mueve una entrega a la posición más barata de otra ruta si baja el tiempo total y respeta capacidad y horario."""
    t = I.t
    mejora = True
    while mejora and time.perf_counter() < deadline:
        mejora = False
        for a in range(len(routes)):
            i = 0
            while i < len(routes[a]) and time.perf_counter() < deadline:
                ra = routes[a]
                path = [0, *ra, 0]
                j = ra[i]
                gana = t[path[i]][j] + t[j][path[i + 2]] - t[path[i]][path[i + 2]]
                best = None
                for b in range(len(routes)):
                    if b == a:
                        continue
                    ins = I.best_insertion(routes[b], I.labels(routes[b], starts[b]), j, caps[b])
                    if ins and ins[0] < gana - 1 and (best is None or ins[0] < best[0]):
                        best = (ins[0], b, ins[1])
                if best is not None:
                    nueva = ra[:i] + ra[i + 1:]
                    if I.feasible(nueva, starts[a]):
                        _, b, pos = best
                        routes[a] = nueva
                        routes[b].insert(pos, j)
                        mejora = True
                        continue
                i += 1
    return routes


def _rutear_por_unidad(I: Inst, clientes, caps, starts, seconds, seed):
    """2.0.9: cada unidad sale a su hora. El origen de cada ruta es su primer punto, con la hora de salida de su unidad
    (como una entrega con ventana fija). Dos semillas:
    A. inserción con cada ruta ligada a su unidad;
    B. el ruteo de SENDA-TW con todas saliendo a la hora más temprana; la ruta más larga va a la unidad que sale primero
       y lo que ya no alcance con la salida real se reinserta.
    Cada una se mejora con el núcleo por grupo de unidades que salen a la misma hora (reloj corrido a esa salida) y una
    búsqueda local entre grupos; queda la que deja menos entregas sin ruta y, luego, menos tiempo de manejo.
    Devuelve una ruta por unidad."""
    k = len(caps)
    t = I.t
    grupos: dict = {}
    for v in range(k):
        grupos.setdefault(starts[v], []).append(v)
    costo = lambda rs: sum(t[a][b] for r in rs for a, b in zip([0, *r], [*r, 0]))
    dem = lambda r: sum(I.dem[c] for c in r)

    def quitar_hasta(r, v, pend):
        """Quita la entrega cuya salida ahorra más tiempo hasta que la ruta quepa y llegue a tiempo con su unidad."""
        while r and (dem(r) > caps[v] or not I.feasible(r, starts[v])):
            path = [0, *r, 0]
            ahorro = [(t[path[i - 1]][path[i]] + t[path[i]][path[i + 1]] - t[path[i - 1]][path[i + 1]], i - 1)
                      for i in range(1, len(path) - 1)]
            pend.append(r.pop(max(ahorro)[1]))
        return r

    def nucleo(routes, pend, segundos):
        for d, vs in sorted(grupos.items()):
            cl = [c for v in vs for c in routes[v]]
            if not cl:
                continue
            capg = max(caps[v] for v in vs)
            Ig = Inst(t, I.dem, [max(0, x - d) for x in I.e], [x - d for x in I.l], I.s, capg, I.H - d)
            Ig.deadline = I.deadline
            sol = _senda_tw(Ig, cl, [routes[v] for v in vs if routes[v]], len(vs), capg,
                            max(0.05, segundos * len(cl) / max(1, len(clientes))), seed)
            if getattr(Ig, "native_used", False):
                I.native_used = True
            elif getattr(Ig, "fallback", None):
                I.fallback = Ig.fallback
            sol = sorted([r[:] for r in sol if r], key=lambda r: -dem(r))
            orden = sorted(vs, key=lambda v: -caps[v])
            for v in vs:
                routes[v] = []
            for r, v in zip(sol, orden):
                routes[v] = quitar_hasta(r, v, pend)
            for r in sol[len(orden):]:
                pend.extend(r)
        return routes, _reinsertar(I, routes, caps, pend, starts)

    def mejorar(routes, pend, segundos):
        t0 = time.perf_counter()
        pend = _reinsertar(I, routes, caps, pend, starts)
        routes, pend = nucleo(routes, pend, segundos * 0.5)
        if len(grupos) > 1:
            _reubicar(I, routes, caps, starts, t0 + segundos * 0.75)
            routes, pend = nucleo(routes, pend, max(0.05, segundos - (time.perf_counter() - t0)))
        return routes, pend

    def semilla_global(segundos):
        cap = max(caps)
        rs, pend = _construir(I, clientes, k, cap)
        rs = _senda_tw(I, [c for r in rs for c in r], rs, k, cap, segundos, seed)
        dur = lambda r: I.labels(r)[1][-1]
        rs = sorted([r[:] for r in rs if r], key=lambda r: -dur(r))
        libres, routes = set(range(k)), [[] for _ in range(k)]
        for r in rs:
            cabe = [v for v in libres if caps[v] >= dem(r)] or list(libres)
            v = min(cabe, key=lambda v: (starts[v], -caps[v], v))
            libres.discard(v)
            routes[v] = quitar_hasta(r, v, pend)
        return routes, pend

    A = mejorar(*_construir_unidades(I, clientes, caps, starts), seconds * 0.45)
    t1 = time.perf_counter()
    B0 = semilla_global(seconds * 0.2)
    B = mejorar(*B0, max(0.05, seconds * 0.55 - (time.perf_counter() - t1)))
    return min((A, B), key=lambda x: (len(x[1]), costo(x[0])))


def _horarios(I: Inst, route, depart_min, start=0):
    """Hora de llegada, inicio y fin de cada entrega (minutos del día) y regreso al CEDIS. depart_min es la salida
    más temprana; start, la de la unidad de la ruta en segundos después de ella."""
    path, a, _ = I.labels(route, start)
    out, reloj = [], start
    for k in range(1, len(path) - 1):
        u, v = path[k - 1], path[k]
        llegada = reloj + I.s[u] + I.t[u][v]
        inicio = a[k]
        out.append({"node": int(v), "llegada_min": round(depart_min + llegada / 60, 1),
                    "inicio_min": round(depart_min + inicio / 60, 1), "fin_min": round(depart_min + (inicio + I.s[v]) / 60, 1),
                    "espera_min": round(max(0, inicio - llegada) / 60, 1)})
        reloj = inicio
    regreso = reloj + I.s[path[-2]] + I.t[path[-2]][0] if route else 0
    return out, round(depart_min + regreso / 60, 1)


def solve_tw(req: dict, er, extra_min: float = 0.0, solo_ruteo: bool = False):
    """extra_min (2.0.8, sin ventanas): minutos que se permite pasar del fin de la jornada para que todas las guías
    queden con las unidades elegidas. solo_ruteo: devuelve sólo cuántas entregas quedan sin ruta (para buscar
    ese extra), sin acomodo."""
    started = time.perf_counter()
    matrix = req["matrix_m"]
    n = len(matrix)
    budget = float(req.get("budget_sec", 10))
    perfil = str(req.get("perfil", "fast")).lower()
    perfil = perfil if perfil in er.PERFILES else "fast"
    seed = int(req.get("seed", 20260726))
    sch = dict(SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
    fleet = list(req.get("fleet") or [req["vehicle"]] * max(1, int(req.get("fleet_count", 1))))
    k = len(fleet)
    salidas = salidas_unidades(dict(req, fleet=fleet))
    depart, ret = min(salidas), float(sch["return_min"]) + float(extra_min)
    if ret <= max(salidas):
        raise ValueError("La jornada debe terminar después de la salida del CEDIS")
    limite_total = float(req.get("max_wall_sec", max(budget * er.PERFILES[perfil]["reloj"], budget + 30.0)))
    deadline = min(started + limite_total, req.get("_deadline", float("inf")))
    budget = min(budget, max(0, deadline - started))
    por_unidad = len(set(salidas)) > 1
    starts = [int(round((m - depart) * 60)) for m in salidas]
    speed = max(1.0, float(sch["speed_kmh"])) / 3.6
    variant = er._variant(req.get("constraints") or {})
    alpha = float(er.DEFAULT_ALPHAS.get(variant, er.FALLBACK_ALPHA))

    # demanda escalar conservadora: la mayor fracción (volumen efectivo o peso) respecto de la unidad más grande
    sources = [er._normalized_source(dict(req, vehicle=v, fleet_count=1), 1) for v in fleet]
    vcap = [s["vehicle"]["capacity"] * alpha for s in sources]
    wcap = [s["vehicle"]["maxWeightKg"] for s in sources]
    Vmax, Wmax = max(vcap), max(wcap)
    per_v, per_w, paq = {}, {}, {}
    for it in sources[0]["items"]:
        c = it["customer_id"]
        per_v[c] = per_v.get(c, 0.0) + it["volume_cm3"]
        per_w[c] = per_w.get(c, 0.0) + it["weight_kg"]
        paq.setdefault(c, []).append(it["id"])
    dem = [0] * n
    for c in range(1, n):
        dem[c] = int(-(-ESCALA * max(per_v.get(c, 0.0) / Vmax, per_w.get(c, 0.0) / Wmax) // 1))
    caps = [int(ESCALA * min(vc / Vmax, wc / Wmax)) for vc, wc in zip(vcap, wcap)]
    cap = max(caps)

    H = int(round((ret - depart) * 60))
    tws = list(req.get("time_windows") or [None] * n) + [None] * n
    svc = list(req.get("service_min") or []) + [None] * n
    e, l, s = [0] * n, [H] * n, [0] * n
    for c in range(1, n):
        w = tws[c]
        if w:
            e[c] = int(round((float(w[0]) - depart) * 60))
            l[c] = int(round((float(w[1]) - depart) * 60))
        e[c] = max(0, e[c])
        l[c] = min(H, l[c])
        s[c] = int(round(60 * float(svc[c] if svc[c] is not None else sch["service_min"])))
    travel = req.get("matrix_sec")
    t = ([[int(round(x)) for x in row] for row in travel] if travel is not None else
         [[int(round(float(m) / speed)) for m in row] for row in matrix])
    I = Inst(t, dem, e, l, s, cap, H)

    I.deadline = min(started + budget * FRACCION_RUTEO, deadline)
    from plan_fisico import PlanFisico
    plan = PlanFisico(req, er, I, fleet, sources, starts, variant, perfil, deadline)
    sin_asignar = {}

    def marca(c, codigo, motivo):
        sin_asignar[c] = {"node": int(c), "packages": paq.get(c, []), "codigo": codigo, "motivo": motivo,
                          "ventana": [float(tws[c][0]), float(tws[c][1])] if tws[c] else None}

    clientes = []
    for c in range(1, n):
        llegada = t[0][c]
        if not plan.eligible[c]:
            marca(c, "no-cabe", "La carga de esta entrega no cabe en ninguna unidad disponible.")
        elif l[c] < e[c] or max(e[c], llegada) > l[c]:
            w = tws[c]
            marca(c, "ventana-inalcanzable",
                  f"Saliendo a las {hhmm(depart)} se llega a las {hhmm(depart + llegada / 60)}"
                  + (f" y la ventana cierra a las {hhmm(w[1])}." if w else "."))
        elif max(e[c], llegada) + s[c] + t[c][0] > H:
            marca(c, "fuera-de-jornada", f"La unidad no alcanzaría a volver al CEDIS antes de las {hhmm(ret)}.")
        else:
            # El escalar sólo sirve para proponer rutas, nunca para descartar un pedido.
            dem[c] = min(dem[c], cap)
            clientes.append(c)

    costo = lambda rs: sum(t[a][b] for r in rs for a, b in zip([0, *r], [*r, 0]))
    if por_unidad:
        segundos = max(0.1, budget * FRACCION_RUTEO - (time.perf_counter() - started))
        t_construccion = costo(_construir_unidades(I, clientes, caps, starts)[0])
        por_v, pend = _rutear_por_unidad(I, clientes, caps, starts, segundos, seed)
        asign = [v for v in range(k) if por_v[v]]
        routes = [por_v[v] for v in asign]
        t_nucleo = costo(routes)
    else:
        routes, pend = _construir(I, clientes, k, cap)
        servidos = [c for r in routes for c in r]
        t_construccion = costo(routes)
        routes = _senda_tw(I, servidos, routes, k, cap, max(0.1, budget * FRACCION_RUTEO - (time.perf_counter() - started)), seed)
        t_nucleo = costo(routes)
        pend = _reinsertar(I, routes, [cap] * len(routes), pend)

        # asignación a unidades: las rutas más cargadas a las unidades más grandes
        orden_v = sorted(range(k), key=lambda v: -caps[v])
        routes = sorted([r for r in routes if r], key=lambda r: -sum(dem[c] for c in r))
        asign = orden_v[:len(routes)]
        for r, v in zip(routes, asign):
            while sum(dem[c] for c in r) > caps[v]:
                # quitar la entrega cuya salida ahorra más tiempo, hasta caber
                path = [0, *r, 0]
                ahorro = [(t[path[i - 1]][path[i]] + t[path[i]][path[i + 1]] - t[path[i - 1]][path[i + 1]], i - 1)
                          for i in range(1, len(path) - 1)]
                _, pos = max(ahorro)
                pend.append(r.pop(pos))
        pend = _reinsertar(I, routes, [caps[v] for v in asign], pend)
    by_vehicle, pend = plan.assign(routes, asign, pend, clientes)
    if solo_ruteo:
        return len(pend) + len(sin_asignar), [r[:] for r in by_vehicle if r]
    from adaptativo import select
    packed_at = time.perf_counter()
    asign, routes, reports, pendientes_3d = select(plan, req, clientes, by_vehicle, pend)
    for c in pendientes_3d:
        if c in pend and time.perf_counter() < deadline:
            marca(c, "sin-unidad-en-ventana", "No se encontró una unidad con capacidad y horario compatibles.")
        elif time.perf_counter() >= deadline:
            marca(c, "tiempo-agotado", "Terminó el tiempo de búsqueda sin verificar el acomodo.")
        else:
            marca(c, "sin-cupo-3d", "No se encontró un acomodo 3D verificado con las unidades disponibles.")
    relajadas = [i for i, rep in enumerate(reports) if not rep.get("lifo_respetado", True)]
    feasible = bool(routes) and all(rep.get("status") == "heuristic-feasible" for rep in reports)
    out_routes, accesos = [], []
    for i, (r, v, rep) in enumerate(zip(routes, asign, reports)):
        puertas = fleet[v].get("doors") or ["rear"]
        acc = er._evaluar_acceso(r, rep.get("placements") or [], puertas) if rep.get("status") == "heuristic-feasible" else None
        accesos.append(acc)
        sched, regreso = _horarios(I, r, depart, starts[v])
        for st in sched:
            w = tws[st["node"]]
            st["ventana"] = [float(w[0]), float(w[1])] if w else None
        out_routes.append({
            "vehicle_index": int(v), "packer": rep.get("packer"), "acceso": acc, "packing_feasible": rep.get("status") == "heuristic-feasible",
            "operational_feasible": acc["factible"] if acc else None, "sequence": [int(c) for c in r],
            "distance_m": round(er._route_distance_m(matrix, r), 1),
            "packages": [p for c in r for p in paq.get(c, [])], "loading_status": rep.get("status"),
            "utilization": rep.get("utilization"), "placements": rep.get("placements"),
            "lifo_respetado": rep.get("lifo_respetado", True) and i not in relajadas,
            "restricciones_aplicadas": rep.get("variant_used", variant),
            "horario": {"salida_min": salidas[v], "regreso_min": regreso, "paradas": sched}})

    advertencias = []
    if relajadas:
        advertencias.append({"codigo": "orden-de-descarga-relajado", "rutas": relajadas,
                             "mensaje": "Estas rutas no caben respetando el orden de descarga; su acomodo lo ignora."})
    faltan = sorted(sin_asignar.values(), key=lambda x: x["node"])
    sugerencias = []
    if faltan:
        advertencias.append({"codigo": "guias-no-entregables", "nodos": [x["node"] for x in faltan],
                             "mensaje": f"{len(faltan)} entrega(s) pendientes de asignación."})
        sugerencias = [{"codigo": "agregar-unidad", "texto": "Agregar una unidad a la optimización y volver a optimizar."},
                       {"codigo": "siguiente-operacion",
                        "texto": "Dejarlas pendientes para el día siguiente o la siguiente operación."}]
    return {
        "contract": "pen3q.lattimex.solve.v1",
        "feasible": bool(feasible), "completo": not faltan,
        "lifo_estricto": all(r["lifo_respetado"] for r in out_routes) if feasible else None,
        "advertencias": advertencias, "sin_asignar": faltan, "sugerencias": sugerencias,
        "packing_feasible": bool(feasible),
        "operational_feasible": all(a["factible"] for a in accesos) if feasible and all(accesos) else None,
        "vehicles": len(out_routes),
        "total_distance_m": round(sum(r["distance_m"] for r in out_routes), 1),
        "routes": out_routes,
        "metrics": {"native_used": getattr(I, "native_used", False),
                    "respaldo": getattr(I, "fallback", None) if not getattr(I, "native_used", False) else None,
                    "runtime_sec": round(time.perf_counter() - started, 3), "variant": variant, "nucleo": NUCLEO,
                    "routing_sec": round(packed_at - started, 4), "packing_sec": round(time.perf_counter() - packed_at, 4),
                    "reparacion_3d": plan.counts,
                    "ventanas": sum(1 for w in tws[1:n] if w), "unidades_usadas": len(out_routes),
                    "unidades_disponibles": k, "manejo_construccion_min": round(t_construccion / 60, 1),
                    "manejo_optimizado_min": round(t_nucleo / 60, 1), "jornada": {"salida": hhmm(depart), "salidas": [hhmm(m) for m in salidas], "cierre": hhmm(ret),
                                                           "velocidad_kmh": float(sch["speed_kmh"])},
                    "acceso": er._resumen_acceso([a for a in accesos if a], ["rear"])},
        "engine": {"version": er.ENGINE_VERSION, "perfil": perfil, "core": er.huella("LATTIMEX_TW"),
                   "packer": "p3l+h4" if er.h4_packer.AVAILABLE else "p3l", "router": NUCLEO},
        "solution_status": "feasible" if feasible else "heuristic-unresolved",
    }
