"""Selección por pedido y por unidad. Ninguna regla consulta nombres o resultados históricos."""
from __future__ import annotations

from itertools import permutations
from math import floor
from time import perf_counter

from lattimex.policy import options

EPS = 1e-6


def policy(req):
    fleet = req.get("fleet") or [req["vehicle"]]
    matrix = req["matrix_m"]
    return dict(enabled=options(req.get("adaptive")), mixed=any(v != fleet[0] for v in fleet),
                directed=any(matrix[i][j] != matrix[j][i] for i in range(len(matrix)) for j in range(i)),
                width_rejections=0, lateral_attempts=0, lateral_hits=0, verified_candidates=0,
                selected="senda", reason="sin-ventanas")


def section(p, cargo):
    """Cotas inferiores para una caja que cruza el plano x = L/2 en toda orientación."""
    dims = p["dims_cm"]
    a, w, h = dims
    rots = [(a, w, h), (w, a, h)] if p.get("keep_upright") else permutations(dims)
    allowed = [(x, y, z) for x, y, z in rots if all(v <= d+EPS for v, d in zip((x, y, z), cargo))]
    if not allowed or min(r[0] for r in allowed) <= cargo[0]*.5+EPS:
        return None
    return min(y for _, y, z in allowed), min(z for _, y, z in allowed)


def overflow(rows, cargo):
    """En el corte común la longitud transversal ocupada no supera W por número de niveles.
    Aplicar a cada subconjunto con altura mínima h. No presupone columnas ni apilabilidad."""
    if not rows:
        return False
    _, W, H = cargo
    width = area = 0.
    for w, h in sorted(rows, key=lambda r: -r[1]):
        if h <= EPS:
            return False
        width += max(0., w-2*EPS)
        area += max(0., w-2*EPS)*max(0., h-2*EPS)
        if width > (W+2*EPS)*floor((H+2*EPS)/(h-EPS)) or area > (H+2*EPS)*(W+2*EPS):
            return True
    return False


class Geometry:
    def __init__(self, req, fleet):
        self.meta = req.get("_adaptive") or policy(req)
        self.fleet = fleet
        self.cuts = []
        for v in fleet:
            cuts = {}
            for p in req["packages"]:
                row = section(p, v["cargo_cm"])
                if row:
                    cuts.setdefault(p["node"], []).append(row)
            self.cuts.append(cuts)

    def fits(self, v, route):
        if not self.meta["enabled"]["width"] or not self.cuts[v]:
            return True
        rows = [r for c in route for r in self.cuts[v].get(c, ())]
        if overflow(rows, self.fleet[v]["cargo_cm"]):
            self.meta["width_rejections"] += 1
            return False
        return True


def arrange(large, W, H, deadline, limit=512):
    """Explora apoyos de ancho variable. Un fallo aquí sólo descarta esta construcción."""
    # Descarga por el extremo x=L. Cada pila tiene su propia anchura máxima.
    large = sorted(large, key=lambda t: (-t[0]["rank"], not t[0]["stackable"], -t[1]*t[2], str(t[0]["id"])))
    piles = []
    walked = 0

    def place(at, used):
        nonlocal walked
        if at == len(large):
            return True
        walked += 1
        if walked > limit or perf_counter() >= deadline:
            return False
        b, x, y, z = large[at]
        opts = []
        seen = set()
        for i, (base, top, h, width) in enumerate(piles):
            if h+z > H or not top["stackable"] or top["fragile"] and not b["fragile"]:
                continue
            sign = (h, width, top["x"], top["y"])
            if sign in seen:
                continue
            seen.add(sign)
            if min(x, top["x"])*min(y, top["y"]) >= .75*x*y:
                opts.append((max(0., y-width), -h, i))
        opts.append((y, 0., len(piles)))
        for inc, _, i in sorted(opts):
            if used+inc > W+EPS:
                continue
            new = i == len(piles)
            if new:
                piles.append(([], None, 0., 0.))
            before = piles[i]
            base, _, h, width = before
            next_box = dict(id=b["id"], x=0., y=0., z=h, l=x, w=y, h=z)
            piles[i] = (base+[next_box], dict(b, x=x, y=y), h+z, max(width, y))
            if place(at+1, used+inc):
                return True
            if new:
                piles.pop()
            else:
                piles[i] = before
        return False

    if len(large) <= 96 and place(0, 0.):
        return piles
    return None


def lateral_probe(req, fleet, trace):
    """La búsqueda alternativa puede proponer una posición más cara si facilita la descarga."""
    goods = {}
    for p in req["packages"]:
        goods.setdefault(p["node"], []).append(p)
    memo = {}
    def probe(v, route, deadline):
        if not trace["enabled"]["lateral"]:
            return True
        key = v, tuple(route)
        if key not in memo:
            L, W, H = fleet[v]["cargo_cm"]
            large = []
            for i, c in enumerate(route):
                for p in goods[c]:
                    a, w, z = p["dims_cm"]
                    if max(a, w) <= W or not p.get("keep_upright"):
                        return True
                    large.append((dict(id=p["id"], rank=i, stackable=p.get("stackable", True),
                                       fragile=p.get("fragile", False)), max(a, w), min(a, w), z))
            memo[key] = bool(arrange(large, W, H, deadline, 64))
        return memo[key]
    return probe


def stripes(items, cargo, meta, variant, packer, seed, deadline, trace):
    """Construcción lateral por franjas. Permite anchos diferentes y apilado con apoyo comprobado."""
    L, W, H = cargo
    large, rest = [], []
    for b in items:
        x, y, z = b["dims"]
        x, y = max(x, y), min(x, y)
        if x <= W and not trace.get("_include_short"):
            rest.append(b)
        elif x <= L and y <= W and z <= H:
            large.append((b, x, y, z))
        else:
            return None
    if not large:
        return None
    trace["lateral_attempts"] += 1
    for b, x, y, z in large:
        b["stackable"] = meta[b["id"]]["stackable"]
    piles = arrange(large, W, H, deadline)
    if not piles:
        return None
    fixed = []
    offset = 0.
    for base, _, _, width in piles:
        fixed.extend(dict(box, y=offset) for box in base)
        offset += width
    if rest:
        ms = min(4., 1000*(deadline-perf_counter()))
        if ms <= 0 or W-offset <= EPS:
            return None
        ok, extra = packer.pack(rest, [L, W-offset, H], variant, flags=1, time_ms=ms, seed=seed)
        if not ok:
            return None
        fixed.extend(dict(b, y=b["y"]+offset) for b in extra)
    return fixed


def lateral_report(er, items, cargo, variant, meta, rank, seed, volume, weight, veh, deadline, trace):
    if not trace or not trace["enabled"]["lateral"] or not items:
        return None
    pl = stripes(items, cargo, meta, er._con_lifo(variant) or variant, er.p3l_packer, seed,
                 deadline if deadline is not None else float("inf"), trace)
    if not pl or len(pl) != len(meta) or {b["id"] for b in pl} != meta.keys():
        return None
    placements = er._colocaciones_motor(pl, meta, rank)
    if er._verificar(placements, cargo, er._con_lifo(variant) or variant):
        return None
    trace["lateral_hits"] += 1
    return dict(status="heuristic-feasible", certified=True, totalVolumeCm3=volume,
                totalWeightKg=weight, physicalCapacityCm3=veh["capacity"], utilization=volume/veh["capacity"],
                placements=placements, unplacedItems=[], unplacedVolumeCm3=0., conflicts=[], packer="lateral")


def distance(matrix, r):
    return sum(matrix[a][b] for a, b in zip([0]+r, r+[0])) if r else 0.


def alternatives(plan, matrix, clients, stop, probe):
    """Haz acotado de inserciones factibles. Conserva repartos distintos por vehículo.
    Recorre las ventanas en orden y da preferencia a los pedidos de difícil asignación."""
    cuts = plan.geo.cuts
    I = plan.I
    def priority(c):
        widths = [sum(w*h for w, h in cuts[v].get(c, ())) for v in plan.eligible[c]]
        return len(widths), -max(widths, default=0.), I.l[c], -plan.weight[c], c

    ordered = sorted(clients, key=priority)
    by_time = sorted(ordered, key=lambda c: (I.l[c], len(plan.eligible[c]), I.e[c]))
    for order, physical in [(ordered, True), (by_time, False)]:
        beam = [(0., [[] for _ in plan.units])]
        for step, c in enumerate(order):
            unique = {}
            for cost, rs in beam:
                if perf_counter() >= stop:
                    return
                force = plan.exact and len(order)-step == sum(not r for r in rs)
                for v in plan.eligible[c]:
                    r = rs[v]
                    if force and r or not plan.geo.fits(v, r+[c]):
                        continue
                    if (sum(plan.weight[a] for a in r)+plan.weight[c] > plan.kg[v]+EPS or
                            sum(plan.volume[a] for a in r)+plan.volume[c] > plan.vol[v]+EPS):
                        continue
                    path, a, b = I.labels(r, plan.starts[v])
                    positions = []
                    for k, (u, w) in enumerate(zip(path, path[1:])):
                        t = max(I.e[c], a[k]+I.s[u]+I.t[u][c])
                        if t <= I.l[c] and t+I.s[c]+I.t[c][w] <= b[k+1]:
                            positions.append((matrix[u][c]+matrix[c][w]-matrix[u][w], k))
                    if not positions:
                        continue
                    # El segundo recorrido permite estados parciales aún sin apoyo.
                    for inc, k in sorted(positions):
                        if not physical or probe(v, r[:k]+[c]+r[k:], stop):
                            break
                    else:
                        continue
                    new = rs[:]
                    new[v] = r[:k]+[c]+r[k:]
                    sig = tuple(tuple(sorted(route)) for route in new)
                    if sig not in unique or cost+inc < unique[sig][0]:
                        unique[sig] = cost+inc, new
            if not unique:
                break
            beam = sorted(unique.values(), key=lambda p: p[0])[:32]
        else:
            for _, rs in beam:
                if not plan.exact or all(rs):
                    yield rs


def initial_budget(plan, req, clients, assigned, pending, search):
    """Compartir el tiempo de verificación con las alternativas que se pueden usar."""
    trace = plan.geo.meta
    options = trace["enabled"]
    if not search:
        return 1., "sin-busqueda"
    if not options.get("load_first", False):
        return .45, "control"
    if (pending or trace["mixed"] or not clients or (plan.exact and not all(assigned))
            or sorted(c for r in assigned for c in r) != sorted(clients)):
        return .45, "requiere-asignacion"
    # Con reinserción diferida se conserva el reparto original. La propuesta mixta
    # sólo usa el sobrante si la carga inicial deja solicitudes sin atender.
    if options.get("mixed_reinsert") and not options.get("defer_mixed"):
        return .45, "politica-mixta"
    if options.get("reinsert") and options.get("lateral"):
        from reinsert3d import eligible
        if eligible(req, plan, clients):
            return .45, "piezas-longitudinales"
    return 1., "verificar-asignacion"


def mixed_window(trace, routes, stop, start):
    """El presupuesto común sólo se abre una vez, con la propuesta mixta ya construida."""
    shared = trace["enabled"].get("shared_mixed", False)
    end = min(stop, start + .800) if shared else stop
    record = dict(shared=shared, available_ms=round(1000*(stop-start), 3),
                  limit_ms=round(1000*(end-start), 3), routes=[list(r) for r in routes],
                  checks=[], outcome="incompleta", alternatives=0, alternatives_ok=0)
    trace["reinsert"]["verification"] = record
    return end, record


def select(plan, req, clients, assigned, pending):
    """El plan guardado se reemplaza sólo por una mejora verificada con su vehículo y horario."""
    trace = plan.geo.meta
    trace.update(selected="senda-tw", reason="ventanas")
    matrix = req["matrix_m"]
    stop = plan.deadline
    start = perf_counter()
    special = any(plan.geo.cuts) or trace["mixed"] or bool(pending)
    search = trace["enabled"]["reassign"] and special and len(clients) <= 96 and len(plan.units) <= 16
    fraction, mode = initial_budget(plan, req, clients, assigned, pending, search)
    if fraction < 1.:
        plan.deadline = min(stop, start+max(0., stop-start)*fraction)
    trace["load_budget"] = dict(reason=mode, fraction=fraction,
                                 available_ms=round(1000*max(0., stop-start),3))
    try:
        vs, routes, reps, left = plan.load([r[:] for r in assigned])
    finally:
        plan.deadline = stop
    trace["load_budget"]["elapsed_ms"] = round(1000*(perf_counter()-start),3)
    best = (vs, routes, reps, list(pending)+left)
    if not search or not clients:
        return best

    def score(vs, rs, reps):
        served = sum(len(r) for v, r, a in zip(vs, rs, reps)
                     if a and a.get("lifo_respetado", True) and plan.accessible(v, r, a))
        empty = len(plan.units)-len(vs) if plan.exact else 0
        return (len(clients)-served, empty, sum(distance(matrix, r) for r in rs),
                max((plan.I.labels(r, plan.starts[v])[1][-1] for v, r in zip(vs, rs)), default=0))

    incumbent = score(vs, routes, reps)
    trace["initial_pending"] = incumbent[0]
    if not incumbent[0] and not incumbent[1] and not trace["mixed"]:
        return best
    trace["reason"] = "recuperar-pendientes" if incumbent[0] or incumbent[1] else "mejorar-flota"
    seen = set()
    window = [.025]
    verification = None
    # Un límite por intento evita que la primera ruta difícil consuma todo el margen.
    try:
        probe = lateral_probe(req, plan.fleet, trace)
        def proposals():
            if (incumbent[0] and trace["enabled"].get("reinsert") and trace["enabled"]["lateral"]
                    and perf_counter() < stop):
                from reinsert3d import propose
                stats = trace["reinsert"] = {}
                rs = propose(req, plan, clients, stop, stats)
                if rs is not None:
                    yield rs, "reinsercion-mixta" if stats.get("mixed") else "reinsercion-3d"
            yield from ((routes, "insercion-fisica") for routes in
                        alternatives(plan, matrix, clients, stop, probe))
            # 2.1: si aún faltan entregas y queda tiempo de la solicitud, repetir la reinserción con otra semilla y
            # verificar sin la ventana corta. Un único intento fallido no prueba que no haya plan.
            k = 0
            while (incumbent[0] and trace["enabled"].get("persist") and perf_counter() < stop
                   and trace.get("reinsert", {}).get("status") in ("propuesta", "sin-propuesta")):
                k += 1
                window[0] = .25
                old = trace["reinsert"]
                trace.setdefault("reinsert_previos", []).append(
                    [old["status"], old.get("verification", {}).get("outcome")])
                stats = trace["reinsert"] = {}
                rs = propose(dict(req, seed=(int(req.get("seed", 20260726))+7919*k) % 2**31), plan, clients, stop, stats)
                stats["reintento"] = k
                if rs is not None:
                    yield rs, "reinsercion-mixta" if stats.get("mixed") else "reinsercion-3d"

        for rs, method in proposals():
            if perf_counter() >= stop:
                break
            active = [v for v in plan.units if rs[v]]
            seqs = [rs[v] for v in active]
            sig = tuple(tuple(r) for r in rs)
            if sig in seen or (incumbent[:2] == (0, 0) and sum(distance(matrix, r) for r in seqs) > incumbent[2]+EPS):
                continue
            seen.add(sig)
            attempt = []
            mixed = method == "reinsercion-mixta"
            if mixed:
                opened = perf_counter()
                cutoff, verification = mixed_window(trace, rs, stop, opened)
            elif verification is not None:
                verification["alternatives"] += 1
            for v in active:
                tick = perf_counter()
                plan.deadline = cutoff if mixed and verification["shared"] else min(stop, tick+max(window[0], 2*plan.slowest))
                result = None
                if mixed:
                    check = dict(vehicle=v, limit_ms=round(1000*max(0.,plan.deadline-tick), 3))
                    verification["checks"].append(check)
                    if tick >= cutoff:
                        check.update(outcome="tiempo", spent_ms=0.)
                        verification["outcome"] = "tiempo"
                        break
                if mixed and plan.valid(v,rs[v]):
                    # Prueba exclusiva de esta propuesta. Sin contaminar la caché
                    # ni aceptar la aproximación nativa como colocación final.
                    trial = dict(trace, _include_short=True, lateral_hits=0, lateral_attempts=0)
                    src = dict(plan.sources[v], _adaptive=trial)
                    out = plan.er._pack_route(src, rs[v], v, plan.items, plan.variant, {},
                                      deadline=plan.deadline, perfil=plan.perfil)
                    trace["lateral_attempts"] += trial["lateral_attempts"]
                    trace["lateral_hits"] += trial["lateral_hits"]
                    check.update(first=out["status"], first_ms=round(1000*(perf_counter()-tick), 3))
                    if out["status"] == "heuristic-feasible" and plan.accessible(v, rs[v], out):
                        result = out
                if result is None:
                    result = plan.trial(v, rs[v])
                ok = plan.accessible(v, rs[v], result)
                if mixed:
                    done = perf_counter()
                    why = ("ok" if ok else "filtro" if "first" not in check else "tiempo" if done >= plan.deadline
                           else "acceso" if result or check["first"] == "heuristic-feasible" else "sin-acomodo")
                    check.update(outcome=why, spent_ms=round(1000*(done-tick), 3),
                                 packer=result.get("packer") if result else None)
                    if not ok:
                        verification["outcome"] = why
                if not ok:
                    break
                attempt.append(result)
            else:
                trace["verified_candidates"] += 1
                key = score(active, seqs, attempt)
                if mixed:
                    verification["outcome"] = "completa" if perf_counter() <= cutoff else "fuera-de-tiempo"
                elif verification is not None:
                    verification["alternatives_ok"] += 1
                if key < incumbent and perf_counter() <= (cutoff if mixed else stop):
                    incumbent = key
                    best = (active, seqs, attempt, [])
                    trace["selected"] = method
                    if method in ("reinsercion-3d", "reinsercion-mixta"):
                        trace["reinsert"]["accepted"] = True
            if mixed:
                closed = perf_counter()
                verification.update(spent_ms=round(1000*(closed-opened), 3),
                                    remaining_ms=round(1000*(stop-closed), 3))
    finally:
        plan.deadline = stop
    return best
