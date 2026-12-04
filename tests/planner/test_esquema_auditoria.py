"""El esquema de auditoría se aplica sobre la base actual sin romperla y cumple sus garantías."""
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path

import unittest

from lattimex.store import LocalStore as Store
from lattimex.registro import migrar, siguiente_folio

def _user(con, name="ana"):
    return con.execute("INSERT INTO users(username,display_name,role,password_hash,password_salt) VALUES (?,?,?,?,?)",
                       (name, name.title(), "planeacion", "x", "y")).lastrowid


def _audit(con, uid, action, prev):
    row = dict(ts="2026-11-22T10:00:00Z", user_id=uid, action=action, entity="run", entity_id="1", folio="OPT-221126-00001", detail_json="{}")
    h = hashlib.sha256((prev + "|" + json.dumps(row, sort_keys=True)).encode()).hexdigest()
    con.execute("INSERT INTO audit_log(ts,user_id,action,entity,entity_id,folio,detail_json,prev_hash,hash) VALUES (?,?,?,?,?,?,?,?,?)",
                (row["ts"], uid, action, "run", "1", row["folio"], "{}", prev, h))
    return h


class EsquemaAuditoria(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        store = Store(Path(tmp.name) / "lattimex.sqlite3")
        self.con = store.connect()
        self.addCleanup(self.con.close)
        self.before = {r[0] for r in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        migrar(store.path)

    def test_es_aditivo(self):
        con, before = self.con, self.before
        after = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert before <= after
        assert {"users", "sessions", "audit_log", "documents", "files", "notifications", "route_assignments"} <= after


    def test_bitacora_solo_agregar(self):
        con = self.con
        uid = _user(con)
        h1 = _audit(con, uid, "login", "0" * 64)
        _audit(con, uid, "optimizar", h1)
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE audit_log SET action='borrar' WHERE id=1")
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("DELETE FROM audit_log")
        assert con.execute("SELECT count(*) FROM v_actividad WHERE username='ana'").fetchone()[0] == 2


    def test_documentos_inmutables_y_flujo(self):
        con = self.con
        uid = _user(con)
        con.execute("INSERT INTO documents(folio,doc_type,created_by) VALUES ('OPE-221126-00001','OPE',?)", (uid,))
        con.execute("INSERT INTO documents(folio,doc_type,parent_folio,created_by) VALUES ('OPT-221126-00001','OPT','OPE-221126-00001',?)", (uid,))
        con.execute("UPDATE documents SET status='reemplazado' WHERE folio='OPT-221126-00001'")   # permitido
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE documents SET summary_json='{\"km\":1}' WHERE folio='OPT-221126-00001'")
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("DELETE FROM documents WHERE folio='OPT-221126-00001'")
        rows = con.execute("SELECT folio,creado_por FROM v_documentos WHERE parent_folio='OPE-221126-00001'").fetchall()
        self.assertEqual([tuple(row) for row in rows], [("OPT-221126-00001", "ana")])


    def test_consecutivo_por_clase_y_asignacion_A(self):
        """Folios CLASE-DDMMAA-NNNNN (consecutivo continuo por clase) y asignación con clase A (antes ASG)."""
        con = self.con
        uid = _user(con)
        con.execute("INSERT INTO folio_series(prefix,day,next_number) VALUES ('A','221126',1)")
        self.assertTrue(siguiente_folio(con, "A").endswith("-00002"))
        con.execute("INSERT INTO documents(folio,doc_type,created_by) VALUES ('OPE-221126-00001','OPE',?)", (uid,))
        con.execute("INSERT INTO documents(folio,doc_type,parent_folio,created_by) VALUES ('OPT-221126-00001','OPT','OPE-221126-00001',?)", (uid,))
        con.execute("INSERT INTO documents(folio,doc_type,parent_folio,created_by) VALUES ('A-221126-00001','A','OPT-221126-00001',?)", (uid,))
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("INSERT INTO documents(folio,doc_type,created_by) VALUES ('ASG-2026-000001','ASG',?)", (uid,))


    def test_una_ope_varias_opt_y_una_opt_varias_a(self):
        """Una operación admite varias corridas (otros parámetros) y una corrida varias asignaciones; se navegan por parent_folio."""
        con = self.con
        uid = _user(con)
        ins = "INSERT INTO documents(folio,doc_type,parent_folio,created_by) VALUES (?,?,?,?)"
        con.execute(ins, ("OPE-221126-00001", "OPE", None, uid))
        for f in ("OPT-221126-00001", "OPT-221126-00002"):
            con.execute(ins, (f, "OPT", "OPE-221126-00001", uid))
        for f in ("A-221126-00001", "A-221126-00002"):
            con.execute(ins, (f, "A", "OPT-221126-00002", uid))
        con.execute("UPDATE documents SET status='reemplazado' WHERE folio IN ('OPT-221126-00001','A-221126-00001')")
        hijos = lambda p, t: [r[0] for r in con.execute("SELECT folio FROM documents WHERE parent_folio=? AND doc_type=? ORDER BY folio", (p, t))]
        assert hijos("OPE-221126-00001", "OPT") == ["OPT-221126-00001", "OPT-221126-00002"]
        assert hijos("OPT-221126-00002", "A") == ["A-221126-00001", "A-221126-00002"]
        vigentes = con.execute("SELECT folio FROM documents WHERE parent_folio='OPE-221126-00001' AND status='vigente'").fetchall()
        self.assertEqual([r[0] for r in vigentes], ["OPT-221126-00002"])
