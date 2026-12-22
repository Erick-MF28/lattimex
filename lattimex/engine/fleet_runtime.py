"""Private heterogeneous fleet orchestration; existing SENDA ABI is unchanged.

Heuristic assignments have finite search limits, actual per-vehicle capacity
and independent 3D validation. Failure means unresolved, not proven infeasible.
"""
from __future__ import annotations

import itertools
import math
import time

ASSIGNMENT_STATES = 4000
ASSIGNMENT_STARTS = 4
REPAIR_CANDIDATES = 24


def _fits(item, vehicle):
    dims = item['dims_cm']
    rotations = [(dims[0], dims[1], dims[2]), (dims[1], dims[0], dims[2])] \
        if item.get('keep_upright') else set(itertools.permutations(dims))
    return any(all(a <= b + 1e-6 for a, b in zip(rotation, vehicle['cargo_cm'])) for rotation in rotations)


def _insertion(matrix, route, node):
    positions = [(matrix[a][node] + matrix[node][b] - matrix[a][b], i)
                 for i, (a, b) in enumerate(zip([0] + route, route + [0]))]
    return min(positions)


def _assign(matrix, nodes, eligible, volumes, weights, caps, limits, attempt, deadline, exact=True, geometry=None):
    """Bounded backtracking, most constrained customers first; exact used fleet."""
    k = len(caps)
    order = sorted(nodes, key=lambda n: (len(eligible[n]),
        -max(volumes[n] / max(caps[i] for i in eligible[n]),
             weights[n] / max(limits[i] for i in eligible[n])),
        ((n * 7919 + attempt * 104729) % 65521) if attempt else n))
    routes = [[] for _ in caps]; loads = [0.] * k; masses = [0.] * k
    states = 0

    def choices(pos):
        node = order[pos]
        empty = sum(not route for route in routes)
        options = []
        for i in eligible[node]:
            if exact and len(order) - pos == empty and routes[i]:
                continue
            if loads[i] + volumes[node] > caps[i] + 1e-6 or masses[i] + weights[node] > limits[i] + 1e-6:
                continue
            if geometry and not geometry.fits(i, routes[i]+[node]):
                continue
            delta, at = _insertion(matrix, routes[i], node)
            pressure = max((loads[i]+volumes[node])/caps[i], (masses[i]+weights[node])/limits[i])
            # Different complete candidates, all under physical limits.
            key = ((pressure, delta) if attempt % 2 else (delta, pressure))
            options.append((key, (i + attempt) % k, i, at))
        return iter(sorted(options))

    # Pila explícita para hasta 999 destinos sin depender del límite de recursión.
    stack, moves = [choices(0)], []
    while stack and states < ASSIGNMENT_STATES and time.perf_counter() < deadline:
        option = next(stack[-1], None)
        if option is None:
            stack.pop()
            if moves:
                i, at = moves.pop()
                node = routes[i].pop(at)
                loads[i] -= volumes[node]
                masses[i] -= weights[node]
            continue
        _, _, i, at = option
        states += 1
        node = order[len(moves)]
        routes[i].insert(at, node)
        loads[i] += volumes[node]
        masses[i] += weights[node]
        moves.append((i, at))
        if len(moves) == len(order):
            if not exact or all(routes):
                return routes, states
            stack.append(iter(()))
        else:
            stack.append(choices(len(moves)))
    return None, states


def solve_fleet(req, er):
    started = time.perf_counter()
    fleet = req['fleet']; matrix = req['matrix_m']; k = len(fleet)
    budget = float(req.get('budget_sec', 10)); profile = req.get('perfil', 'fast')
    deadline = started + max(budget * er.PERFILES.get(profile, er.PERFILES['fast'])['reloj'], budget + 30)
    exact = req.get("fleet_mode", "exact") == "exact"
    deadline = min(deadline, req.get("_deadline", deadline))
    from adaptativo import Geometry
    geo = Geometry(req, fleet)
    geo.meta.update(selected="flota", reason="unidades-heterogeneas")
    variant = er._variant(req.get('constraints') or {})
    sources = [er._normalized_source(dict(req, vehicle=v), 1) for v in fleet]
    items = er._items_by_customer(sources[0])
    caps = [s['vehicle']['capacity'] for s in sources]
    limits = [s['vehicle']['maxWeightKg'] for s in sources]
    packages = {}
    for package in req['packages']:
        packages.setdefault(package['node'], []).append(package)
    nodes = sorted(packages)
    volumes = {n: sum(math.prod(p['dims_cm']) for p in packages[n]) for n in nodes}
    weights = {n: sum(float(p.get('weight_kg', 0)) for p in packages[n]) for n in nodes}
    eligible = {n: [i for i, v in enumerate(fleet) if volumes[n] <= caps[i] + 1e-6 and
        weights[n] <= limits[i] + 1e-6 and all(_fits(p, v) for p in packages[n])] for n in nodes}
    cores = {}
    cache = {}
    counters = {'assignment_states': 0, 'assignment_candidates': 0, 'repair_candidates': 0}

    def capacity_ok(route, i):
        return bool(route and all(i in eligible[n] for n in route) and geo.fits(i, route) and
            sum(volumes[n] for n in route) <= caps[i] + 1e-6 and
            sum(weights[n] for n in route) <= limits[i] + 1e-6)

    def pack(route, i):
        return er._pack_route(sources[i], route, i, items, variant, cache, deadline=deadline, perfil=profile)

    def key(routes, reports):
        raw = er._clave_solucion(matrix, routes, reports)
        if raw[0]:
            return raw
        blocked = sum(not er._evaluar_acceso(r, rep["placements"], fleet[i].get("doors") or ["rear"])["factible"]
                      for i, (r, rep) in enumerate(zip(routes, reports)))
        return (blocked, *raw[1:])

    best = None
    assignments = set()
    if (not exact or len(nodes) >= k) and all(eligible.values()) and sum(volumes.values()) <= sum(caps)+1e-6 \
            and sum(weights.values()) <= sum(limits)+1e-6:
        for attempt in range(ASSIGNMENT_STARTS):
            if time.perf_counter() > deadline:
                break
            # 2.1: plazo por intento. Con uno común, el acomodo del primer reparto dejaba sin tiempo a los equilibrados.
            assignment_deadline = min(deadline, time.perf_counter() + max(1., budget * .25))
            routes, states = _assign(matrix, nodes, eligible, volumes, weights, caps, limits,
                                     attempt, assignment_deadline, exact=exact or (attempt > 0 and len(nodes) >= k), geometry=geo)
            counters['assignment_states'] += states
            if routes is None:
                continue
            signature = tuple(tuple(sorted(r)) for r in routes)
            if signature in assignments:
                continue
            assignments.add(signature); counters['assignment_candidates'] += 1
            if not all(routes):
                # Las rutas vacías son unidades de reserva. Omitirlas sólo si el plan ya verifica.
                active = [i for i, r in enumerate(routes) if r]
                if not all(pack(routes[i], i)['status'] == 'heuristic-feasible' for i in active):
                    continue
                reduced = dict(req, fleet=[fleet[i] for i in active], fleet_count=len(active), fleet_mode='exact',
                               _deadline=deadline)
                result = solve_fleet(reduced, er)
                if result['feasible']:
                    for r in result['routes']:
                        r['vehicle_index'] = active[r['vehicle_index']]
                    return result
                continue
            reports = [pack(r, i) for i, r in enumerate(routes)]
            candidate = (key(routes, reports), routes, reports)
            if best is None or candidate[0] < best[0]:
                best = candidate
            if candidate[0][0] == 0 and not geo.meta["enabled"]["reassign"]:
                break

    if best is not None:
        _, routes, reports = best
        # Repair actual packing failures with bounded moves/swaps between units.
        for _ in range(3):
            current = key(routes, reports); improved = None; evaluated = 0
            if current[0] == 0 or time.perf_counter() > deadline:
                break
            for i, report in enumerate(reports):
                if report['status'] == 'heuristic-feasible':
                    continue
                for node in routes[i][:8]:
                    for j in eligible[node]:
                        if i == j:
                            continue
                        for other in [None] + routes[j][:3]:
                            if other is None and len(routes[i]) == 1:
                                continue
                            left = [n for n in routes[i] if n != node]
                            right = [n for n in routes[j] if n != other]
                            right.insert(_insertion(matrix, right, node)[1], node)
                            if other is not None:
                                left.insert(_insertion(matrix, left, other)[1], other)
                            if not capacity_ok(left, i) or not capacity_ok(right, j):
                                continue
                            if evaluated >= REPAIR_CANDIDATES or time.perf_counter() > deadline:
                                break
                            evaluated += 1
                            candidate_routes = list(routes); candidate_reports = list(reports)
                            candidate_routes[i], candidate_routes[j] = left, right
                            candidate_reports[i], candidate_reports[j] = pack(left, i), pack(right, j)
                            if key(candidate_routes, candidate_reports) < current:
                                improved = (candidate_routes, candidate_reports)
                                break
                        if improved or evaluated >= REPAIR_CANDIDATES:
                            break
                    if improved or evaluated >= REPAIR_CANDIDATES:
                        break
                if improved or evaluated >= REPAIR_CANDIDATES:
                    break
            counters['repair_candidates'] += evaluated
            if not improved:
                break
            routes, reports = improved

        # SENDA optimizes each assigned sequence without changing its vehicle.
        routing_deadline = min(deadline, started + budget)
        for i, route in enumerate(routes):
            remaining = routing_deadline - time.perf_counter()
            if remaining < .1 or reports[i]['status'] != 'heuristic-feasible' or len(route) < 3:
                continue
            indexes = [0] + route
            local_matrix = [[matrix[a][b] for b in indexes] for a in indexes]
            local_demands = {j: volumes[n] for j, n in enumerate(indexes) if j}
            core = er._elegir_nucleo(req.get('router'), len(route), 1)
            cores[core] = er.huella("LATTIMEX_CORE") if core == 'senda' else er.CORE_SHA
            candidate = er._solve_routing(local_matrix, local_demands, caps[i], len(indexes),
                int(req.get('seed', 20260726)) + i, remaining / (k - i),
                warm=[list(range(1, len(indexes)))], fleet_hint=1, router=req.get('router'))
            if len(candidate) != 1 or sorted(candidate[0]) != list(range(1, len(indexes))):
                continue
            sequence = [indexes[j] for j in candidate[0]]
            if er._route_distance_m(matrix, sequence) >= er._route_distance_m(matrix, route) - 1e-6:
                continue
            report = pack(sequence, i)
            if report["status"] != "heuristic-feasible" and geo.meta["enabled"].get("turn"):
                # 2.1: el mismo recorrido en sentido contrario puede caber aunque éste no quepa.
                back = sequence[::-1]
                if er._route_distance_m(matrix, back) < er._route_distance_m(matrix, route) - 1e-6:
                    other = pack(back, i)
                    if other["status"] == "heuristic-feasible":
                        sequence, report = back, other
            if (report["status"] == "heuristic-feasible" and
                    er._evaluar_acceso(sequence, report["placements"], fleet[i].get("doors") or ["rear"])["factible"]):
                routes[i], reports[i] = sequence, report
    else:
        routes, reports = [], []

    # Último recurso, informado: sin orden de descarga sólo en las rutas que no caben con él.
    relaxed = []
    if routes and not req.get('strict_lifo') and er._sin_lifo(variant) != variant:
        for i, route in enumerate(routes):
            if reports[i]['status'] != 'heuristic-feasible':
                report = er._pack_route(sources[i], route, i, items, variant, cache, perfil=profile, relajar=True, deadline=deadline)
                if report['status'] == 'heuristic-feasible':
                    reports[i] = report; relaxed.append(i)
    feasible = (len(routes) == k and all(report['status'] == 'heuristic-feasible' for report in reports)
                and all(capacity_ok(route, i) for i, route in enumerate(routes)))
    if routes:
        assert sorted(n for route in routes for n in route) == nodes
    if feasible:
        polished = er._pulir_orden_rutas(sources, routes, reports, items, variant, deadline)
        relaxed = [i for i in relaxed if i not in polished]
    accesses = [er._evaluar_acceso(route, report.get('placements') or [], fleet[i].get('doors', ['rear']))
        if report['status'] == 'heuristic-feasible' else None
        for i, (route, report) in enumerate(zip(routes, reports))]
    rescues = []
    if feasible and er.RESCATE:
        for i in range(k):
            rs, reps, accs, log = er._rescatar_acceso(sources[i], matrix, [routes[i]], [reports[i]],
                [accesses[i]], items, variant, cache, deadline, profile, fleet[i].get('doors', ['rear']))
            routes[i], reports[i], accesses[i] = rs[0], reps[0], accs[0]
            rescues.append({'vehicle_index': i, **log})
    out_routes = []
    for i, (route, report) in enumerate(zip(routes, reports)):
        out_routes.append({'vehicle_index': i, 'sequence': route,
            'distance_m': round(er._route_distance_m(matrix, route), 1),
            'packages': [p['id'] for n in route for p in packages[n]],
            'loading_status': report['status'], 'packer': report.get('packer'), 'placements': report.get('placements'),
            'utilization': report.get('utilization'), 'acceso': accesses[i],
            'packing_feasible': report['status'] == 'heuristic-feasible',
            'operational_feasible': accesses[i]['factible'] if accesses[i] else None,
            'lifo_respetado': report.get('lifo_respetado', True)})
    warnings = [{'codigo': 'orden-de-descarga-relajado', 'rutas': relaxed,
                 'mensaje': 'Estas rutas no caben respetando el orden de descarga; su acomodo lo ignora y el '
                            'operador tendrá que mover cajas al entregar.'}] if relaxed else []
    return {'contract': 'pen3q.lattimex.solve.v1', 'feasible': feasible, 'packing_feasible': feasible,
        'lifo_estricto': all(r['lifo_respetado'] for r in out_routes) if feasible else None,
        'advertencias': warnings,
        'operational_feasible': all(a['factible'] for a in accesses) if feasible and all(accesses) else None,
        'solution_status': 'feasible' if feasible else 'heuristic-unresolved',
        'vehicles': len(routes), 'total_distance_m': round(sum(r['distance_m'] for r in out_routes), 1),
        'routes': out_routes, 'metrics': {'runtime_sec': round(time.perf_counter()-started, 3),
            'fleet': counters, 'acceso_rescate': rescues},
        'engine': {'version': er.ENGINE_VERSION, 'cores': cores,
                   'core': next(iter(cores.values())) if len(cores) == 1 else None, 'perfil': profile,
                   'router': 'senda-per-assigned-vehicle'}}
