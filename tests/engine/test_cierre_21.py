"""2.1: sentido de ruta, cierre verificado y salida sugerida. Los cálculos rápidos se contrastan con fuerza bruta."""
import copy
import random
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from lattimex import native  # noqa: E402
native.configure()
import cierre  # noqa: E402
import engine_runtime as er  # noqa: E402
import plan_fisico  # noqa: E402
import ventanas  # noqa: E402

VAN = {"cargo_cm": [300, 160, 160], "max_weight_kg": 900, "doors": ["rear"]}


def pedido(n=8, k=2, seed=1, dirigida=True, tw=False, caja=(40, 40, 40)):
    rnd = random.Random(seed)
    xy = [(0, 0)] + [(rnd.uniform(-9000, 9000), rnd.uniform(-9000, 9000)) for _ in range(n)]
    d = [[0.0 if i == j else ((a[0]-b[0])**2+(a[1]-b[1])**2)**.5*(rnd.uniform(1, 1.3) if dirigida else 1)
          for j, b in enumerate(xy)] for i, a in enumerate(xy)]
    if not dirigida:
        d = [[(d[i][j]+d[j][i])/2 for j in range(n+1)] for i in range(n+1)]
    return dict(fleet=[dict(VAN) for _ in range(k)], fleet_count=k, fleet_mode="up_to", strict_lifo=True, matrix_m=d,
                packages=[dict(id=f"g{c}#{j}", node=c, dims_cm=list(caja), weight_kg=5) for c in range(1, n+1) for j in (1, 2)],
                constraints=dict(support=True, fragility=True, lifo=True), budget_sec=1.0, seed=7,
                schedule=dict(depart_min=480, return_min=1200, speed_kmh=30, service_min=5),
                time_windows=[None]+[[540+20*c, 720+20*c] for c in range(1, n+1)] if tw else None)


def plan_de(req, rutas):
    """Plan ya cargado con las rutas dadas, por el mismo empacador del motor."""
    er.reiniciar_h4()
    I, depart, starts, tws = cierre.instancia(req, ventanas)
    out = []
    for v, r in enumerate(rutas):
        src = er._normalized_source(dict(req, vehicle=req["fleet"][v], fleet_count=1), 1)
        rep = er._pack_route(src, r, v, er._items_by_customer(src), er._variant(req["constraints"]), {})
        assert rep["status"] == "heuristic-feasible"
        out.append(dict(vehicle_index=v, sequence=list(r), distance_m=round(er._route_distance_m(req["matrix_m"], r), 1),
                        packages=[], placements=rep["placements"], acceso=er._evaluar_acceso(r, rep["placements"], ["rear"]),
                        packing_feasible=True, operational_feasible=True, lifo_respetado=True, loading_status=rep["status"],
                        horario=cierre.horario(I, ventanas, tws, depart, starts[v], depart, r) if req["time_windows"] else None))
    return dict(routes=out, feasible=True, advertencias=[], sin_asignar=[], metrics={}, vehicles=len(out),
                total_distance_m=round(sum(r["distance_m"] for r in out), 1))


def metros(req, plan):
    m = req["matrix_m"]
    return sum(m[a][b] for r in plan["routes"] for a, b in zip([0]+r["sequence"], r["sequence"]+[0]))


class Movimientos(unittest.TestCase):
    def test_diferencias_contra_recalculo(self):
        """Cada movimiento propuesto conserva las entregas y su ahorro coincide con recalcular las rutas completas."""
        vistos = 0
        for seed in range(6):
            req = pedido(9, 3, seed, tw=False)
            orden = list(range(1, 10))
            random.Random(seed).shuffle(orden)
            plan = plan_de(req, [orden[:4], orden[4:7], orden[7:]])
            c = cierre.Cierre(req, plan, er, ventanas, time.perf_counter()+30)
            for delta, _, cambio in c.cambios():
                real = sum(c.metros(r)-c.metros(c.rs[v]) for v, r in cambio.items())
                self.assertAlmostEqual(delta, real, places=5)
                self.assertEqual(sorted(x for r in cambio.values() for x in r), sorted(x for v in cambio for x in c.rs[v]))
                vistos += 1
        self.assertGreater(vistos, 300)

    def test_encuentra_lo_mismo_que_una_busqueda_exhaustiva_de_una_ruta(self):
        """Traslados e inversiones de una ruta: el mejor ahorro es el de enumerarlos todos sin fórmulas."""
        for seed in range(5):
            req = pedido(7, 1, seed)
            r = list(range(1, 8))
            plan = plan_de(req, [r])
            c = cierre.Cierre(req, plan, er, ventanas, time.perf_counter()+30)
            base = c.metros(r)
            todas = [r[:i]+r[i:j][::-1]+r[j:] for i in range(7) for j in range(i+2, 8)]
            for largo in (1, 2, 3):
                for i in range(8-largo):
                    resto = r[:i]+r[i+largo:]
                    todas += [resto[:k]+r[i:i+largo]+resto[k:] for k in range(len(resto)+1)]
            mejor = min(c.metros(x)-base for x in todas)
            self.assertAlmostEqual(c.cambios()[0][0], mejor, places=5)


class CierreVerificado(unittest.TestCase):
    def comprobar(self, req, antes, despues):
        self.assertLess(metros(req, despues), metros(req, antes))
        self.assertEqual(sorted(c for r in antes["routes"] for c in r["sequence"]),
                         sorted(c for r in despues["routes"] for c in r["sequence"]))
        I, _, starts, _ = cierre.instancia(req, ventanas)
        fin = lambda p: max(I.labels(r["sequence"], starts[r["vehicle_index"]])[1][-1] for r in p["routes"])
        self.assertLessEqual(fin(despues), fin(antes)+1e-6)
        for r in despues["routes"]:
            self.assertTrue(I.feasible(r["sequence"], starts[r["vehicle_index"]]))
            self.assertIsNone(er._verificar(r["placements"], VAN["cargo_cm"], "all-constraints"))
            self.assertEqual({b["clientIndex"] for b in r["placements"]}, set(r["sequence"]))
            self.assertAlmostEqual(r["distance_m"], er._route_distance_m(req["matrix_m"], r["sequence"]), delta=.06)

    def test_mejora_sin_cambiar_el_servicio(self):
        hechos = 0
        for seed in range(5):
            req = pedido(8, 2, seed)
            antes = plan_de(req, [[1, 2, 3, 4], [5, 6, 7, 8]])
            copia = copy.deepcopy(antes)
            despues, stats = cierre.mejorar(req, antes, er, ventanas)
            self.assertEqual(antes, copia)                       # el plan de entrada no se toca
            if despues:
                self.comprobar(req, antes, despues)
                hechos += 1
        self.assertGreaterEqual(hechos, 4)

    def test_con_ventanas_y_salidas_distintas(self):
        req = pedido(8, 2, 3, tw=True)
        req["schedule"]["vehicle_start_min"] = [480, 510]
        antes = plan_de(req, [[1, 3, 5, 7], [2, 4, 6, 8]])
        despues, _ = cierre.mejorar(req, antes, er, ventanas)
        if despues:
            self.comprobar(req, antes, despues)
            for r in despues["routes"]:
                for p in r["horario"]["paradas"]:
                    self.assertTrue(p["ventana"][0]-.1 <= p["inicio_min"] <= p["ventana"][1]+.1)

    def test_no_acepta_mas_movimientos_de_carga(self):
        req = pedido(8, 2, 0)
        antes = plan_de(req, [[1, 2, 3, 4], [5, 6, 7, 8]])
        real = er._evaluar_acceso
        with patch.object(er, "_evaluar_acceso", side_effect=lambda *a: dict(real(*a), movimientos_max=2, movimientos_totales=9)):
            with patch.object(er, "_clave_acceso", side_effect=lambda a, d: (0, a["movimientos_max"], a["movimientos_totales"], d)):
                for r in antes["routes"]:
                    r["acceso"] = dict(r["acceso"], movimientos_max=0, movimientos_totales=0)
                self.assertIsNone(cierre.mejorar(req, antes, er, ventanas)[0])

    def test_flota_exacta_no_vacia_unidades(self):
        req = dict(pedido(6, 3, 2), fleet_mode="exact")
        antes = plan_de(req, [[1, 2, 3, 4], [5], [6]])
        despues, _ = cierre.mejorar(req, antes, er, ventanas)
        self.assertEqual(len((despues or antes)["routes"]), 3)

    def test_sin_tiempo_conserva_el_plan(self):
        req = dict(pedido(), _deadline=time.perf_counter()-1)
        self.assertEqual(cierre.mejorar(req, plan_de(req, [[1, 2, 3, 4], [5, 6, 7, 8]]), er, ventanas)[0], None)

    def test_mismo_recorrido_prefiere_regresar_antes(self):
        """Matriz simétrica y ventana tardía en un extremo: invertir no cambia los metros y evita la espera."""
        req = pedido(3, 1, 4, dirigida=False)
        req["matrix_m"] = [[0, 9000, 9500, 9000], [9000, 0, 900, 1600], [9500, 900, 0, 900], [9000, 1600, 900, 0]]
        req["time_windows"] = [None, [700, 900], None, None]
        antes = plan_de(req, [[1, 2, 3]])
        despues, stats = cierre.mejorar(req, antes, er, ventanas)
        self.assertEqual(despues["routes"][0]["sequence"], [3, 2, 1])
        self.assertAlmostEqual(metros(req, antes), metros(req, despues))
        self.assertLess(despues["routes"][0]["horario"]["regreso_min"], antes["routes"][0]["horario"]["regreso_min"])


class Salida(unittest.TestCase):
    def test_holgura_contra_barrido(self):
        """La salida sugerida es la última (al minuto) que no mueve el regreso ni incumple una ventana."""
        positivos = 0
        for seed in range(40):
            rnd = random.Random(seed)
            req = pedido(5, 1, seed, tw=True)
            req["time_windows"] = [None]+[[a, a+rnd.choice([30, 90, 200])] for a in sorted(rnd.uniform(500, 800) for _ in range(5))]
            I, _, _, _ = cierre.instancia(req, ventanas)
            r = [1, 2, 3, 4, 5]
            if not I.feasible(r, 0):
                continue
            regreso = I.labels(r, 0)[1][-1]
            mejor = max(m for m in range(0, 700) if I.feasible(r, 60*m) and I.labels(r, 60*m)[1][-1] == regreso)
            self.assertEqual(int(cierre.holgura(I, r, 0)[0]//60), mejor)
            positivos += mejor > 0
        self.assertGreater(positivos, 5)

    def test_se_informa_y_no_cambia_la_salida(self):
        req = pedido(5, 1, 1, tw=True)
        res = er.solve(req)
        for r in res["routes"]:
            h = r["horario"]
            self.assertEqual(h["salida_min"], 480)
            self.assertEqual(h["salida_sugerida_min"], 480+h["espera_evitable_min"])
            self.assertLessEqual(h["espera_evitable_min"], h["espera_total_min"]+.1)


class Sentido(unittest.TestCase):
    def test_invierte_antes_de_mover_guias(self):
        req = dict(pedido(4, 2, 5, dirigida=False, tw=False), time_windows=None)
        res = er.solve(req)                                       # prepara _adaptive y bibliotecas
        self.assertTrue(res["despachable"])
        I, _, starts, _ = cierre.instancia(req, ventanas)
        req = dict(req, _adaptive=er.adaptativo.policy(req))
        srcs = [er._normalized_source(dict(req, vehicle=v, fleet_count=1), 1) for v in req["fleet"]]
        plan = plan_fisico.PlanFisico(req, er, I, req["fleet"], srcs, starts, "all-constraints", "fast", time.perf_counter()+10)
        real = plan.trial
        plan.trial = lambda v, r, relax=False: None if r == [1, 2, 3] else real(v, r, relax)
        used, rs, reps, left = plan.load([[1, 2, 3], [4]])
        self.assertEqual((rs, left), ([[3, 2, 1], [4]], []))
        self.assertEqual((plan.counts["inversiones"], plan.counts["traslados"]), (1, 0))

    def test_traslado_prueba_los_dos_sentidos_del_destino(self):
        """La guía cabía en la otra unidad, pero sólo recorriéndola al revés."""
        req = dict(pedido(5, 2, 6, dirigida=False), time_windows=None)
        req = dict(req, _adaptive=er.adaptativo.policy(req))
        I, _, starts, _ = cierre.instancia(req, ventanas)
        srcs = [er._normalized_source(dict(req, vehicle=v, fleet_count=1), 1) for v in req["fleet"]]
        plan = plan_fisico.PlanFisico(req, er, I, req["fleet"], srcs, starts, "all-constraints", "fast", time.perf_counter()+20)
        real = plan.trial
        mala = lambda v, r: v == 0 and 3 in r or v == 1 and 3 in r and r.index(4) < r.index(5)
        plan.trial = lambda v, r, relax=False: None if mala(v, r) else real(v, r, relax)
        _, rs, _, left = plan.load([[1, 2, 3], [4, 5]])
        self.assertEqual(left, [])
        self.assertIn(3, rs[1])
        self.assertLess(rs[1].index(5), rs[1].index(4))

    def test_cierre_acepta_el_sentido_que_si_cabe(self):
        req = pedido(8, 2, 0, dirigida=False)
        antes = plan_de(req, [[1, 2, 3, 4], [5, 6, 7, 8]])
        base, _ = cierre.mejorar(req, antes, er, ventanas)
        meta = {frozenset((tuple(r["sequence"]), tuple(r["sequence"][::-1]))) for r in base["routes"]}
        real = cierre.Cierre.cargar
        solo = lambda self, v, r: real(self, v, r) if r[0] < r[-1] else None       # sólo «cabe» en un sentido
        with patch.object(cierre.Cierre, "cargar", solo):
            nuevo, _ = cierre.mejorar(req, antes, er, ventanas)
        self.assertLess(metros(req, nuevo), metros(req, antes))
        self.assertTrue(all(r["sequence"][0] < r["sequence"][-1] or r["sequence"] in ([1, 2, 3, 4], [5, 6, 7, 8]) for r in nuevo["routes"]))
        self.assertTrue(meta)

    def test_insiste_mientras_haya_pendientes(self):
        """Una propuesta que no se verifica no termina la búsqueda: se repite con otra semilla."""
        import reinsert3d
        from test_seleccion import data
        for activo in (True, False):
            q, p, c = data(True)
            p.geo.meta["enabled"].update(mixed_reinsert=True, defer_mixed=True, persist=activo)
            p.deadline = time.perf_counter()+3
            real, semillas = reinsert3d.propose, []

            def propose(req, plan, clients, stop, stats):
                semillas.append(req.get("seed"))
                rs = real(req, plan, clients, stop, stats)
                stats["status"] = "propuesta"
                return rs if len(semillas) >= 3 else None
            with patch.object(reinsert3d, "propose", propose), patch.object(er.adaptativo, "alternatives", return_value=[]):
                vs, rs, reps, left = er.adaptativo.select(p, q, c, [[], []], c)
            self.assertEqual(len(semillas), 3 if activo else 1)
            self.assertEqual(len(set(semillas)), len(semillas))
            self.assertEqual(left, [] if activo else c)

    def test_interruptor(self):
        self.assertTrue(er.adaptativo.options()["turn"] and er.adaptativo.options()["closing"])
        res = er.solve(dict(pedido(), adaptive={"closing": False}))
        self.assertNotIn("cierre", res["metrics"])


class CargaGeneral(unittest.TestCase):
    """2.1: flota mixta sin ventanas y rutas que no caben completas."""

    def plan(self, n, k, segundos=20, **extra):
        req = dict(pedido(n, k, 6), time_windows=None, **extra)
        req = dict(req, _adaptive=er.adaptativo.policy(req))
        I, _, starts, _ = cierre.instancia(req, ventanas)
        srcs = [er._normalized_source(dict(req, vehicle=v, fleet_count=1), 1) for v in req["fleet"]]
        return plan_fisico.PlanFisico(req, er, I, req["fleet"], srcs, starts, "all-constraints", "fast", time.perf_counter()+segundos)

    def test_aligera_sin_vaciar_la_ruta(self):
        """Caben 5 entregas por unidad. Sacar una sola no basta: antes se retiraban de una en una o todas."""
        plan = self.plan(9, 2)
        real = plan.trial
        plan.trial = lambda v, r, relax=False: None if len(r) > 5 else real(v, r, relax)
        used, rs, reps, left = plan.load([list(range(1, 10)), []])
        self.assertEqual(left, [])
        self.assertEqual(sorted(len(r) for r in rs), [4, 5])
        self.assertEqual(sorted(c for r in rs for c in r), list(range(1, 10)))
        self.assertEqual(plan.counts["aligeradas"], 1)

    def test_lo_que_no_tiene_lugar_queda_pendiente_y_lo_demas_se_conserva(self):
        plan = self.plan(12, 2)
        real = plan.trial
        plan.trial = lambda v, r, relax=False: None if len(r) > 5 else real(v, r, relax)
        _, rs, reps, left = plan.load([list(range(1, 13)), []])
        self.assertEqual([len(r) for r in rs], [5, 5])
        self.assertEqual(len(left), 2)
        self.assertTrue(all(reps))

    def test_el_sondeo_restituye_el_plazo(self):
        plan = self.plan(4, 2)
        fin = plan.deadline
        vistos = []
        with self.assertRaises(RuntimeError):
            def falla():
                vistos.append((plan.deadline, plan.probe))
                raise RuntimeError
            plan.explore(1/3, falla)
        self.assertEqual((plan.deadline, plan.probe), (fin, None))
        self.assertLess(vistos[0][0], fin)
        self.assertGreaterEqual(vistos[0][1], plan_fisico.PROBE_S)

    def mixta(self, **extra):
        req = dict(pedido(10, 3, 9), time_windows=None, fleet_mode="exact", strict_lifo=False, **extra)
        req["fleet"][2] = {"cargo_cm": [420, 210, 210], "max_weight_kg": 3500, "doors": ["rear"]}
        return req

    def test_flota_mixta_sin_ventanas_reparte_con_la_jornada(self):
        req = self.mixta()
        antes = er.solve(dict(req, adaptive={"shift_core": False, "closing": False}))
        res = er.solve(req)
        self.assertTrue(res["despachable"])
        self.assertEqual(res["metrics"]["sin_ventanas"], "senda-tw-jornada")
        self.assertEqual(len(res["routes"]), 3)
        self.assertEqual(res["advertencias"], [])
        self.assertLessEqual(res["total_distance_m"], antes["total_distance_m"] + 1)
        self.assertLessEqual(max(r["horario"]["regreso_min"] for r in res["routes"]), 1200)

    def test_si_no_queda_completo_decide_el_camino_de_siempre(self):
        real = ventanas.solve_tw

        def incompleto(req, *a, **k):
            res = real(req, *a, **k)
            if isinstance(res, dict):
                res["sin_asignar"] = [{"node": 1}]
            return res
        with patch.object(ventanas, "solve_tw", side_effect=incompleto):
            res = er.solve(self.mixta())
        self.assertTrue(res["despachable"])
        self.assertNotIn("sin_ventanas", res["metrics"])
        self.assertEqual(res["metrics"]["adaptive"]["shift_core"], {"pendientes": 1})

    def test_si_no_se_puede_cargar_prueba_otro_reparto_antes_de_la_jornada(self):
        req = dict(pedido(10, 3, 9), time_windows=None, fleet_mode="exact", strict_lifo=False)
        real, semillas = er._solve_sin_ventanas, []

        def primero_falla(q):
            semillas.append(q["seed"])
            res = real(q)
            if len(semillas) == 1:
                res["feasible"] = res["routes"][0]["packing_feasible"] = False
            return res
        with patch.object(er, "_solve_sin_ventanas", side_effect=primero_falla):
            res = er.solve(req)
        self.assertTrue(res["despachable"])
        self.assertEqual(len(semillas), 2)
        self.assertNotEqual(*semillas)
        self.assertEqual(res["metrics"]["adaptive"]["repartos_extra"], 1)

    def test_un_reparto_que_acomoda_no_se_repite(self):
        with patch.object(er, "_solve_sin_ventanas", side_effect=er._solve_sin_ventanas) as reparto:
            res = er.solve(dict(pedido(10, 3, 9), time_windows=None, fleet_mode="exact", strict_lifo=False))
        self.assertTrue(res["despachable"])
        self.assertEqual(reparto.call_count, 1)
        self.assertNotIn("repartos_extra", res["metrics"]["adaptive"])

    def test_cada_reparto_tiene_su_plazo(self):
        import fleet_runtime
        real, plazos = fleet_runtime._assign, []

        def assign(*a, **k):
            plazos.append(a[8] - time.perf_counter())
            time.sleep(.6)
            return real(*a, **k)
        with patch.object(fleet_runtime, "_assign", assign):
            er.solve(self.mixta(adaptive={"shift_core": False}))
        self.assertGreater(len(plazos), 1)
        self.assertTrue(all(p > .9 for p in plazos), plazos)


class JornadaSinVentanas(unittest.TestCase):
    """2.1: la reparación local insiste antes de rehacer el reparto, y el respaldo nunca devuelve un plan dominado."""

    def largas(self):
        """Dos unidades; la primera se pasa de la jornada y la segunda tiene lugar."""
        req = dict(pedido(8, 2, 6), time_windows=None, fleet_mode="exact", strict_lifo=False)
        res = er.solve(req)
        self.assertTrue(res["despachable"])
        return dict(req, _adaptive=er.adaptativo.policy(req), _deadline=time.perf_counter()+20), res

    def test_segunda_pasada_mas_amplia(self):
        import jornada_local
        req, res = self.largas()
        vistos = []

        class Falso:
            def __init__(self, *a, tries=8, scan=.18, pack=.18):
                vistos.append((tries, scan, pack, a[4] - time.perf_counter()))
                self.attempts, self.moves = {"orden": 8}, []

            def solve(self, late):
                return None if len(vistos) == 1 else {"plan": 2}
        with patch.object(jornada_local, "Repair", Falso):
            plan, stats = jornada_local.repair(req, res, er, ventanas, [0])
            self.assertEqual(plan, {"plan": 2})
            self.assertEqual(stats["first"]["attempts"], {"orden": 8})
            self.assertTrue(all(b > a for a, b in zip(vistos[0], vistos[1])), vistos)
            self.assertLessEqual(vistos[1][3], 8.0)
            vistos.clear()
            apagada = dict(req, _adaptive=er.adaptativo.policy(dict(req, adaptive={"persist": False})))
            self.assertIsNone(jornada_local.repair(apagada, res, er, ventanas, [0])[0])
            self.assertEqual(len(vistos), 1)

    def test_dominado_exige_carga_distancia_y_regreso(self):
        req, res = self.largas()
        km = res["total_distance_m"]
        peor = dict(res, total_distance_m=km + 5000)
        self.assertTrue(er._dominado(req, peor, res, ventanas))
        self.assertFalse(er._dominado(req, dict(res, total_distance_m=km - 5000), res, ventanas))
        sin_carga = dict(res, routes=[dict(r, packing_feasible=False) for r in res["routes"]])
        self.assertFalse(er._dominado(req, peor, sin_carga, ventanas))
        relajada = dict(res, routes=[dict(r, lifo_respetado=False) for r in res["routes"]])
        self.assertFalse(er._dominado(req, peor, relajada, ventanas))
        with patch.object(ventanas, "regresos_sin_ventanas", side_effect=lambda q, p: [1300 if p is res else 1250]):
            self.assertFalse(er._dominado(req, peor, res, ventanas))


class PrimeraPasada(unittest.TestCase):
    """2.1: P3L se cortaba a media pasada; en un equipo ocupado o lento la carga baja salía alta."""

    def setUp(self):
        mezcla = [[32, 32, 38]] * 3 + [[40, 30, 20]] * 4 + [[50, 50, 30]] * 2 + [[60, 40, 15]] * 3
        self.cajas = [{"id": f"C{i}-{k}", "dims": d, "rank": i, "fragile": False}
                      for i in range(1, 11) for k, d in enumerate(mezcla)]
        self.caja = [600, 240, 76]

    def test_termina_la_pasada_aunque_rebase_el_corte(self):
        pack = er.p3l_packer.pack
        self.assertFalse(pack(self.cajas, self.caja, "all-constraints", time_ms=2)[0])
        ok, pl = pack(self.cajas, self.caja, "all-constraints", time_ms=2, first_ms=20000)
        self.assertTrue(ok)
        self.assertEqual(len(pl), len(self.cajas))

    def test_no_rebasa_el_limite_de_la_solicitud(self):
        paquetes = [dict(id=c["id"], node=c["rank"], dims_cm=c["dims"], weight_kg=5) for c in self.cajas]
        req = {"vehicle": {"cargo_cm": [600, 240, 220], "max_weight_kg": 7000}, "packages": paquetes,
               "matrix_m": [[0.0] * 11 for _ in range(11)]}
        src = er._normalized_source(req, 1)
        vistos = []
        real = er.p3l_packer.pack
        with patch.object(er.p3l_packer, "pack", side_effect=lambda *a, **k: vistos.append(k["first_ms"]) or real(*a, **k)):
            er.reiniciar_h4()
            t = time.perf_counter()
            er._pack_route(src, list(range(1, 11)), 0, er._items_by_customer(src), "all-constraints", {}, deadline=t+.03)
            self.assertLess(time.perf_counter()-t, .6)
        self.assertTrue(vistos and max(vistos) <= 30)


if __name__ == "__main__":
    unittest.main()
