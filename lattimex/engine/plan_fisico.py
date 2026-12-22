"""Asignación y reparación de rutas con vehículo, horario y carga concretos."""
from __future__ import annotations

import math
import time

from fleet_runtime import _fits


class PlanFisico:
    def __init__(self, req, er, inst, fleet, sources, starts, variant, perfil, deadline):
        self.er, self.I, self.fleet = er, inst, fleet
        self.sources, self.starts = sources, starts
        self.variant, self.perfil, self.deadline = variant, perfil, deadline
        self.exact = req.get("fleet_mode", "exact") == "exact"
        self.strict = bool(req.get("strict_lifo"))
        self.units = range(len(fleet))
        self.items = er._items_by_customer(sources[0])
        self.cache = {}
        self.counts = {"traslados": 0, "intercambios": 0, "pruebas_3d": 0}
        self.vol = [s["vehicle"]["capacity"] for s in sources]
        self.kg = [s["vehicle"]["maxWeightKg"] for s in sources]
        groups = {}
        for p in req["packages"]:
            groups.setdefault(p["node"], []).append(p)
        self.volume = {c: sum(math.prod(p["dims_cm"]) for p in ps) for c, ps in groups.items()}
        self.weight = {c: sum(float(p.get("weight_kg", 0)) for p in ps) for c, ps in groups.items()}
        self.eligible = {
            c: [v for v in self.units if self.volume[c] <= self.vol[v] + 1e-6
                and self.weight[c] <= self.kg[v] + 1e-6 and all(_fits(p, fleet[v]) for p in ps)]
            for c, ps in groups.items()
        }

    def valid(self, v, route):
        return (all(v in self.eligible[c] for c in route)
                and sum(self.volume[c] for c in route) <= self.vol[v] + 1e-6
                and sum(self.weight[c] for c in route) <= self.kg[v] + 1e-6
                and self.I.feasible(route, self.starts[v]))

    def options(self, routes, c, skip=None, free_first=False):
        candidates = []
        for v in self.eligible[c]:
            if v == skip:
                continue
            r = routes[v]
            if (self.volume[c] + sum(self.volume[x] for x in r) > self.vol[v] + 1e-6 or
                    self.weight[c] + sum(self.weight[x] for x in r) > self.kg[v] + 1e-6):
                continue
            # Las capacidades se verificaron en kg y cm³. Aquí sólo se consulta el horario.
            labels = self.I.labels(r, self.starts[v])
            ins = self.I.best_insertion(r, labels, c, sum(self.I.dem[x] for x in r) + self.I.dem[c])
            if ins:
                delta, pos = ins
                candidates.append((int(free_first and bool(r)), delta, v, pos))
        for _, _, v, pos in sorted(candidates):
            yield v, routes[v][:pos] + [c] + routes[v][pos:]

    def assign(self, routes, asign, pending, clients):
        """Conservar las rutas del núcleo si caben. Reintentar con las guías más restringidas primero."""
        def priority(c):
            return len(self.eligible[c]), self.I.l[c], -self.weight[c], -self.volume[c], c

        def complete(rs, missing):
            left = []
            for c in sorted(missing, key=priority):
                option = next(self.options(rs, c), None)
                if option:
                    v, route = option
                    rs[v] = route
                else:
                    left.append(c)
            if self.exact:
                for v in self.units:
                    if rs[v]:
                        continue
                    # Tomar una guía de una ruta con al menos dos entregas.
                    moves = []
                    for u, route in enumerate(rs):
                        if len(route) < 2:
                            continue
                        path = [0, *route, 0]
                        t = self.I.t
                        for i, c in enumerate(route):
                            if v in self.eligible[c] and self.I.feasible([c], self.starts[v]):
                                a, b = path[i], path[i + 2]
                                moves.append((t[0][c]+t[c][0]+t[a][b]-t[a][c]-t[c][b], u, i))
                    for _, u, i in sorted(moves):
                        reduced = rs[u][:i] + rs[u][i+1:]
                        if self.valid(u, reduced):
                            rs[v], rs[u] = [rs[u][i]], reduced
                            break
            return rs, left

        rs = [[] for _ in self.units]
        missing = list(pending)
        for v, r in zip(asign, routes):
            if self.valid(v, r):
                rs[v] = list(r)
            else:
                missing.extend(r)
        first = complete(rs, missing)
        if not first[1] and (not self.exact or all(rs)):
            return first

        def score(candidate):
            routes, left = candidate
            travel = sum(self.I.t[a][b] for r in routes for a,b in zip([0]+r, r+[0]))
            return len(left), sum(not r for r in routes) if self.exact else 0, travel

        return min(first, complete([[] for _ in self.units], clients), key=score)

    def trial(self, v, r, relax=False):
        if not r or time.perf_counter() >= self.deadline or not self.valid(v, r):
            return None
        self.counts["pruebas_3d"] += 1
        rep = self.er._pack_route(self.sources[v], r, v, self.items, self.variant, self.cache,
                                  deadline=self.deadline, perfil=self.perfil, relajar=relax)
        return rep if rep["status"] == "heuristic-feasible" else None

    def accessible(self, v, r, rep):
        return rep and self.er._evaluar_acceso(r, rep["placements"], self.fleet[v].get("doors") or ["rear"])["factible"]

    def transfer(self, rs, reps, u):
        """Un cambio se acepta sólo después de comprobar las dos rutas completas."""
        r = rs[u]
        attempts = 0
        for c in sorted(r, key=lambda c: -self.volume[c]):
            left = [x for x in r if x != c]
            if not left and self.exact:
                continue
            for v, right in self.options(rs, c, skip=u, free_first=True):
                if attempts >= 24 or time.perf_counter() >= self.deadline:
                    return False
                attempts += 1
                a = self.trial(u, left) if left else None
                if left and not self.accessible(u, left, a):
                    continue
                b = self.trial(v, right)
                if self.accessible(v, right, b):
                    rs[u], rs[v], reps[u], reps[v] = left, right, a, b
                    self.counts["traslados"] += 1
                    return True
        return False

    def swap(self, rs, reps, u):
        attempts = 0
        for i, c in enumerate(rs[u][:12]):
            for v in self.eligible[c]:
                if v == u:
                    continue
                for j, d in enumerate(rs[v][:8]):
                    if attempts >= 24 or time.perf_counter() >= self.deadline:
                        return False
                    if u not in self.eligible[d]:
                        continue
                    left, right = rs[u][:], rs[v][:]
                    left[i], right[j] = d, c
                    if not self.valid(u, left) or not self.valid(v, right):
                        continue
                    attempts += 1
                    a = self.trial(u, left)
                    if not self.accessible(u, left, a):
                        continue
                    b = self.trial(v, right)
                    if self.accessible(v, right, b):
                        rs[u], rs[v], reps[u], reps[v] = left, right, a, b
                        self.counts["intercambios"] += 1
                        return True
        return False

    def load(self, rs):
        reps = [self.trial(v, r) for v, r in enumerate(rs)]
        left = []
        for u in self.units:
            if not rs[u] or self.accessible(u, rs[u], reps[u]):
                continue
            if self.transfer(rs, reps, u) or self.swap(rs, reps, u):
                continue
            if not reps[u] and not self.strict and self.er._sin_lifo(self.variant) != self.variant:
                reps[u] = self.trial(u, rs[u], relax=True)
            while rs[u] and not reps[u]:
                left.append(rs[u].pop())
                reps[u] = self.trial(u, rs[u])
        # Varias guías pudieron salir de una ruta. Comprobarlas también contra las unidades libres.
        pending = []
        for c in left:
            for v, route in self.options(rs, c, free_first=self.exact):
                rep = self.trial(v, route)
                if self.accessible(v, route, rep):
                    rs[v], reps[v] = route, rep
                    self.counts["traslados"] += 1
                    break
            else:
                pending.append(c)
        used = [v for v in self.units if rs[v]]
        return used, [rs[v] for v in used], [reps[v] for v in used], pending
