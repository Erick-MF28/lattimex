# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""`python -m lattimex vrptw`: lectura del formato de Solomon, rutas verificadas y ventanas respetadas."""
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lattimex import native, vrptw  # noqa: E402
from lattimex.engine import ventanas  # noqa: E402


def instancia_sintetica(n=40, flota=15, cap=60, semilla=7) -> str:
    rnd = random.Random(semilla)
    filas = ["  0  50  50   0     0  1000   0"]
    for i in range(1, n + 1):
        x, y = rnd.randint(0, 100), rnd.randint(0, 100)
        inicio = rnd.randint(0, 700)
        filas.append(f"{i:3d} {x:3d} {y:3d} {rnd.randint(1, 20):3d} {inicio:5d} {inicio + rnd.randint(60, 200):5d}  10")
    return "\n".join(["SINTETICA", "", "VEHICLE", "NUMBER     CAPACITY", f"  {flota}         {cap}", "", "CUSTOMER",
                      "CUST NO.  XCOORD.   YCOORD.    DEMAND   READY TIME  DUE DATE   SERVICE   TIME", "", *filas]) + "\n"


class VrptwCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        native.configure()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "sintetica.txt"
        cls.path.write_text(instancia_sintetica(), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_lectura(self):
        inst = vrptw.read_solomon(self.path)
        self.assertEqual((inst["fleet"], inst["capacity"], len(inst["nodes"])), (15, 60, 41))

    def test_rutas_factibles(self):
        inst = vrptw.read_solomon(self.path)
        res = vrptw.solve(inst, time_sec=1.0, seed=3)
        self.assertTrue(res["verified"], res["errors"])
        I = vrptw._instancia(inst)
        self.assertEqual(vrptw.verify(I, res["routes"], 41, 60, 15), [])
        if ventanas._lib() is not None:
            self.assertEqual(res["core"], ventanas.NUCLEO)

    def test_verificador_detecta_ventana_incumplida(self):
        inst = vrptw.read_solomon(self.path)
        I = vrptw._instancia(inst)
        tarde = max(range(1, 41), key=lambda c: I.e[c])
        temprano = min(range(1, 41), key=lambda c: I.l[c])
        malas = [[tarde, temprano]] + [[c] for c in range(1, 41) if c not in (tarde, temprano)]
        self.assertTrue(any("ventana" in e for e in vrptw.verify(I, malas, 41, 60, 100)))

    def test_comando(self):
        out = subprocess.run([sys.executable, "-m", "lattimex", "vrptw", str(self.path), "--time", "1"],
                             cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(out.returncode, 0, out.stderr)
        res = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertTrue(res["verified"])
        self.assertIsInstance(res["budget_exceeded"], bool)
        self.assertLessEqual(res["vehicles"], 15)


if __name__ == "__main__":
    unittest.main()
