"""Registro de documentos, bitácora y avisos de Comercial Planner 2.0.

Aplica `esquema_auditoria.sql` sobre la misma base local:
- folios CLASE-DDMMAA-NNNNN: día de emisión y consecutivo continuo por clase (OPE, IMP, OPT, A, HC, HD, ARC, CFG, ED);
- documentos que no se editan ni se borran: sólo cambia su estado (vigente, reemplazado, cancelado);
- bitácora de sólo agregar con cadena de huellas SHA-256;
- avisos, asignaciones de operario por ruta y archivos con su huella.
Cada acción queda a nombre del usuario que inició sesión (acceso.py).

Migración: bases creadas antes de esta versión tenían otros CHECK en users (sin «implementador») y documents (sin ED);
SQLite no cambia un CHECK con ALTER, así que esas dos tablas se reconstruyen conservando sus filas.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .store import RevisionConflict

SCHEMA = Path(__file__).resolve().parent / "esquema_auditoria.sql"
CLASES = ("OPE", "IMP", "OPT", "A", "HC", "HD", "ARC", "CFG", "ED")
ESTADOS = ("vigente", "reemplazado", "cancelado")
SEVERIDADES = ("info", "ok", "aviso", "alerta")
GENESIS = "0" * 64


def _ahora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def migrar(db_path: Path) -> list[str]:
    """Aplica el esquema y reconstruye las tablas cuyo CHECK cambió. Devuelve lo que hizo."""
    hecho = []
    sql = SCHEMA.read_text(encoding="utf-8")
    con = sqlite3.connect(db_path, isolation_level=None)
    try:
        con.executescript(sql)
        actual = {r[0]: r[1] or "" for r in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
        cambios = [(t, marca) for t, marca in (("users", "'implementador'"), ("documents", "'ED'")) if marca not in actual.get(t, "")]
        if cambios:
            con.execute("PRAGMA foreign_keys=OFF")
            con.execute("BEGIN")
            for v in ("v_documentos", "v_actividad"):
                con.execute(f"DROP VIEW IF EXISTS {v}")
            for tabla, _ in cambios:
                crear = re.search(rf"CREATE TABLE IF NOT EXISTS {tabla} \((.*?)\n\);", sql, re.S).group(1)
                con.execute(f"CREATE TABLE {tabla}_nuevo ({crear}\n)")
                viejas = [r[1] for r in con.execute(f"PRAGMA table_info({tabla})")]
                nuevas = [r[1] for r in con.execute(f"PRAGMA table_info({tabla}_nuevo)")]
                comunes = ", ".join(c for c in viejas if c in nuevas)
                con.execute(f"INSERT INTO {tabla}_nuevo ({comunes}) SELECT {comunes} FROM {tabla}")
                con.execute(f"DROP TABLE {tabla}")
                con.execute(f"ALTER TABLE {tabla}_nuevo RENAME TO {tabla}")
                hecho.append(f"tabla {tabla} reconstruida")
            con.execute("COMMIT")
            con.execute("PRAGMA foreign_keys=ON")
            con.executescript(sql)            # índices, disparadores y vistas
        # columnas agregadas después (bases que ya tenían users con el CHECK nuevo pero sin estas columnas)
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        for c, d in (("email", "TEXT NOT NULL DEFAULT ''"), ("must_change", "INTEGER NOT NULL DEFAULT 0"), ("reset_hash", "TEXT"), ("reset_expires", "TEXT")):
            if c not in cols:
                con.execute(f"ALTER TABLE users ADD COLUMN {c} {d}")
                hecho.append(f"users.{c}")
        # la v1 de 2.0 creaba un usuario local sin contraseña utilizable: se desactiva (los registros conservan su autor)
        con.execute("UPDATE users SET active=0 WHERE username='admin' AND display_name='Administración' AND must_change=0 "
                    "AND NOT EXISTS (SELECT 1 FROM login_attempts WHERE username='admin' AND ok=1)")
    finally:
        con.close()
    return hecho


def siguiente_folio(con: sqlite3.Connection, prefijo: str) -> str:
    """Folio PREFIJO-DDMMAA-NNNNN (2.0.9): DDMMAA es el día de emisión y NNNNN un consecutivo de la clase que no se
    reinicia con el día (antes la serie era diaria y cada día volvía a 00001). Continúa desde el mayor número ya
    emitido de la clase, así que una base anterior sigue sin repetir folios."""
    dia = datetime.now().strftime("%d%m%y")
    n = con.execute("SELECT COALESCE(MAX(next_number), 0) + 1 FROM folio_series WHERE prefix=?", (prefijo,)).fetchone()[0]
    con.execute("INSERT INTO folio_series(prefix, day, next_number) VALUES (?, ?, ?) ON CONFLICT(prefix, day) "
                "DO UPDATE SET next_number = excluded.next_number", (prefijo, dia, n))
    return f"{prefijo}-{dia}-{n:05d}"


class Registro:
    def __init__(self, store, archivos_dir: Path):
        self.store = store
        self.archivos_dir = archivos_dir
        self.migracion = migrar(store.path)

    # --- folios y documentos -------------------------------------------------------------------------------------
    @staticmethod
    def folio(con: sqlite3.Connection, clase: str) -> str:
        return siguiente_folio(con, clase)

    def crear_documento(self, payload: dict[str, Any], uid: int) -> dict[str, Any]:
        with self.store._lock, self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return self._insertar_documento(con, payload, uid)

    def _insertar_documento(self, con, payload, uid):
        clase = str(payload.get("type", "")).upper()
        if clase not in CLASES:
            raise ValueError(f"Clase de documento inválida: {clase}")
        parent = payload.get("parent") or None
        summary = payload.get("summary") or {}
        if not isinstance(summary, dict):
            raise ValueError("summary debe ser un objeto")
        if parent and con.execute("SELECT 1 FROM documents WHERE folio=?", (parent,)).fetchone() is None:
            raise ValueError(f"No existe el documento padre {parent}")
        folio = self.folio(con, clase)
        contenido = json.dumps(summary, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        con.execute("INSERT INTO documents(folio, doc_type, parent_folio, instance_id, run_id, route_no, title, status,"
                    " summary_json, content_sha256, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (folio, clase, parent, payload.get("instance_id"), payload.get("run_id"), payload.get("route_no"),
                     str(payload.get("title", ""))[:200], "vigente", contenido,
                     hashlib.sha256(contenido.encode()).hexdigest(), uid, _ahora()))
        for anterior in payload.get("replaces") or []:
            con.execute("UPDATE documents SET status='reemplazado' WHERE folio=? AND status='vigente'", (anterior,))
        return self._doc(con.execute("SELECT * FROM documents WHERE folio=?", (folio,)).fetchone())

    def guardar_optimizacion(self, payload, uid):
        """Confirma el resultado y su folio en una sola transacción."""
        instance_id = payload.get("instance_id")
        opt = payload["opt"]
        if not isinstance(opt, dict):
            raise ValueError("El documento OPT debe ser un objeto")
        with self.store._lock, self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            self.store.check_revision(con, instance_id, payload.get("revision"))
            parent = opt.get("parent")
            if not con.execute("SELECT 1 FROM documents WHERE folio=? AND doc_type='OPE' AND instance_id=?",
                               (parent, instance_id)).fetchone():
                raise ValueError("El folio OPE debe corresponder a la operación")
            previous = con.execute("SELECT folio FROM documents WHERE parent_folio=? AND doc_type='OPT' AND status='vigente' ORDER BY id",
                                   (parent,)).fetchall()
            folios = [row[0] for row in previous]
            if (folios[-1] if folios else None) != opt.get("previous"):
                raise RevisionConflict("Cambió la optimización vigente. Actualice la operación y revise la nueva corrida.")
            run = self.store.insert_run(con, payload)
            doc = self._insertar_documento(con, {"type": "OPT", "parent": parent, "instance_id": instance_id,
                                                 "run_id": run["id"], "title": opt.get("title", ""),
                                                 "summary": opt.get("summary"), "replaces": folios}, uid)
        self.store.export_run(run)
        return {"id": run["id"], "document": doc}

    def mover_pendientes(self, instance_id, payload, uid):
        ids = payload.get("guide_ids")
        if not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("Indique las guías pendientes de mover")
        with self.store._lock, self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            self.store.check_revision(con, instance_id, payload.get("revision"))
            existentes = {r[0] for r in con.execute("SELECT id FROM guides WHERE instance_id=?", (instance_id,))}
            if not set(ids) < existentes:
                raise ValueError("Seleccione una parte de las guías de la operación")
            origen = con.execute("SELECT * FROM instances WHERE id=?", (instance_id,)).fetchone()
            nombre = origen["name"] + " · pendientes"
            nueva = con.execute("INSERT INTO instances(name,depot_lat,depot_lng,depot_name,depot_address) VALUES(?,?,?,?,?)",
                                (nombre, origen["depot_lat"], origen["depot_lng"], origen["depot_name"], origen["depot_address"])).lastrowid
            con.executemany("UPDATE guides SET instance_id=? WHERE id=? AND instance_id=?", ((nueva, i, instance_id) for i in ids))
            con.execute("UPDATE instances SET revision=revision+1 WHERE id=?", (instance_id,))
            con.execute("UPDATE planning_state SET active_run_id=NULL WHERE active_instance_id=?", (instance_id,))
            padre = con.execute("SELECT folio FROM documents WHERE instance_id=? AND doc_type='OPE' ORDER BY id LIMIT 1", (instance_id,)).fetchone()
            return self._insertar_documento(con, {"type": "OPE", "title": nombre, "instance_id": nueva,
                                                  "summary": {"guias": len(ids), "origen": padre[0] if padre else None}}, uid)

    def cambiar_estado(self, folio: str, estado: str) -> dict[str, Any]:
        if estado not in ESTADOS:
            raise ValueError("Estado inválido")
        with self.store._lock, self.store.connect() as con:
            if con.execute("UPDATE documents SET status=? WHERE folio=?", (estado, folio)).rowcount == 0:
                raise KeyError(f"No existe el folio {folio}")
        return self.documento(folio)

    def documento(self, folio: str) -> dict[str, Any]:
        with self.store.connect() as con:
            row = con.execute("SELECT * FROM documents WHERE folio=?", (folio,)).fetchone()
        if row is None:
            raise KeyError(f"No existe el folio {folio}")
        return self._doc(row)

    @staticmethod
    def _doc(row) -> dict[str, Any]:
        return {"folio": row["folio"], "type": row["doc_type"], "parent": row["parent_folio"], "title": row["title"],
                "status": row["status"], "summary": json.loads(row["summary_json"] or "{}"), "user": row["created_by"],
                "ts": row["created_at"], "instance_id": row["instance_id"], "run_id": row["run_id"], "route": row["route_no"]}

    # --- bitácora con cadena de huellas ------------------------------------------------------------------------------
    def auditar(self, uid: int | None, action: str, entity: str, entity_id: Any = None, folio: str | None = None, detail: Any = "") -> None:
        with self.store._lock, self.store.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            prev = con.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            prev = prev[0] if prev else GENESIS
            ts = _ahora()
            det = json.dumps(detail if isinstance(detail, dict) else {"detalle": str(detail)}, ensure_ascii=False,
                             sort_keys=True, separators=(",", ":"))
            campos = [prev, ts, "" if uid is None else str(uid), str(action)[:60], str(entity)[:60],
                      "" if entity_id is None else str(entity_id), folio or "", det]
            h = hashlib.sha256("|".join(campos).encode()).hexdigest()
            con.execute("INSERT INTO audit_log(ts, user_id, action, entity, entity_id, folio, detail_json, prev_hash, hash)"
                        " VALUES (?,?,?,?,?,?,?,?,?)", (ts, uid, campos[3], campos[4], campos[5] or None, folio, det, prev, h))

    def verificar_bitacora(self) -> dict[str, Any]:
        with self.store.connect() as con:
            con.execute("BEGIN")
            rows = con.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
            seq = con.execute("SELECT seq FROM sqlite_sequence WHERE name='audit_log'").fetchone()
        prev = GENESIS
        for esperado, r in enumerate(rows, 1):
            campos = [r["prev_hash"], r["ts"], "" if r["user_id"] is None else str(r["user_id"]), r["action"], r["entity"],
                      r["entity_id"] or "", r["folio"] or "", r["detail_json"]]
            if r["id"] != esperado or r["prev_hash"] != prev or hashlib.sha256("|".join(campos).encode()).hexdigest() != r["hash"]:
                return {"integra": False, "fila": r["id"], "filas": len(rows)}
            prev = r["hash"]
        if seq and seq[0] != len(rows):
            return {"integra": False, "fila": len(rows) + 1, "filas": len(rows)}
        return {"integra": True, "filas": len(rows), "ultimo_hash": prev}

    # --- avisos, asignaciones y archivos -----------------------------------------------------------------------------
    def aviso(self, payload: dict[str, Any]) -> None:
        sev = payload.get("sev", "info")
        if sev not in SEVERIDADES:
            raise ValueError("Severidad inválida")
        with self.store._lock, self.store.connect() as con:
            con.execute("INSERT INTO notifications(ts, channel, severity, title, body, folio, route_no) VALUES (?,?,?,?,?,?,?)",
                        (_ahora(), "ruta" if payload.get("ch") == "ruta" else "app", sev, str(payload.get("title", ""))[:200],
                         str(payload.get("body", ""))[:1000], payload.get("folio") or None, payload.get("route")))

    def marcar_leidos(self, uid: int) -> None:
        with self.store._lock, self.store.connect() as con:
            con.execute("INSERT OR IGNORE INTO notification_reads(notification_id, user_id) SELECT id, ? FROM notifications", (uid,))

    def asignar(self, payload: dict[str, Any], uid: int) -> None:
        folio, run_id = payload.get("folio"), payload.get("run_id")
        with self.store._lock, self.store.connect() as con:
            for r in payload.get("routes") or []:
                con.execute("INSERT INTO route_assignments(folio, run_id, route_no, vehicle_id, operator_id, assigned_by) "
                            "VALUES (?,?,?,?,?,?)", (folio, run_id, int(r["route_no"]), r.get("vehicle_id"), r.get("operator_id"), uid))

    def guardar_archivo(self, payload: dict[str, Any], uid: int) -> dict[str, Any]:
        """ARC: copia íntegra de un archivo (CSV importado u hoja impresa) con su huella. El nombre lleva el folio."""
        kind = payload.get("kind", "adjunto")
        nombre = Path(str(payload.get("filename") or "archivo.txt")).name[:120]
        contenido = str(payload.get("content") or "").encode("utf-8")
        if len(contenido) > 4 * 1024 * 1024:
            raise ValueError("Archivo demasiado grande")
        doc = self.crear_documento({"type": "ARC", "parent": payload.get("linked"), "title": nombre,
                                    "summary": {"bytes": len(contenido), "tipo": kind}}, uid)
        self.archivos_dir.mkdir(parents=True, exist_ok=True)
        destino = self.archivos_dir / f"{doc['folio']}_{nombre}"
        destino.write_bytes(contenido)
        mime = "text/csv" if nombre.lower().endswith(".csv") else "text/html" if nombre.lower().endswith(".html") else "text/plain"
        with self.store._lock, self.store.connect() as con:
            con.execute("INSERT INTO files(folio, linked_folio, kind, filename, mime, size_bytes, sha256, stored_path, created_by)"
                        " VALUES (?,?,?,?,?,?,?,?,?)", (doc["folio"], payload.get("linked"), kind, destino.name, mime,
                                                        len(contenido), hashlib.sha256(contenido).hexdigest(), destino.name, uid))
        return doc

    def leer_archivo(self, folio: str) -> tuple[str, bytes]:
        with self.store.connect() as con:
            row = con.execute("SELECT filename, stored_path FROM files WHERE folio=?", (folio,)).fetchone()
        if row is None:
            raise KeyError(f"No existe el archivo {folio}")
        return row["filename"], (self.archivos_dir / row["stored_path"]).read_bytes()

    # --- vista completa para el Planner -------------------------------------------------------------------------------
    def snapshot(self, uid: int) -> dict[str, Any]:
        with self.store.connect() as con:
            docs = [self._doc(r) for r in con.execute("SELECT * FROM documents ORDER BY id")]
            # 2.0.5: «Nombre (usuario)» de quien creó cada documento, archivo o registro
            nombres = {r["id"]: f'{r["display_name"]} ({r["username"]})' if r["username"] else r["display_name"]
                       for r in con.execute("SELECT id, display_name, username FROM users")}
            audit = [{"ts": r["ts"], "user": r["user_id"], "user_name": nombres.get(r["user_id"], "—"), "action": r["action"],
                      "entity": r["entity"], "folio": r["folio"],
                      "detail": (json.loads(r["detail_json"]) or {}).get("detalle", r["detail_json"])}
                     for r in con.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 2000")]
            leidas = {r[0] for r in con.execute("SELECT notification_id FROM notification_reads WHERE user_id=?", (uid,))}
            notes = [{"id": r["id"], "ts": r["ts"], "ch": r["channel"], "sev": r["severity"], "title": r["title"],
                      "body": r["body"], "folio": r["folio"], "route": r["route_no"], "nuevo": r["id"] not in leidas}
                     for r in con.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 400")]
            files = [{"folio": r["folio"], "kind": r["kind"], "name": r["filename"], "size": r["size_bytes"],
                      "linked": r["linked_folio"], "user": r["created_by"], "ts": r["created_at"], "sha": r["sha256"]}
                     for r in con.execute("SELECT * FROM files ORDER BY id")]
            asign = [{"folio": r["folio"], "run_id": r["run_id"], "route_no": r["route_no"], "vehicle_id": r["vehicle_id"],
                      "operator_id": r["operator_id"]} for r in con.execute("SELECT * FROM route_assignments ORDER BY id")]
        for d in docs:
            d["user_name"] = nombres.get(d["user"], "—")
        for f in files:
            f["user_name"] = nombres.get(f["user"], "—")
        return {"docs": docs, "audit": audit, "notes": notes, "files": files, "assignments": asign}
