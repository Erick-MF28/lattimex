"""Reparación de jornada sin ventanas. Conserva los vehículos y el resto de la carga."""
from __future__ import annotations

from collections import Counter
import heapq
import math
import time

from fleet_runtime import _fits

EPS = 1e-6


class Repair:
    def __init__(self, req, result, er, windows, stop, tries=8, scan=.18, pack=.18):
        self.tries, self.scan, self.pack = tries, scan, pack
        self.req, self.base, self.er, self.windows = req, result, er, windows
        self.stop = stop
        self.routes = result["routes"][:]
        self.matrix = req["matrix_m"]
        cfg = dict(windows.SCHEDULE_DEFAULT, **(req.get("schedule") or {}))
        self.units = [r.get("vehicle_index", i) for i, r in enumerate(self.routes)]
        self.vehicles = [req["fleet"][v] if req.get("fleet") else req["vehicle"] for v in self.units]
        self.depart = windows.salidas_de_rutas(req, result)
        self.max_s = [(cfg["return_min"]-t)*60. for t in self.depart]
        self.travel = req.get("matrix_sec")
        self.speed = max(1., cfg["speed_kmh"])/3.6
        services = req.get("service_min") or []
        self.service = [0.] + [60.*float(services[c] if c < len(services) and services[c] is not None
                                        else cfg["service_min"]) for c in range(1, len(self.matrix))]
        self.goods = {}
        for p in req["packages"]:
            self.goods.setdefault(p["node"], []).append(p)
        self.variant = er._variant(req.get("constraints") or {})
        self.sources = {}
        self.cache = {}
        self.attempts = Counter()
        self.moves = []

    def seconds(self, a, b):
        return self.travel[a][b] if self.travel is not None else self.matrix[a][b]/self.speed

    def duration(self, r):
        return sum(self.service[c] for c in r) + sum(self.seconds(a,b) for a,b in zip([0]+r, r+[0]))

    def meters(self, r):
        return sum(self.matrix[a][b] for a,b in zip([0]+r, r+[0]))

    def fits(self, i, r):
        vehicle = self.vehicles[i]
        goods = [p for c in r for p in self.goods[c]]
        cap = math.prod(vehicle["cargo_cm"])
        return (bool(r) and sum(p.get("weight_kg", 0) for p in goods) <= vehicle["max_weight_kg"]+EPS
                and sum(math.prod(p["dims_cm"]) for p in goods) <= min(cap, vehicle.get("max_volume_cm3", cap))+EPS
                and all(_fits(p, vehicle) for p in goods))

    def best_insertion(self, path, block, slack):
        # Se conserva el sentido de cada arco, tanto en tiempo como en distancia.
        first, last = block[0], block[-1]
        inside = sum(self.seconds(x,y) for x,y in zip(block, block[1:])) + sum(self.service[x] for x in block)
        matrix = self.matrix
        best = None
        for k, (a, b) in enumerate(zip([0]+path, path+[0])):
            dt = self.seconds(a,first)+inside+self.seconds(last,b)-self.seconds(a,b)
            if dt > slack+EPS:
                continue
            key = (matrix[a][first]+matrix[last][b]-matrix[a][b], dt, k)
            if best is None or key < best:
                best = key
        if best is not None:
            k = best[-1]
            return path[:k]+block+path[k:]

    def candidates(self, i, mode, until):
        routes = [t["sequence"] for t in self.routes]
        r = routes[i]
        slack = [self.max_s[j]-self.duration(s) for j,s in enumerate(routes)]
        old = [self.meters(s) for s in routes]
        heap = []
        serial = 0
        def offer(changes):
            nonlocal serial
            if any(self.duration(path) > self.max_s[j]+EPS for j,path in changes.items()):
                return
            extra = sum(self.meters(path)-old[j] for j,path in changes.items())
            back = max(self.depart[j]*60+self.duration(path) for j,path in changes.items())
            serial += 1
            item = (-extra,-back,serial,changes)
            if len(heap) < 48:
                heapq.heappush(heap,item)
            elif item[:2] > heap[0][:2]:
                heapq.heapreplace(heap,item)

        if mode == "orden":
            for a in range(len(r)):
                if time.perf_counter() >= until:
                    break
                left = r[:a]+r[a+1:]
                new = self.best_insertion(left, [r[a]], self.max_s[i]-self.duration(left))
                if new:
                    offer({i:new})
                for b in range(a+2,len(r)+1):
                    if b % 16 == 0 and time.perf_counter() >= until:
                        break
                    new = r[:a]+r[a:b][::-1]+r[b:]
                    if self.duration(new) <= self.max_s[i]+EPS:
                        offer({i:new})
        elif mode == "traslado":
            # Buscar bloques cercanos a la cantidad de servicio que falta y luego
            # extremos más cortos o más largos. Conservar una ruta no vacía.
            avg = sum(self.service[c] for c in r)/max(1,len(r))
            need = math.ceil(-slack[i]/max(1.,avg))
            sizes = sorted(range(1,min(12,len(r)-1)+1), key=lambda k: (abs(k-need), k))
            for size in sizes:
                for a in range(len(r)-size+1):
                    if time.perf_counter() >= until:
                        break
                    left = r[:a]+r[a+size:]
                    if self.duration(left) > self.max_s[i]+EPS:
                        continue
                    block = r[a:a+size]
                    for j, s in enumerate(routes):
                        if time.perf_counter() >= until:
                            break
                        if i == j or slack[j] < -EPS:
                            continue
                        right = self.best_insertion(s, block, slack[j])
                        if right:
                            offer({i:left,j:right})
                if time.perf_counter() >= until:
                    break
        elif mode == "intercambio":
            for a,c in enumerate(r):
                if time.perf_counter() >= until:
                    break
                for j,s in enumerate(routes):
                    if i == j or slack[j] < -EPS:
                        continue
                    for b,d in enumerate(s):
                        if time.perf_counter() >= until:
                            break
                        left = r[:a]+[d]+r[a+1:]
                        if self.duration(left) <= self.max_s[i]+EPS:
                            offer({i:left,j:s[:b]+[c]+s[b+1:]})
        else:
            # Reoptimizar únicamente el par implicado, con su salida real y
            # tiempos de servicio. Los vehículos conservan su identidad.
            for j in sorted(range(len(routes)), key=lambda v: -slack[v]):
                if j == i or slack[j] < -EPS or time.perf_counter() >= until:
                    continue
                s = routes[j]
                for al, ar in ((r,s),(r[::-1],s),(r,s[::-1])):
                    for k in range(1,len(al)):
                        if time.perf_counter() >= until:
                            break
                        for h in range(1,len(ar)):
                            if h % 16 == 0 and time.perf_counter() >= until:
                                break
                            offer({i:al[:k]+ar[h:],j:ar[:h]+al[k:]})
        return [entry[-1] for entry in sorted(heap, key=lambda x:(-x[0],-x[1],x[2]))]

    def materialize(self, i, r):
        if time.perf_counter() >= self.stop or not self.fits(i,r):
            return None
        vehicle, er = self.vehicles[i], self.er
        if i not in self.sources:
            src = er._normalized_source(dict(self.req,vehicle=vehicle),1)
            self.sources[i] = src, er._items_by_customer(src)
        src, by_node = self.sources[i]
        meta = {b["id"]:b for c in r for b in by_node[c]}
        rank = {c:k+1 for k,c in enumerate(r)}
        cargo = vehicle["cargo_cm"]
        variant = er._con_lifo(self.variant) or self.variant
        v = sum(b["volumeCm3"] for b in meta.values())
        kg = sum(b["weightKg"] for b in meta.values())
        count = sum(len(self.goods[c]) for c in r)
        if not meta or len(meta) != count:
            return None
        # Conservar las coordenadas posibles. Retirar una caja puede dejar una
        # superior sin apoyo y por ello se vuelve a verificar el conjunto.
        old = self.routes[i]
        boxes = [dict(b,deliveryRank=rank[b["clientIndex"]]) for b in old.get("placements") or []
                 if b["clientIndex"] in rank]
        label = "conservado"
        def correct(pl):
            return (len(pl)==count and {str(b["guideId"]):b["clientIndex"] for b in pl} ==
                    {str(k):b["clientIndex"] for k,b in meta.items()} and
                    er._verificar(pl,cargo,variant) is None)
        if not correct(boxes):
            if time.perf_counter() >= self.stop:
                return None
            end = min(self.stop,time.perf_counter()+self.pack)
            items = [dict(id=b["id"],dims=b["dimensionsCm"],rank=rank[b["clientIndex"]],fragile=b["fragile"])
                     for b in meta.values()]
            rep = None
            if er.p3l_packer.AVAILABLE:
                rep = er._p3l_report(items,cargo,variant,variant,meta,rank,er.P3L_MS,
                                     int(self.req.get("seed",20260726))+self.units[i],v,kg,src["vehicle"],end)
            if rep is None and time.perf_counter() < end:
                rep = er._pack_route(src,r,self.units[i],by_node,variant,self.cache,deadline=end,
                                     perfil=self.req.get("perfil","fast"))
            if not rep or rep["status"] != "heuristic-feasible" or not correct(rep["placements"]):
                return None
            boxes, label = rep["placements"], rep.get("packer")
        if time.perf_counter() >= self.stop:
            return None
        acc = er._evaluar_acceso(r,boxes,vehicle.get("doors") or ["rear"])
        if not acc or not acc["factible"]:
            return None
        return dict(old,sequence=r,vehicle_index=self.units[i],distance_m=round(self.meters(r),1),
                    packages=[b["guideId"] for b in meta.values()],loading_status="heuristic-feasible",
                    packer=label,utilization=v/src["vehicle"]["capacity"],placements=boxes,acceso=acc,
                    packing_feasible=True,operational_feasible=True,lifo_respetado=True,
                    restricciones_aplicadas=variant)

    def fix(self, i):
        seen = set()
        for mode in ("orden","traslado","intercambio","dos-rutas"):
            if time.perf_counter() >= self.stop:
                break
            until = min(self.stop, time.perf_counter()+self.scan)
            offers = self.candidates(i, mode, until)
            initial = self.attempts[mode]
            self.attempts[mode] += 0
            for changes in offers:
                if time.perf_counter() >= self.stop or self.attempts[mode] - initial >= self.tries:
                    break
                sig = tuple((v,tuple(s)) for v,s in changes.items())
                if sig in seen or not all(self.fits(v,s) for v,s in changes.items()):
                    continue
                seen.add(sig)
                self.attempts[mode] += 1
                updated = {}
                for j, path in changes.items():
                    row = self.materialize(j,path)
                    if not row:
                        break
                    updated[j] = row
                else:
                    for j,row in updated.items():
                        self.routes[j] = row
                    self.moves.append(dict(method=mode,vehicles=[self.units[j] for j in updated]))
                    return True
        return False

    def solve(self, late):
        if self.base.get("sin_asignar") or not self.base.get("lifo_estricto") or not self.base.get("feasible"):
            return None
        if any(not r.get("operational_feasible") or not r.get("packing_feasible") for r in self.routes):
            return None
        for i in late:
            if not self.fix(i):
                return None
        original = Counter(c for r in self.base["routes"] for c in r["sequence"])
        if original != Counter(c for r in self.routes for c in r["sequence"]):
            return None
        result = dict(self.base,routes=self.routes,metrics=dict(self.base["metrics"]),
                      advertencias=list(self.base.get("advertencias",[])))
        if self.windows.excede_jornada(self.req,result) or time.perf_counter() >= self.stop:
            return None
        result["total_distance_m"] = round(sum(self.meters(r["sequence"]) for r in self.routes),1)
        doors = list(dict.fromkeys(d for v in self.vehicles for d in (v.get("doors") or ["rear"])))
        result["metrics"]["acceso"] = self.er._resumen_acceso([r["acceso"] for r in self.routes],doors)
        return result


def repair(req, result, er, windows, late):
    start = time.perf_counter()
    remaining = req["_deadline"]-start
    stop = start + min(2., max(0.,remaining)*.30)
    stats = dict(attempted=False,accepted=False,initial_m=result["total_distance_m"],remaining_s=round(remaining,4))
    if remaining < .15 or windows.aplica(req):
        return None, stats
    runner = Repair(req,result,er,windows,stop)
    plan = runner.solve(late)
    wide = (req.get("_adaptive") or {}).get("enabled", {}).get("persist")
    if plan is None and wide and runner.attempts:
        # 2.1: segunda pasada con más candidatos y más tiempo por acomodo. Rendirse aquí lleva a rehacer todo el reparto.
        now = time.perf_counter()
        stats["first"] = dict(attempts=dict(runner.attempts), elapsed_s=round(now-start,5))
        runner = Repair(req,result,er,windows,now+min(8.,max(0.,req["_deadline"]-now)*.30),tries=48,scan=.6,pack=.5)
        plan = runner.solve(late)
    stats.update(attempted=bool(runner.attempts),moves=runner.moves,attempts=dict(runner.attempts),
                 elapsed_s=round(time.perf_counter()-start,5),accepted=plan is not None)
    return plan, stats
