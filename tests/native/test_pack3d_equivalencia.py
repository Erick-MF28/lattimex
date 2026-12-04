# -*- coding: utf-8 -*-
"""Equivalencia empacador Python vs C++ (lattimex_pack3d). Corre donde exista el .so
(Linux, Windows o macOS tras `python -m lattimex build`). Genera rutas aleatorias deterministas de distintos tamanos y variantes,
empaca con ambos y compara colocaciones exactamente. Sale 1 si hay diferencias."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
from lattimex import native
native.configure()
import loading3d
from loading3d import ExtremePoint3D, LoadingOptions




def lcg(s):
    while True:
        s = (1103515245 * s + 12345) % 2147483648
        yield s


VARIANTES = {
    "loading-only": dict(support_ratio=0.0, enforce_unload_order=False, enforce_fragility=False),
    "no-lifo": dict(support_ratio=0.75, enforce_unload_order=False, enforce_fragility=True),
    "all-constraints": dict(support_ratio=0.75, enforce_unload_order=True, enforce_fragility=True),
}


def ruta(seed, n_items, n_clientes):
    g = lcg(seed)
    cargo = [300 + next(g) % 3 * 50, 160 + next(g) % 3 * 20, 160 + next(g) % 3 * 20]
    if next(g) % 4 == 0:
        cargo = [400.0, 200.0, 200.0]
    items = []
    for i in range(n_items):
        c = 1 + next(g) % n_clientes
        d = [20 + next(g) % 60, 20 + next(g) % 50, 15 + next(g) % 45]
        if next(g) % 5 == 0:
            d = [float(v) + 0.5 for v in d]     # decimales: prueba el redondeo de claves
        items.append({"guideId": f"G{i}", "clientIndex": c, "dimensionsCm": d,
                      "weightKg": 1 + next(g) % 20, "fragile": next(g) % 6 == 0,
                      "stackable": next(g) % 9 != 0, "keepUpright": next(g) % 7 == 0})
    return {"vehicle": {"id": f"V{seed}", "cargoDimensions": cargo, "maxWeightKg": 5000},
            "deliveryOrder": list(range(1, n_clientes + 1)), "items": items}


def firma(rep):
    return (rep["status"], rep.get("restartsAttempted"),
            [(p["guideId"], p["x"], p["y"], p["z"], p["lengthCm"], p["widthCm"], p["heightCm"], p["orientation"])
             for p in rep["placements"]],
            sorted(u["guideId"] for u in rep.get("unplacedItems") or []))


class Equivalencia(unittest.TestCase):
    def test_colocaciones(self):
        self.assertIsNotNone(loading3d._NATIVE, "El empacador nativo debe estar disponible para comparar")
        for variante, (nombre, opciones) in enumerate(VARIANTES.items()):
            for n, clientes in ((6, 3), (12, 5), (25, 8), (45, 12), (70, 20), (110, 30)):
                reinicios = 16 if n <= 25 else (8 if n <= 70 else 4)
                for i in range(4):
                    semilla = 1000 * n + 17 * i + variante
                    with self.subTest(variante=nombre, paquetes=n, semilla=semilla):
                        req = ruta(semilla, n, clientes)
                        py = ExtremePoint3D(LoadingOptions(max_restarts=reinicios, **opciones))
                        py.forzar_python = True
                        cc = ExtremePoint3D(LoadingOptions(max_restarts=reinicios, **opciones))
                        self.assertEqual(firma(py.evaluate(req)), firma(cc.evaluate(req)))


if __name__ == "__main__":
    unittest.main()
