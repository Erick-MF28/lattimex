# -*- coding: utf-8 -*-
"""Pruebas del acomodador P3L, del verificador estricto y de la relajación informada (versión 1.1.0).

    python -m lattimex build
    python -m unittest discover -s tests/engine -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lattimex import native  # noqa: E402

native.configure()

import engine_runtime as er  # noqa: E402
import p3l_packer as pp  # noqa: E402


def caja(x, y, z, l, w, h, rank, fragile=False):
    return {"x": x, "y": y, "z": z, "l": l, "w": w, "h": h, "rank": rank, "fragile": fragile}


class VerificadorTest(unittest.TestCase):
    CARGO = [100, 50, 100]

    def test_acomodo_correcto(self):
        boxes = [caja(0, 0, 0, 100, 50, 50, 2), caja(0, 0, 50, 100, 50, 50, 1)]   # la última entrega abajo
        self.assertIsNone(pp.verify(boxes, self.CARGO, "all-constraints"))

    def test_caja_posterior_encima(self):
        # la 1.0.0 lo aceptaba: la caja de la segunda entrega queda encima de la primera
        boxes = [caja(0, 0, 0, 100, 50, 50, 1), caja(0, 0, 50, 100, 50, 50, 2)]
        self.assertEqual(pp.verify(boxes, self.CARGO, "all-constraints"), "orden-de-descarga-encima")
        self.assertIsNone(pp.verify(boxes, self.CARGO, "no-lifo"))

    def test_caja_posterior_delante(self):
        boxes = [caja(0, 0, 0, 50, 50, 50, 1), caja(50, 0, 0, 50, 50, 50, 2)]    # puerta en x = L
        self.assertEqual(pp.verify(boxes, self.CARGO, "no-support"), "orden-de-descarga-delante")

    def test_fragilidad_y_soporte(self):
        sobre_fragil = [caja(0, 0, 0, 100, 50, 50, 1, fragile=True), caja(0, 0, 50, 100, 50, 50, 1)]
        self.assertEqual(pp.verify(sobre_fragil, self.CARGO, "no-lifo"), "no-fragil-sobre-fragil")
        volada = [caja(0, 0, 0, 30, 50, 50, 1), caja(0, 0, 50, 100, 50, 50, 1)]
        self.assertEqual(pp.verify(volada, self.CARGO, "no-lifo"), "soporte-insuficiente")
        self.assertIsNone(pp.verify(volada, self.CARGO, "loading-only"))

    def test_solape_y_limites(self):
        self.assertEqual(pp.verify([caja(0, 0, 0, 60, 50, 50, 1), caja(50, 0, 0, 50, 50, 50, 1)],
                                   self.CARGO, "loading-only"), "solape")
        self.assertEqual(pp.verify([caja(60, 0, 0, 50, 50, 50, 1)], self.CARGO, "loading-only"), "fuera-del-contenedor")


class P3LTest(unittest.TestCase):
    def test_disponible_y_valido(self):
        self.assertTrue(pp.AVAILABLE, "compile con `python -m lattimex build`")
        items = [{"id": f"I{i}", "dims": [40 + 5 * (i % 3), 30, 20 + 10 * (i % 2)], "rank": 1 + i // 3, "fragile": i % 4 == 0}
                 for i in range(12)]
        ok, pl = pp.pack(items, [300, 150, 150], "all-constraints")
        self.assertTrue(ok)
        rank = {it["id"]: it for it in items}
        boxes = [{**b, "rank": rank[b["id"]]["rank"], "fragile": rank[b["id"]]["fragile"]} for b in pl]
        self.assertIsNone(pp.verify(boxes, [300, 150, 150], "all-constraints"))


def peticion_cuadro():
    """Cuatro entregas en cuadro, alternando no frágil / frágil; cada caja llena una capa entera.
    Con orden de descarga no existe acomodo para ningún orden del ciclo; sin él, sí."""
    coords = [(0, 0), (10, 0), (0, 10), (-10, 0), (0, -10)]
    M = [[float(round(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 * 100)) for b in coords] for a in coords]
    paquetes = [{"id": f"P{i}", "node": i, "dims_cm": [100, 50, 25], "weight_kg": 1, "fragile": i % 2 == 0,
                 "keep_upright": True} for i in range(1, 5)]
    return {"matrix_m": M, "vehicle": {"cargo_cm": [100, 50, 100], "max_weight_kg": 100}, "fleet_count": 1,
            "packages": paquetes, "constraints": {"support": True, "fragility": True, "lifo": True},
            "budget_sec": 1.0, "seed": 3}


class RelajacionInformadaTest(unittest.TestCase):
    def test_antes_de_relajar_prueba_otro_orden(self):
        """2.1: la ruta más corta no cabe en orden de descarga, pero otra sí. Se prefiere la despachable."""
        res = er.solve(peticion_cuadro())
        self.assertTrue(res["despachable"] and res["lifo_estricto"])
        self.assertEqual(res["routes"][0]["acceso"]["movimientos_max"], 0)
        self.assertEqual(res["advertencias"], [])

    def test_ruta_imposible_se_relaja_y_se_informa(self):
        res = er.solve(dict(peticion_cuadro(), adaptive={"shift_core": False}))      # último recurso, como en 2.0.13
        self.assertTrue(res["feasible"])
        self.assertFalse(res["lifo_estricto"])
        self.assertFalse(res["routes"][0]["lifo_respetado"])
        self.assertEqual(res["advertencias"][0]["codigo"], "orden-de-descarga-relajado")
        self.assertEqual(res["advertencias"][0]["rutas"], [0])

    def test_sin_orden_de_descarga_no_hay_advertencia(self):
        req = peticion_cuadro()
        req["constraints"]["lifo"] = False
        res = er.solve(req)
        self.assertTrue(res["feasible"])
        self.assertTrue(res["lifo_estricto"])
        self.assertEqual(res["advertencias"], [])

    def test_empaque_estricto_no_relaja_por_su_cuenta(self):
        req = peticion_cuadro()
        source = er._normalized_source(req, 1)
        idx = er._items_by_customer(source)
        rep = er._pack_route(source, [1, 2, 3, 4], 0, idx, "all-constraints", {})
        self.assertNotEqual(rep["status"], "heuristic-feasible")
        rel = er._pack_route(source, [1, 2, 3, 4], 0, idx, "all-constraints", {}, relajar=True)
        self.assertEqual(rel["status"], "heuristic-feasible")
        self.assertFalse(rel["lifo_respetado"])


class OrdenSinExigirloTest(unittest.TestCase):
    """Sin orden de descarga P3L colocaba las cajas sin mirar la entrega: la primera podía quedar junto
    a la cabina y el operador tenía que apartar hasta 21 cajas (Planner, 300 entregas Qro)."""

    def peticion(self, constraints):
        coords = [(0, 0)] + [(10 * i, 0) for i in range(1, 9)]
        M = [[float(abs(a[0] - b[0]) * 100) for b in coords] for a in coords]
        paquetes = [{"id": f"P{i}{k}", "node": i, "dims_cm": [40, 30, 30], "weight_kg": 5}
                    for i in range(1, 9) for k in range(3)]
        return {"matrix_m": M, "vehicle": {"cargo_cm": [300, 150, 150], "max_weight_kg": 1000,
                                           "doors": ["rear"]}, "fleet_count": 1,
                "packages": paquetes, "constraints": constraints, "budget_sec": 1.0, "seed": 3}

    def test_sin_lifo_igual_respeta_el_orden_si_cabe(self):
        for c in ({"support": True, "fragility": True, "lifo": False},
                  {"support": False, "fragility": False, "lifo": False}):
            res = er.solve(self.peticion(c))
            self.assertTrue(res["feasible"])
            ruta = res["routes"][0]
            self.assertEqual(ruta["acceso"]["movimientos_max"], 0, c)
            orden = er._variant(c) if er._con_lifo(er._variant(c)) is None else er._con_lifo(er._variant(c))
            self.assertIsNone(er._verificar(ruta["placements"], [300, 150, 150], orden), c)


class R3LTest(unittest.TestCase):
    def test_hasta_k_respeta_el_orden_de_descarga(self):
        # con 2 unidades disponibles y flota "hasta k", R3L reparte el cuadro sin relajar nada
        req = dict(peticion_cuadro(), fleet_count=2, fleet_mode="up_to", budget_sec=2.0)
        res = er.solve(req)
        self.assertTrue(res["feasible"])
        self.assertTrue(res["lifo_estricto"])
        self.assertEqual(res["advertencias"], [])
        self.assertLessEqual(res["vehicles"], 2)
        self.assertEqual(sorted(c for r in res["routes"] for c in r["sequence"]), [1, 2, 3, 4])

    def test_hasta_k_no_apila_y_respeta_volumen_util(self):
        # Dos cajas caben en una sola unidad físicamente. Cada restricción por sí sola obliga a usar dos.
        for apilable, capacidad in [(False, 2000), (True, 1000)]:
            with self.subTest(apilable=apilable, capacidad=capacidad):
                req = {"matrix_m": [[0, 10, 12], [10, 0, 1], [12, 1, 0]],
                       "vehicle": {"cargo_cm": [10, 10, 20], "max_weight_kg": 100, "max_volume_cm3": capacidad},
                       "fleet_count": 2, "fleet_mode": "up_to", "budget_sec": 1,
                       "packages": [{"id": str(i), "node": i, "dims_cm": [10, 10, 10], "weight_kg": 1,
                                     "stackable": apilable} for i in (1, 2)]}
                res = er.solve(req)
                self.assertTrue(res["feasible"])
                self.assertEqual(sorted(r["sequence"] for r in res["routes"]), [[1], [2]])
                self.assertTrue(all(p["z"] == 0 for r in res["routes"] for p in r["placements"]))

    def test_flota_exacta_no_usa_r3l(self):
        res = er.solve(dict(peticion_cuadro(), fleet_count=2, budget_sec=1.0))
        self.assertFalse(str(res["metrics"].get("nucleo")).endswith("+r3l"))
        self.assertEqual(res["vehicles"], 2)


class AcomodoBajoNoApilableTest(unittest.TestCase):
    """2.0.11: con ocupación baja y un paquete no apilable, P3L (que no conoce «no apilable») ponía algo encima, el
    acomodo bajo se rechazaba y quedaba el de puntos extremos, que llena desde la cabina hasta el techo (video de
    Monterrey: Hino al 20 % con la carga a 220 cm en la mitad de la caja)."""

    def test_reserva_la_columna_y_queda_bajo(self):
        # dos vidrios no apilables en la 4.a entrega y una mezcla de ferretería en 10 entregas (20 % de una Hino)
        paquetes = [{"id": f"V{j}", "node": 4, "dims_cm": [120, 80, 6], "weight_kg": 22, "fragile": True,
                     "stackable": False, "keep_upright": True} for j in range(2)]
        mezcla = [[32, 32, 38]] * 3 + [[40, 30, 20]] * 4 + [[50, 50, 30]] * 2 + [[60, 40, 15]] * 3
        paquetes += [{"id": f"C{i}-{k}", "node": i, "dims_cm": d, "weight_kg": 10}
                     for i in range(1, 11) for k, d in enumerate(mezcla)]
        req = {"vehicle": {"cargo_cm": [600, 240, 220], "max_weight_kg": 7000}, "packages": paquetes,
               "matrix_m": [[0.0] * 11 for _ in range(11)]}
        source = er._normalized_source(req, 1)
        idx = er._items_by_customer(source)
        er.reiniciar_h4()
        rep = er._pack_route(source, list(range(1, 11)), 0, idx, "all-constraints", {})
        self.assertEqual(rep["status"], "heuristic-feasible")
        self.assertTrue(rep["packer"].endswith("-bajo"), rep["packer"])
        self.assertLessEqual(max(p["zCm"] + p["heightCm"] for p in rep["placements"]), 76)    # 2.0.10: 113
        self.assertIsNone(er._verificar(rep["placements"], [600, 240, 220], "all-constraints"))
        vidrio = [p for p in rep["placements"] if p["lengthCm"] * p["widthCm"] == 120 * 80]
        self.assertEqual([p["heightCm"] for p in vidrio], [6, 6])     # vuelve a su altura real


if __name__ == "__main__":
    unittest.main()
