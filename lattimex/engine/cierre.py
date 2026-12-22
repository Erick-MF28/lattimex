"""Cierre del plan (2.1): aprovecha el tiempo que sobra para mejorar un plan que ya se puede despachar.

Un cambio se acepta sólo si, a la vez:
  - atiende las mismas entregas con las mismas unidades (en flota «hasta» puede liberar una);
  - baja los metros totales, o los conserva y adelanta el regreso de la ruta;
  - no retrasa el último regreso del plan ni sale de las ventanas o de la jornada;
  - el acomodo 3D de cada ruta tocada se vuelve a verificar completo y no pide mover más cajas al descargar.
Si nada cumple las cuatro condiciones, el plan queda como estaba. No usa tarifas, salarios ni nombres de casos.

salida_sugerida: hora más tardía a la que puede salir una unidad sin mover ninguna ventana ni su regreso. Es un
cálculo exacto (holgura hacia adelante), informativo: no cambia la salida que eligió el usuario.
"""
from __future__ import annotations

import math
import time

from fleet_runtime import _fits

EPS = 1e-6
GANANCIA_M = 1.0            # menos de un metro es redondeo, no una mejora
ADELANTO_S = 60.0           # con igual distancia, el regreso debe adelantarse al menos un minuto
FRACCION = 1.0              # a lo más otro presupuesto de búsqueda, dentro del límite total de la solicitud


def flota(req):
    return list(req.get("fleet") or [req["vehicle"]] * max(1, int(req.get("fleet_count", 1))))


def instancia(req, ventanas):
    """Horario en segundos desde la salida más temprana. Con ventanas usa el mismo redondeo que solve_tw."""
    sch = dict(ventanas.SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
    fleet = flota(req)
    salidas = ventanas.salidas_unidades(dict(req, fleet=fleet))
    depart = min(salidas)
    matrix, n = req["matrix_m"], len(req["matrix_m"])
    tws = list(req.get("time_windows") or []) + [None] * n
    svc = list(req.get("service_min") or []) + [None] * n
    entero = (lambda x: int(round(x))) if any(tws[1:n]) else float
    speed = max(1.0, float(sch["speed_kmh"])) / 3.6
    H = entero((float(sch["return_min"]) - depart) * 60)
    e, l, s = [0] * n, [H] * n, [0] * n
    for c in range(1, n):
        if tws[c]:
            e[c] = max(0, entero((float(tws[c][0]) - depart) * 60))
            l[c] = min(H, entero((float(tws[c][1]) - depart) * 60))
        s[c] = entero(60 * float(svc[c] if svc[c] is not None else sch["service_min"]))
    travel = req.get("matrix_sec")
    t = ([[entero(x) for x in row] for row in travel] if travel is not None
         else [[entero(float(m) / speed) for m in row] for row in matrix])
    return ventanas.Inst(t, [0] * n, e, l, s, 1, H), depart, [entero((m - depart) * 60) for m in salidas], tws


def horario(I, ventanas, tws, depart, start, salida, route):
    paradas, regreso = ventanas._horarios(I, route, depart, start)
    for p in paradas:
        w = tws[p["node"]]
        p["ventana"] = [float(w[0]), float(w[1])] if w else None
    return {"salida_min": salida, "regreso_min": regreso, "paradas": paradas}


def holgura(I, route, start):
    """Segundos que puede retrasarse la salida sin mover el regreso ni incumplir una ventana, y espera total."""
    path, a, _ = I.labels(route, start)
    espera, libre = 0, math.inf
    for k in range(1, len(path)):
        u, v = path[k - 1], path[k]
        espera += a[k] - (a[k - 1] + I.s[u] + I.t[u][v])
        libre = min(libre, espera + (I.l[v] if k < len(path) - 1 else I.H) - a[k])
    return max(0, min(espera, libre)), espera


def salida_sugerida(req, result, ventanas):
    """Añade a cada ruta con horario su espera total y la salida más tardía equivalente (en minutos enteros)."""
    if not any(r.get("horario") for r in result["routes"]):
        return result
    I, depart, starts, _ = instancia(req, ventanas)
    for i, r in enumerate(result["routes"]):
        h = r.get("horario")
        if not h or not r["sequence"]:
            continue
        start = starts[r.get("vehicle_index", i)]
        libre, espera = holgura(I, r["sequence"], start)
        minutos = int(libre // 60)
        h.update(espera_total_min=round(espera / 60, 1), espera_evitable_min=minutos,
                 salida_sugerida_min=h["salida_min"] + minutos)
    return result


class Cierre:
    def __init__(self, req, result, er, ventanas, stop):
        from adaptativo import Geometry
        self.req, self.er, self.ventanas, self.stop = req, er, ventanas, stop
        self.base = result
        self.fleet = flota(req)
        self.m = req["matrix_m"]
        self.I, self.depart, self.starts, self.tws = instancia(req, ventanas)
        self.exact = req.get("fleet_mode", "exact") == "exact"
        self.old = {r.get("vehicle_index", i): r for i, r in enumerate(result["routes"])}
        self.rs = {v: list(r["sequence"]) for v, r in self.old.items()}
        self.new = {}
        self.variant = er._variant(req.get("constraints") or {})
        self.sources = {v: er._normalized_source(dict(req, vehicle=self.fleet[v], fleet_count=1), 1) for v in self.rs}
        self.items = er._items_by_customer(next(iter(self.sources.values())))
        self.cache, self.malas = {}, set()
        self.geo = Geometry(dict(req, _adaptive=None), self.fleet)
        goods = {}
        for p in req["packages"]:
            goods.setdefault(p["node"], []).append(p)
        self.kg = {c: sum(float(p.get("weight_kg", 0)) for p in ps) for c, ps in goods.items()}
        self.vol = {c: sum(math.prod(p["dims_cm"]) for p in ps) for c, ps in goods.items()}
        self.maxkg = {v: float(self.fleet[v]["max_weight_kg"]) for v in self.rs}
        self.maxvol = {v: self.sources[v]["vehicle"]["capacity"] for v in self.rs}
        self.entra = {(c, v): all(_fits(p, self.fleet[v]) for p in ps) for c, ps in goods.items() for v in self.rs}
        self.ultimo = max(self.regreso(v, r) for v, r in self.rs.items())
        self.stats = {"cambios": 0, "acomodos": 0, "km_antes": round(self.total() / 1000, 3)}

    # ---- medidas ----
    def metros(self, r):
        return sum(self.m[a][b] for a, b in zip([0, *r], [*r, 0])) if r else 0.0

    def total(self):
        return sum(self.metros(r) for r in self.rs.values())

    def regreso(self, v, r):
        return self.I.labels(r, self.starts[v])[1][-1] if r else 0

    def admisible(self, v, r):
        """Capacidad, medidas y horario, sin acomodo. El regreso no puede pasar del último regreso del plan."""
        if not r:
            return not self.exact
        return (all(self.entra[c, v] for c in r)
                and sum(self.kg[c] for c in r) <= self.maxkg[v] + EPS
                and sum(self.vol[c] for c in r) <= self.maxvol[v] + EPS
                and self.I.feasible(r, self.starts[v]) and self.regreso(v, r) <= self.ultimo + EPS
                and self.geo.fits(v, r))

    # ---- acomodo ----
    def cargar(self, v, r):
        """Fila de resultado con el acomodo verificado, o None."""
        if (v, tuple(r)) in self.malas:
            return None
        self.stats["acomodos"] += 1
        rep = self.er._pack_route(self.sources[v], r, v, self.items, self.variant, self.cache,
                                  deadline=self.stop, perfil=self.req.get("perfil", "fast"))
        if time.perf_counter() >= self.stop:
            return None                     # sin tiempo no es prueba de que no quepa
        acc = None
        if rep["status"] == "heuristic-feasible" and rep.get("lifo_respetado", True):
            acc = self.er._evaluar_acceso(r, rep["placements"], self.fleet[v].get("doors") or ["rear"])
        if not acc or not acc["factible"]:
            self.malas.add((v, tuple(r)))
            return None
        old = self.old[v]
        row = dict(old, sequence=[int(c) for c in r], distance_m=round(self.er._route_distance_m(self.m, r), 1),
                   packages=[it["id"] for c in r for it in self.items.get(c, [])],
                   loading_status=rep["status"], packer=rep.get("packer"), utilization=rep.get("utilization"),
                   placements=rep["placements"], acceso=acc, packing_feasible=True, operational_feasible=True,
                   lifo_respetado=True, restricciones_aplicadas=rep.get("variant_used", self.variant))
        if old.get("horario"):
            row["horario"] = horario(self.I, self.ventanas, self.tws, self.depart, self.starts[v],
                                     old["horario"]["salida_min"], r)
        return row

    def cargar_inversa(self, v, r):
        """La misma ruta en sentido contrario, si no alarga el recorrido y cumple el horario."""
        rev = r[::-1]
        if len(r) < 2 or self.metros(rev) > self.metros(r) + EPS * max(1.0, self.metros(r)) or not self.admisible(v, rev):
            return None
        return self.cargar(v, rev)

    def fila(self, v):
        return self.new.get(v, self.old[v])

    def manejo(self, filas):
        ks = [self.er._clave_acceso(f["acceso"], 0) for f in filas]
        return max(k[1] for k in ks) if ks else 0, sum(k[2] for k in ks)

    def aplicar(self, cambio):
        """Verifica la carga de todas las rutas tocadas y, si ninguna condición empeora, acepta el cambio.
        Una ruta que no cabe en un sentido se prueba en el contrario."""
        filas = {}
        for v, r in sorted(cambio.items(), key=lambda x: -len(x[1])):
            if r:
                filas[v] = self.cargar(v, r) or self.cargar_inversa(v, r)
                if filas[v] is None:
                    return False
        cambio = {v: filas[v]["sequence"] if r else r for v, r in cambio.items()}
        antes, despues = self.manejo([self.fila(v) for v in cambio]), self.manejo(filas.values())
        if despues[0] > antes[0] or despues[1] > antes[1]:
            return False
        for v, r in cambio.items():
            self.rs[v] = r
            if r:
                self.new[v] = filas[v]
        self.stats["cambios"] += 1
        return True

    # ---- vecindario ----
    def cambios(self):
        """Movimientos que bajan metros, del que más ahorra al que menos. Respeta el sentido de cada arco."""
        m, out = self.m, []
        def oferta(delta, cambio):
            if delta < -GANANCIA_M:
                out.append((delta, len(out), cambio))
        usadas = [v for v in sorted(self.rs) if self.rs[v]]
        for v in usadas:                                    # dentro de la ruta: invertir y mover tramos
            r, n = self.rs[v], len(self.rs[v])
            p = [0, *r, 0]
            ida = [0.0] * (n + 2)
            vuelta = [0.0] * (n + 2)
            for k in range(1, n + 2):
                ida[k] = ida[k - 1] + m[p[k - 1]][p[k]]
                vuelta[k] = vuelta[k - 1] + m[p[k]][p[k - 1]]
            for i in range(1, n):
                if time.perf_counter() >= self.stop:
                    return []
                for j in range(i + 1, n + 1):
                    d = (m[p[i - 1]][p[j]] + vuelta[j] - vuelta[i] + m[p[i]][p[j + 1]]
                         - (ida[j + 1] - ida[i - 1]))
                    if d < -GANANCIA_M:
                        oferta(d, {v: r[:i - 1] + r[i - 1:j][::-1] + r[j:]})
            for largo in (1, 2, 3):
                for i in range(1, n - largo + 2):
                    a, b, x, y = p[i - 1], p[i + largo], p[i], p[i + largo - 1]
                    quita = m[a][x] + m[y][b] - m[a][b]
                    resto = p[:i] + p[i + largo:]
                    for k in range(len(resto) - 1):
                        if k == i - 1:
                            continue
                        u, w = resto[k], resto[k + 1]
                        d = m[u][x] + m[y][w] - m[u][w] - quita
                        if d < -GANANCIA_M:
                            oferta(d, {v: (resto[1:k + 1] + p[i:i + largo] + resto[k + 1:-1])})
        for v in usadas:                                    # entre rutas: trasladar uno o dos seguidos
            p = [0, *self.rs[v], 0]
            for largo in (1, 2):
                for i in range(1, len(p) - largo):
                    if time.perf_counter() >= self.stop:
                        return []
                    tramo = p[i:i + largo]
                    if self.exact and len(p) - 2 == largo:
                        continue
                    a, b, x, y = p[i - 1], p[i + largo], tramo[0], tramo[-1]
                    quita = m[a][x] + m[y][b] - m[a][b]     # el arco interior del tramo viaja con él
                    for w in usadas:
                        if w == v or not all(self.entra[c, w] for c in tramo):
                            continue
                        q = [0, *self.rs[w], 0]
                        for k in range(len(q) - 1):
                            d = m[q[k]][x] + m[y][q[k + 1]] - m[q[k]][q[k + 1]] - quita
                            if d < -GANANCIA_M:
                                oferta(d, {v: self.rs[v][:i - 1] + self.rs[v][i - 1 + largo:],
                                           w: self.rs[w][:k] + tramo + self.rs[w][k:]})
        for iv, v in enumerate(usadas):                     # intercambiar una por una y cruzar finales
            p = [0, *self.rs[v], 0]
            for w in usadas[iv + 1:]:
                q = [0, *self.rs[w], 0]
                for i in range(1, len(p) - 1):
                    if time.perf_counter() >= self.stop:
                        return []
                    x = p[i]
                    for j in range(1, len(q) - 1):
                        y = q[j]
                        d = (m[p[i - 1]][y] + m[y][p[i + 1]] - m[p[i - 1]][x] - m[x][p[i + 1]]
                             + m[q[j - 1]][x] + m[x][q[j + 1]] - m[q[j - 1]][y] - m[y][q[j + 1]])
                        if d < -GANANCIA_M and self.entra[x, w] and self.entra[y, v]:
                            oferta(d, {v: p[1:i] + [y] + p[i + 1:-1], w: q[1:j] + [x] + q[j + 1:-1]})
                for i in range(len(p) - 1):
                    for j in range(len(q) - 1):
                        d = m[p[i]][q[j + 1]] + m[q[j]][p[i + 1]] - m[p[i]][p[i + 1]] - m[q[j]][q[j + 1]]
                        if d < -GANANCIA_M:
                            oferta(d, {v: p[1:i + 1] + q[j + 1:-1], w: q[1:j + 1] + p[i + 1:-1]})
        out.sort(key=lambda x: x[:2])
        return out

    def sentidos(self):
        """Sin más metros, prefiere el sentido que regresa antes."""
        for v in sorted(self.rs):
            r = self.rs[v]
            if len(r) < 2 or time.perf_counter() >= self.stop:
                continue
            rev = r[::-1]
            if (self.metros(rev) <= self.metros(r) + EPS * max(1.0, self.metros(r))
                    and self.admisible(v, rev) and self.regreso(v, rev) <= self.regreso(v, r) - ADELANTO_S
                    and self.aplicar({v: rev})):
                self.stats["sentidos"] = self.stats.get("sentidos", 0) + 1

    def resolver(self):
        t0 = time.perf_counter()
        self.sentidos()                     # barato y seguro: a lo más un acomodo por ruta
        sigue = True
        while sigue and time.perf_counter() < self.stop:
            sigue = False
            for _, _, cambio in self.cambios():
                if time.perf_counter() >= self.stop:
                    break
                # El ahorro se vuelve a medir con las rutas completas antes de aceptar.
                if sum(self.metros(r) - self.metros(self.rs[v]) for v, r in cambio.items()) > -GANANCIA_M / 2:
                    continue
                if all(self.admisible(v, r) for v, r in cambio.items()) and self.aplicar(cambio):
                    sigue = True
                    break
        self.sentidos()
        self.stats.update(km_despues=round(self.total() / 1000, 3), segundos=round(time.perf_counter() - t0, 3),
                          agotado=time.perf_counter() >= self.stop)
        if not self.stats["cambios"]:
            return None
        rows = [self.fila(v) for v in self.old if self.rs[v]]
        antes = sorted(c for r in self.base["routes"] for c in r["sequence"])
        assert sorted(c for r in rows for c in r["sequence"]) == antes
        out = dict(self.base, routes=rows, vehicles=len(rows), metrics=dict(self.base.get("metrics", {})),
                   advertencias=list(self.base.get("advertencias", [])),
                   total_distance_m=round(sum(r["distance_m"] for r in rows), 1))
        puertas = list(dict.fromkeys(d for v in self.old for d in (self.fleet[v].get("doors") or ["rear"])))
        out["metrics"]["acceso"] = self.er._resumen_acceso([r["acceso"] for r in rows], puertas)
        if "unidades_usadas" in out["metrics"]:
            out["metrics"]["unidades_usadas"] = len(rows)
        return out


def mejorar(req, result, er, ventanas):
    """Plan mejorado o None. result debe venir ya autorizado para despacho."""
    ahora = time.perf_counter()
    stop = min(req.get("_deadline", math.inf), ahora + FRACCION * float(req.get("budget_sec", 10)))
    if stop - ahora < 0.05 or not result["routes"]:
        return None, {"motivo": "sin-tiempo"}
    c = Cierre(req, result, er, ventanas, stop)
    return c.resolver(), c.stats
