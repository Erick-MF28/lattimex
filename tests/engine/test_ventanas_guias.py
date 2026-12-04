"""Ventana de entrega en las guías (edición de implementación, 23-nov-2026): validación, guardado y migración."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lattimex.store import LocalStore

G = dict(lat=20.59, lng=-100.39, length_cm=40, width_cm=30, height_cm=20, weight_kg=5)
INST = dict(name="Prueba", depot_lat=20.58, depot_lng=-100.38)


class VentanasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = LocalStore(Path(self.tmp.name) / "lattimex.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_formatos_validos(self):
        v = LocalStore.validate_time_window
        self.assertEqual(v({"tw_start": "09:00", "tw_end": "13:30"}, 1), {"tw_start_min": 540, "tw_end_min": 810, "service_min": None})
        self.assertEqual(v({"tw_start": 480, "tw_end": "600", "service_min": 7.5}, 1), {"tw_start_min": 480, "tw_end_min": 600, "service_min": 7.5})
        self.assertEqual(v({}, 1), {"tw_start_min": None, "tw_end_min": None, "service_min": None})

    def test_rechazos(self):
        v = LocalStore.validate_time_window
        for bad in ({"tw_start": "09:00"}, {"tw_end": "10:00"}, {"tw_start": "13:00", "tw_end": "09:00"},
                    {"tw_start": "9h", "tw_end": "10:00"}, {"tw_start": "23:00", "tw_end": "25:00"},
                    {"tw_start": "08:00", "tw_end": "08:00"}, {"service_min": 600}):
            with self.assertRaises(ValueError, msg=bad):
                v(bad, 3)

    def test_se_guarda_y_se_edita(self):
        inst = self.store.create_instance(dict(INST, guides=[dict(G, tracking_code="G-1", tw_start="09:00", tw_end="12:00", service_min=5),
                                                              dict(G, tracking_code="G-2")]))
        g1, g2 = inst["guides"]
        self.assertEqual((g1["tw_start_min"], g1["tw_end_min"], g1["service_min"]), (540, 720, 5))
        self.assertEqual((g2["tw_start_min"], g2["tw_end_min"]), (None, None))
        upd = self.store.update_instance(inst["id"], dict(INST, revision=inst["revision"], guides=[dict(G, id=g1["id"], tracking_code="G-1"),
                                                                         dict(G, id=g2["id"], tracking_code="G-2", tw_start="14:00", tw_end="18:00"),
                                                                         dict(G, tracking_code="G-3", tw_start="07:30", tw_end="08:15")]))
        got = {g["tracking_code"]: (g["tw_start_min"], g["tw_end_min"]) for g in upd["guides"]}
        self.assertEqual(got, {"G-1": (None, None), "G-2": (840, 1080), "G-3": (450, 495)})

    def test_migra_base_anterior(self):
        """Una base creada antes de las ventanas gana las columnas sin perder guías."""
        path = Path(self.tmp.name) / "vieja.sqlite3"
        con = sqlite3.connect(path)
        con.executescript("""CREATE TABLE instances (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, depot_lat REAL NOT NULL,
            depot_lng REAL NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE guides (id INTEGER PRIMARY KEY AUTOINCREMENT, instance_id INTEGER NOT NULL, tracking_code TEXT NOT NULL,
            recipient_name TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', lat REAL NOT NULL,
            lng REAL NOT NULL, length_cm REAL, width_cm REAL, height_cm REAL, volume_cm3 REAL NOT NULL, weight_kg REAL NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO instances(name,depot_lat,depot_lng) VALUES ('vieja',20.5,-100.4);
            INSERT INTO guides(instance_id,tracking_code,lat,lng,volume_cm3) VALUES (1,'A',20.6,-100.3,1000);""")
        con.commit(); con.close()
        store = LocalStore(path)
        g = store.get_instance(1)["guides"][0]
        self.assertEqual((g["tracking_code"], g["tw_start_min"], g["tw_end_min"], g["service_min"]), ("A", None, None, None))


if __name__ == "__main__":
    unittest.main()
