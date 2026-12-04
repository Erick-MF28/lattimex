"""Una base de la primera 2.0 (users sin «implementador», documents sin ED, usuario local sin contraseña) se migra
sin perder documentos ni bitácora, con los disparadores de inmutabilidad intactos."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from lattimex.store import LocalStore
from lattimex.registro import Registro, SCHEMA
from lattimex.acceso import Acceso


class MigracionTest(unittest.TestCase):
    def test_migra_base_anterior(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = Path(d) / "lattimex.sqlite3"
            store = LocalStore(db)
            viejo = SCHEMA.read_text(encoding="utf-8").replace("'implementador', ", "").replace(",'ED'", "")
            viejo = viejo.replace(",\n    email         TEXT NOT NULL DEFAULT '',     -- opcional: recuperar la contraseña por correo\n    must_change   INTEGER NOT NULL DEFAULT 0,   -- 1: debe cambiar la contraseña al entrar\n    reset_hash    TEXT,                         -- SHA-256 del código de recuperación vigente\n    reset_expires TEXT", "")
            con = sqlite3.connect(db)
            con.executescript(viejo)
            con.execute("INSERT INTO users(username, display_name, role, password_hash, password_salt) VALUES ('admin','Administración','admin','x','y')")
            con.execute("INSERT INTO documents(folio, doc_type, title, created_by) VALUES ('OPE-231126-00001','OPE','vieja',1)")
            con.commit(); con.close()
            reg = Registro(store, Path(d) / "archivos")
            self.assertIn("tabla users reconstruida", reg.migracion)
            self.assertIn("tabla documents reconstruida", reg.migracion)
            self.assertEqual(reg.documento("OPE-231126-00001")["title"], "vieja")
            ed = reg.crear_documento({"type": "ED", "parent": "OPE-231126-00001", "title": "edición"}, 1)
            self.assertTrue(ed["folio"].startswith("ED-"))
            imp = Acceso(store).crear("implementador", "Implementador", "implementador", "clave-larga-2026")
            self.assertEqual(imp["role"], "implementador")
            con = sqlite3.connect(db)
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute("DELETE FROM documents WHERE folio='OPE-231126-00001'")
            activo = con.execute("SELECT active FROM users WHERE username='admin'").fetchone()[0]
            con.close()
            self.assertEqual(activo, 0)      # el usuario local sin contraseña de la primera 2.0 queda inactivo


if __name__ == "__main__":
    unittest.main()
