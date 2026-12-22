# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""SENDA-TW sobre una instancia de Solomon o Gehring-Homberger (formato TXT de la literatura).

Convenciones DIMACS: costo y tiempo de viaje de cada arco = distancia euclidiana truncada a una décima; el
vehículo puede esperar y debe INICIAR el servicio dentro de la ventana; regresa al depósito antes de su cierre.
Se trabaja en enteros (décimas). La flota es la de la instancia (VEHICLE NUMBER).

Uso: python -m lattimex vrptw C101.txt --time 10 [--seed 1] [--bks 827.3] [--sol C101.sol]
Explicación y resultados: paper/guia_senda_tw.pdf.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from . import native
from .engine import ventanas


def read_solomon(path: str | Path) -> dict:
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    name = lines[0].strip() or Path(path).stem
    fleet = cap = None
    rows = []
    for i, ln in enumerate(lines):
        up = ln.strip().upper()
        if up.startswith("NUMBER") and "CAPACITY" in up:
            fleet, cap = (int(float(x)) for x in lines[i + 1].split()[:2])
        parts = ln.split()
        if len(parts) == 7 and all(p.replace(".", "", 1).replace("-", "", 1).isdigit() for p in parts):
            rows.append([float(p) for p in parts])
    if fleet is None or not rows:
        raise ValueError(f"{path}: no parece una instancia de Solomon/Homberger")
    rows.sort(key=lambda r: r[0])
    if int(rows[0][0]) != 0:
        raise ValueError(f"{path}: el primer nodo (depósito) debe tener id 0")
    return {"name": name, "fleet": fleet, "capacity": cap, "nodes": rows}


def _instancia(inst: dict) -> ventanas.Inst:
    rows = inst["nodes"]
    xy = [(r[1], r[2]) for r in rows]
    n = len(rows)
    t = [[int(math.floor(10 * math.hypot(xy[a][0] - xy[b][0], xy[a][1] - xy[b][1]))) for b in range(n)] for a in range(n)]
    dem = [int(r[3]) for r in rows]
    e = [int(round(10 * r[4])) for r in rows]
    l = [int(round(10 * r[5])) for r in rows]
    s = [int(round(10 * r[6])) for r in rows]
    return ventanas.Inst(t, dem, e, l, s, inst["capacity"], l[0])


def verify(I: ventanas.Inst, routes, n: int, cap: int, fleet: int) -> list[str]:
    """Verificación independiente del núcleo: cobertura exacta, capacidad, flota y horario de cada ruta."""
    err = []
    seen = sorted(c for r in routes for c in r)
    if seen != list(range(1, n)):
        err.append("cobertura: cada cliente debe aparecer exactamente una vez")
    if len([r for r in routes if r]) > fleet:
        err.append(f"flota: {len(routes)} rutas > {fleet}")
    for k, r in enumerate(routes):
        if sum(I.dem[c] for c in r) > cap:
            err.append(f"ruta {k + 1}: excede la capacidad")
        if not I.feasible(r):
            err.append(f"ruta {k + 1}: incumple una ventana o el cierre del depósito")
    return err


def solve(inst: dict, time_sec: float = 10.0, seed: int = 1) -> dict:
    native.configure()
    t0 = time.perf_counter()
    I = _instancia(inst)
    n, cap, fleet = len(inst["nodes"]), inst["capacity"], inst["fleet"]
    clientes = list(range(1, n))
    routes, pendientes = ventanas._construir(I, clientes, fleet, cap)
    if pendientes:
        pendientes = ventanas._reinsertar(I, routes, [cap] * len(routes), pendientes)
    disponible = max(0.0, time_sec - (time.perf_counter() - t0) - 0.05)
    core = "construccion"
    if not pendientes and ventanas._lib() is not None and disponible > 0.05:
        routes = ventanas._senda_tw(I, clientes, routes, fleet, cap, disponible, seed)
        if getattr(I, "native_used", False):
            core = ventanas.NUCLEO
    routes = [r for r in routes if r]
    errores = verify(I, routes, n, cap, fleet) if not pendientes else [f"{len(pendientes)} clientes sin ruta factible"]
    cost = sum(I.t[0][r[0]] + sum(I.t[a][b] for a, b in zip(r, r[1:])) + I.t[r[-1]][0] for r in routes)
    return {"instance": inst["name"], "core": core, "seed": seed, "time_sec": time_sec, "routes": routes,
            "vehicles": len(routes), "cost": cost / 10.0, "verified": not errores, "errors": errores,
            "budget_exceeded": time.perf_counter() - t0 > time_sec,
            "wall_sec": round(time.perf_counter() - t0, 3)}


def write_solution(path: str | Path, res: dict) -> None:
    lines = [f"Route #{k + 1}: " + " ".join(map(str, r)) for k, r in enumerate(res["routes"])]
    lines.append(f"Cost {res['cost']:.1f}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
