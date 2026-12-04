"""Ruteo con ventanas de entrega (Comercial Planner v2.0): selección del núcleo, ventanas respetadas (comprobadas
aparte), guías no entregables con su motivo y sugerencias, y flota mixta."""
import math
import random
import unittest

from lattimex import native
native.configure()
import engine_runtime as er  # noqa: E402
import ventanas  # noqa: E402

VAN = {"cargo_cm": [300, 170, 170], "max_weight_kg": 1300, "doors": ["rear"]}
CHICA = {"cargo_cm": [180, 130, 130], "max_weight_kg": 600, "doors": ["rear"]}


def instancia(n=30, seed=5, ventanas_cada=2, k=3, fleet=None):
    rnd = random.Random(seed)
    pts = [(0.0, 0.0)] + [(rnd.uniform(-6000, 6000), rnd.uniform(-6000, 6000)) for _ in range(n)]
    matrix = [[round(math.dist(a, b) * 1.3, 1) for b in pts] for a in pts]
    packages = [{"id": f"G{c}", "node": c, "dims_cm": [rnd.choice([30, 40, 50]), 30, rnd.choice([20, 30])],
                 "weight_kg": rnd.uniform(1, 15)} for c in range(1, n + 1)]
    tw = [None] + [([540 + 60 * (c % 4), 540 + 60 * (c % 4) + 150] if c % ventanas_cada == 0 else None) for c in range(1, n + 1)]
    req = {"matrix_m": matrix, "packages": packages, "constraints": {"support": True, "fragility": True, "lifo": True},
           "budget_sec": 3, "time_windows": tw, "schedule": {"depart_min": 480, "return_min": 1200, "speed_kmh": 25, "service_min": 5}}
    if fleet:
        req["fleet"], req["fleet_count"] = fleet, len(fleet)
    else:
        req["vehicle"], req["fleet_count"] = VAN, k
    return req


def comprobar(test, req, res):
    """Recalcula los horarios con la matriz y la velocidad, sin usar el código del motor."""
    sch, tw = req["schedule"], req["time_windows"]
    v = sch["speed_kmh"] / 3.6
    for r in res["routes"]:
        reloj, prev = 0.0, 0
        for c in r["sequence"]:
            reloj += (sch["service_min"] * 60 if prev else 0) + round(req["matrix_m"][prev][c] / v)
            if tw[c]:
                reloj = max(reloj, (tw[c][0] - sch["depart_min"]) * 60)
                test.assertLessEqual(sch["depart_min"] + reloj / 60, tw[c][1] + 1e-6, f"llega tarde a {c}")
            prev = c
        reloj += sch["service_min"] * 60 + round(req["matrix_m"][prev][0] / v)
        test.assertLessEqual(sch["depart_min"] + reloj / 60, sch["return_min"] + 1e-6)


@unittest.skipUnless(ventanas._lib() is not None, "falta compilar SENDA-TW")
class VentanasMotorTest(unittest.TestCase):
    def test_sin_ventanas_usa_senda5(self):
        req = instancia(ventanas_cada=10**9)
        self.assertFalse(ventanas.aplica(req))
        res = er.solve(req)
        self.assertNotEqual(res["metrics"]["nucleo"], ventanas.NUCLEO)

    def test_con_ventanas_las_respeta(self):
        req = instancia()
        res = er.solve(req)
        self.assertEqual(res["metrics"]["nucleo"], ventanas.NUCLEO)
        servidos = sorted(c for r in res["routes"] for c in r["sequence"])
        faltan = sorted(x["node"] for x in res["sin_asignar"])
        self.assertEqual(sorted(servidos + faltan), list(range(1, 31)))
        comprobar(self, req, res)
        for r in res["routes"]:
            for p in r["horario"]["paradas"]:
                if p["ventana"]:
                    self.assertLessEqual(p["ventana"][0] - 1e-6, p["inicio_min"])
                    self.assertLessEqual(p["inicio_min"], p["ventana"][1] + 1e-6)

    def test_ventana_inalcanzable_se_informa(self):
        req = instancia()
        req["time_windows"][7] = [470, 485]          # cierra 5 min después de salir: no se llega
        res = er.solve(req)
        x = {s["node"]: s for s in res["sin_asignar"]}
        self.assertIn(7, x)
        self.assertEqual(x[7]["codigo"], "ventana-inalcanzable")
        self.assertEqual(x[7]["packages"], ["G7"])
        self.assertEqual([s["codigo"] for s in res["sugerencias"]], ["agregar-unidad", "siguiente-operacion"])
        self.assertFalse(res["completo"])
        comprobar(self, req, res)

    def test_flota_chica_deja_no_entregables(self):
        req = instancia(n=40, ventanas_cada=1, k=1)   # una unidad y todas con ventana de 2.5 h
        res = er.solve(req)
        self.assertGreater(len(res["sin_asignar"]), 0)
        self.assertTrue(all(x["codigo"] in ("sin-unidad-en-ventana", "sin-cupo-3d", "ventana-inalcanzable")
                            for x in res["sin_asignar"]))
        comprobar(self, req, res)

    def test_flota_mixta_respeta_cada_unidad(self):
        req = instancia(fleet=[VAN, CHICA, CHICA])
        res = er.solve(req)
        comprobar(self, req, res)
        vol = {p["node"]: p["dims_cm"][0] * p["dims_cm"][1] * p["dims_cm"][2] for p in req["packages"]}
        for r in res["routes"]:
            veh = req["fleet"][r["vehicle_index"]]
            self.assertLessEqual(sum(vol[c] for c in r["sequence"]), math.prod(veh["cargo_cm"]))
            self.assertTrue(r["packing_feasible"])
        self.assertEqual(len({r["vehicle_index"] for r in res["routes"]}), len(res["routes"]))

    def test_salida_por_unidad(self):
        """2.0.9: cada unidad sale a su hora; ninguna ruta sale antes de su unidad, se respetan ventanas y jornada."""
        req = instancia(n=36, fleet=[VAN, VAN, CHICA])
        req["schedule"] = dict(req["schedule"], vehicle_start_min=[480, 600, 660], route_start_min=480)
        res = er.solve(req)
        self.assertEqual(res["metrics"]["nucleo"], ventanas.NUCLEO)
        sch, tw, v = req["schedule"], req["time_windows"], req["schedule"]["speed_kmh"] / 3.6
        for r in res["routes"]:
            salida = sch["vehicle_start_min"][r["vehicle_index"]]
            self.assertEqual(r["horario"]["salida_min"], salida)
            reloj, prev = salida * 60.0, 0
            for c in r["sequence"]:
                reloj += (sch["service_min"] * 60 if prev else 0) + round(req["matrix_m"][prev][c] / v)
                if tw[c]:
                    reloj = max(reloj, tw[c][0] * 60)
                    self.assertLessEqual(reloj / 60, tw[c][1] + 1e-6, f"llega tarde a {c}")
                prev = c
            reloj += sch["service_min"] * 60 + round(req["matrix_m"][prev][0] / v)
            self.assertLessEqual(reloj / 60, sch["return_min"] + 1e-6)
            self.assertAlmostEqual(r["horario"]["regreso_min"], reloj / 60, delta=0.1)
        self.assertEqual(len({r["vehicle_index"] for r in res["routes"]}), len(res["routes"]))

    def test_salida_por_unidad_sin_ventanas_avisa_horas_extra(self):
        """Sin ventanas y con la jornada corta: todas las guías con las unidades elegidas, aviso con la salida de cada una."""
        req = instancia(n=40, ventanas_cada=10**9, fleet=[VAN, VAN])
        req["schedule"] = dict(req["schedule"], return_min=600, vehicle_start_min=[480, 540])
        res = er.solve(req)
        self.assertEqual(sorted(c for r in res["routes"] for c in r["sequence"]), list(range(1, 41)))
        aviso = [a for a in res["advertencias"] if a["codigo"] == "jornada-excedida"]
        self.assertTrue(aviso)
        self.assertIn("cada unidad sale a su hora", aviso[0]["mensaje"])
        for r in res["routes"]:
            self.assertEqual(r["horario"]["salida_min"], req["schedule"]["vehicle_start_min"][r["vehicle_index"]])


if __name__ == "__main__":
    unittest.main()
