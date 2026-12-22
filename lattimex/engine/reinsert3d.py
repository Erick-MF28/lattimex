"""Generar rutas por reinserción. Un resultado nativo nunca autoriza el despacho."""
from __future__ import annotations
import ctypes as ct
from functools import lru_cache
from time import perf_counter
from lattimex import native


@lru_cache(None)
def library():
    try:
        propose = ct.CDLL(str(native.INSERT_LIB)).propose3d
    except (OSError, AttributeError):
        return None
    propose.argtypes = ([ct.c_int]*4 + [ct.c_uint32, ct.c_double]
                        + [ct.POINTER(ct.c_double)]*5 + [ct.POINTER(ct.c_int)]*2)
    propose.restype = ct.c_int
    return propose


def long_items(req, plan, clients):
    """Clasificar por la unidad admisible más amplia. Sin reducir masa ni volumen."""
    if (not clients or len(clients)>96 or len(plan.units)>16 or
            len(req["packages"])>384 or sorted(clients)!=list(range(1,len(req["matrix_m"]))) or
            any(set(v.get("doors") or ["rear"])!={"rear"} for v in plan.fleet)):
        return []
    seen, forced = set(), []
    for b in req["packages"]:
        c = b["node"]
        if not b.get("keep_upright") or not plan.eligible.get(c):
            return []
        seen.add(c)
        x = max(b["dims_cm"][:2])
        if all(x > max(plan.fleet[v]["cargo_cm"][1], plan.fleet[v]["cargo_cm"][0]*.5)+1e-6
               for v in plan.eligible[c]):
            forced.append(b)
    return forced if seen == set(clients) else []


def eligible(req, plan, clients):
    return bool(req["packages"]) and len(long_items(req,plan,clients))==len(req["packages"])


def decode(values, k, clients, exact):
    routes, r = [], []
    for value in values:
        if value:
            r.append(value)
        else:
            routes.append(r)
            r = []
    if (r or len(routes)!=k or (exact and not all(routes))
            or sorted(c for route in routes for c in route)!=sorted(clients)):
        return None
    return routes


def propose(req, plan, clients, stop, stats):
    pieces = long_items(req,plan,clients)
    partial = len(pieces)!=len(req["packages"])
    stats.update(forced=len(pieces), total=len(req["packages"]))
    if not pieces or (partial and not plan.geo.meta["enabled"].get("mixed_reinsert")):
        stats["status"]="otra-geometria"
        return None
    solver=library()
    if solver is None:
        stats["status"]="sin-biblioteca"
        return None
    n,k=len(clients)+1,len(plan.units)
    inst=plan.I
    def flatten(rows,cols):
        data=[x for row in rows for x in row]
        if len(data)!=cols:
            raise ValueError("Tamaño incompatible para la reinserción")
        return (ct.c_double*cols)(*data)
    matrix=flatten(req["matrix_m"],n*n)
    times=flatten(inst.t,n*n)
    units=flatten(([*v["cargo_cm"],plan.kg[i],plan.vol[i],plan.starts[i]]
                   for i,v in enumerate(plan.fleet)),6*k)
    nodes=flatten(([inst.e[c],inst.l[c],inst.s[c],plan.weight.get(c,0),plan.volume.get(c,0)]
                   for c in range(n)),5*n)
    def item(b):
        a,w,z=b["dims_cm"]
        return b["node"],max(a,w),min(a,w),z,b.get("stackable",True),b.get("fragile",False)
    # Al proyectar conservamos todas las filas de nodes, incluso las de clientes
    # sin pieza larga. Sólo la prueba auxiliar de pilas usa un subconjunto.
    stats["mixed"] = partial
    boxes=flatten(map(item,pieces),6*len(pieces))
    out=(ct.c_int*(n-1+k))()
    work=(ct.c_int*2)()
    start=perf_counter()
    budget=seconds=min(.65, .55*(stop-start))
    if seconds<=.002:
        stats["status"]="sin-tiempo"
        return None
    # Una caja corta también puede consumir una base por sí sola. Primero
    # intentar pilas con todas las cajas. Si faltan apoyos, relajar únicamente
    # la prueba auxiliar y exigir de nuevo la carga completa fuera de la DLL.
    if partial:
        all_boxes=flatten(map(item,req["packages"]),6*len(req["packages"]))
        rc=solver(n,k,len(req["packages"]),plan.exact,int(req.get("seed",20260726)),
                  min(.05,seconds*.25),matrix,times,units,nodes,all_boxes,out,work)
        stats.update(full_iterations=work[0],full_trials=work[1])
        if rc==1:
            stats.update(status="propuesta",projection=False,elapsed=perf_counter()-start,
                         iterations=work[0],trials=work[1],budget=budget)
            return decode(out,k,clients,plan.exact)
        seconds-=perf_counter()-start
        if seconds<=.002:
            stats["status"]="sin-tiempo"
            return None
    stats["projection"]=partial
    rc=solver(n,k,len(pieces),plan.exact,int(req.get("seed",20260726)),seconds,
              matrix,times,units,nodes,boxes,out,work)
    stats.update(status="propuesta" if rc==1 else "sin-propuesta" if rc==0 else "error",
                 elapsed=perf_counter()-start,iterations=work[0],trials=work[1],budget=budget)
    return decode(out,k,clients,plan.exact) if rc==1 else None
