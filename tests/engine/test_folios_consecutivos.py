"""2.0.9: el consecutivo de los folios no se reinicia con el día. Un equipo con folios de días anteriores (serie
diaria de la 2.0.x) sigue desde el mayor número emitido de cada clase y nunca repite un folio."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lattimex.store import LocalStore
from lattimex.registro import Registro, siguiente_folio
from lattimex.acceso import Acceso


class FoliosConsecutivosTest(unittest.TestCase):
    def test_sigue_tras_cambiar_de_dia(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = Path(d) / "lattimex.sqlite3"
            store = LocalStore(db)
            Registro(store, Path(d) / "archivos")
            con = sqlite3.connect(db)
            # como quedó la base del autor: un OPE y 120 guías el 25-nov, otra vez 00001 y 120 guías el 26-nov
            con.executemany("INSERT INTO folio_series(prefix, day, next_number) VALUES (?,?,?)",
                            [("OPE", "251126", 1), ("OPE", "261126", 1), ("G-QRO", "251126", 120), ("G-QRO", "261126", 120),
                             ("OPT", "251126", 2), ("OPT", "261126", 3)])
            con.commit()
            ope = siguiente_folio(con, "OPE")
            self.assertTrue(ope.endswith("-00002"), ope)
            self.assertTrue(siguiente_folio(con, "OPE").endswith("-00003"))
            self.assertTrue(siguiente_folio(con, "G-QRO").endswith("-00121"))
            self.assertTrue(siguiente_folio(con, "OPT").endswith("-00004"))
            self.assertTrue(siguiente_folio(con, "HC").endswith("-00001"))    # clase nueva: empieza en 1
            con.close()

    def test_documentos_y_guias_sin_reinicio(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = Path(d) / "lattimex.sqlite3"
            store = LocalStore(db)
            reg = Registro(store, Path(d) / "archivos")
            uid = Acceso(store).crear("implementador", "Implementador", "implementador", "clave-larga-2026")["id"]
            con = sqlite3.connect(db)
            con.execute("INSERT INTO folio_series(prefix, day, next_number) VALUES ('OPE','010101',7)")
            con.commit(); con.close()
            a = reg.crear_documento({"type": "OPE", "title": "a"}, uid)["folio"]
            b = reg.crear_documento({"type": "OPE", "title": "b"}, uid)["folio"]
            self.assertEqual((a[-5:], b[-5:]), ("00008", "00009"))
            with store.connect() as c2:
                g1, g2 = store._folio_guia(c2), store._folio_guia(c2)
            self.assertEqual((g1[-5:], g2[-5:]), ("00001", "00002"))
            self.assertTrue(g1.startswith("G-QRO-"))


if __name__ == "__main__":
    unittest.main()
