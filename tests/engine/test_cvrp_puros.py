# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""Cada núcleo CVRP se puede correr por separado (docs/ALGORITMOS.md): rutas verificadas y el núcleo pedido."""
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lattimex import cvrp, native  # noqa: E402


def instancia(n=30, semilla=3) -> str:
    r = random.Random(semilla)
    filas = ["NAME : puros-n30", "TYPE : CVRP", f"DIMENSION : {n}", "EDGE_WEIGHT_TYPE : EUC_2D", "CAPACITY : 100",
             "NODE_COORD_SECTION", *(f"{i} {r.randint(0, 100)} {r.randint(0, 100)}" for i in range(1, n + 1)),
             "DEMAND_SECTION", "1 0", *(f"{i} {r.randint(5, 25)}" for i in range(2, n + 1)),
             "DEPOT_SECTION", "1", "-1", "EOF"]
    return "\n".join(filas) + "\n"


class NucleosPuros(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        native.configure()
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / "puros.vrp"
        path.write_text(instancia(), encoding="utf-8")
        cls.inst = cvrp.read_cvrplib(path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_cada_nucleo(self):
        esperado = {"senda5": "s5", "senda3": "s3", "senda2": None, "senda": None}
        for router, core in esperado.items():
            with self.subTest(router=router):
                res = cvrp.solve(self.inst, time_sec=0.5, seed=1, router=router, puro=True)
                self.assertTrue(res["verified"])
                self.assertEqual(sorted(c for r in res["routes"] for c in r), sorted(self.inst.customers))
                if core:
                    self.assertEqual(res["core"], core)

    def test_empacadores_p3l_y_h4(self):
        import h4_packer  # noqa: PLC0415
        import p3l_packer  # noqa: PLC0415
        r = random.Random(1)
        items = [{"id": f"c{i}", "dims": [r.choice([30, 40, 50]), r.choice([30, 40]), r.choice([20, 30, 40])],
                  "rank": 1 + i % 4, "fragile": i % 7 == 0} for i in range(40)]
        for empacador in (p3l_packer, h4_packer):
            with self.subTest(empacador=empacador.__name__):
                ok, pl = empacador.pack(items, [300, 180, 180], "all-constraints", time_ms=50, seed=1)
                self.assertTrue(ok)
                by = {it["id"]: it for it in items}
                self.assertIsNone(p3l_packer.verify([{**b, "rank": by[b["id"]]["rank"], "fragile": by[b["id"]]["fragile"]}
                                                     for b in pl], [300, 180, 180], "all-constraints"))

    def test_selector_sin_puro(self):
        res = cvrp.solve(self.inst, time_sec=0.5, seed=1, router="senda5")
        self.assertEqual(res["core"], "senda2")


if __name__ == "__main__":
    unittest.main()
