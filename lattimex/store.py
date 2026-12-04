# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""Base de datos local (SQLite) del Planner: flota, operarios, guías, instancias y corridas.

Todo se guarda en la computadora del usuario; nada se envía a LATTIMEX."""
from __future__ import annotations

import hashlib
import json
import secrets
import math
import logging
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

class RevisionConflict(ValueError):
    """La operación ha cambiado desde que se obtuvo su contenido."""


def text_field(payload: dict[str, Any], key: str, default: str = "") -> str:
    value = payload.get(key, default)
    return str(value).strip() if value is not None else default


DOOR_CHOICES = ("rear", "left", "right")


def doors_field(payload: dict[str, Any], key: str = "doors") -> str:
    """Puertas reales de la caja, normalizadas a 'rear[,left][,right]'.

    Acepta lista o texto separado por comas. Sin dato utilizable se asume solo
    la trasera: el plan de descarga nunca debe proponer una puerta inexistente.
    """
    value = payload.get(key)
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    if not isinstance(value, (list, tuple)):
        value = []
    chosen = {str(door).strip().lower() for door in value if str(door).strip()}
    invalid = chosen - set(DOOR_CHOICES)
    if invalid:
        raise ValueError(f"Puerta desconocida: {', '.join(sorted(invalid))}")
    return ",".join(door for door in DOOR_CHOICES if door in chosen) or "rear"


def number_field(
    payload: dict[str, Any],
    key: str,
    default: float | None = None,
    minimum: float | None = None,
) -> float | None:
    value = payload.get(key, default)
    if value in (None, ""):
        return default
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{key} debe ser numerico") from exc
    if not math.isfinite(result) or (minimum is not None and result < minimum):
        raise ValueError(f"{key} fuera de rango")
    return result


def package_flag(payload, key, default=False):
    value = payload.get(key)
    if value is None or value == "":
        return default
    token = str(value).strip().lower()
    if token in ("true", "1", "sí", "si", "s", "yes", "x"):
        return True
    if token in ("false", "0", "no", "n"):
        return False
    raise ValueError(f"{key}: indique sí o no")


class LocalStore:
    """Persistencia local; no contiene logica de ninguno de los solvers."""

    def __init__(self, path: Path):
        self.path = path
        self.results_dir = path.parent / "resultados"
        self._lock = threading.RLock()
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            brand TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            plate TEXT NOT NULL DEFAULT '',
            model_year INTEGER,
            cargo_length_cm REAL NOT NULL,
            cargo_width_cm REAL NOT NULL,
            cargo_height_cm REAL NOT NULL,
            max_volume_cm3 REAL NOT NULL,
            max_weight_kg REAL NOT NULL,
            km_per_liter REAL NOT NULL,
            doors TEXT NOT NULL DEFAULT 'rear',
            insurance_annual_mxn REAL NOT NULL DEFAULT 0,
            depreciation_monthly_mxn REAL NOT NULL DEFAULT 0,
            maintenance_per_km_mxn REAL NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS operators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            cost_per_day_mxn REAL NOT NULL DEFAULT 0,
            cost_per_hour_mxn REAL NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS instances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            depot_lat REAL NOT NULL,
            depot_lng REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'lista',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS guides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            instance_id INTEGER NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
            tracking_code TEXT NOT NULL,
            recipient_name TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            length_cm REAL,
            width_cm REAL,
            height_cm REAL,
            volume_cm3 REAL NOT NULL,
            weight_kg REAL NOT NULL DEFAULT 0,
            fragile INTEGER NOT NULL DEFAULT 0,
            stackable INTEGER NOT NULL DEFAULT 1,
            keep_upright INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '',
            tw_start_min INTEGER,
            tw_end_min INTEGER,
            service_min REAL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_guides_instance ON guides(instance_id);
        CREATE TABLE IF NOT EXISTS planning_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            instance_id INTEGER NOT NULL REFERENCES instances(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_runs_instance ON planning_runs(instance_id);
        CREATE TABLE IF NOT EXISTS planning_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active_instance_id INTEGER REFERENCES instances(id) ON DELETE SET NULL,
            active_run_id INTEGER REFERENCES planning_runs(id) ON DELETE SET NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT OR IGNORE INTO planning_state (id) VALUES (1);
        CREATE TABLE IF NOT EXISTS results_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active_run_id INTEGER REFERENCES planning_runs(id) ON DELETE SET NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT OR IGNORE INTO results_state (id) VALUES (1);
        CREATE TABLE IF NOT EXISTS route_tracking_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            state_json TEXT NOT NULL DEFAULT '{"records":[],"progress":[]}',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT OR IGNORE INTO route_tracking_state (id) VALUES (1);
        CREATE TABLE IF NOT EXISTS capture_draft (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            draft_json TEXT,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT OR IGNORE INTO capture_draft (id) VALUES (1);
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
        with self._lock, self.connect() as connection:
            connection.executescript(schema)
            instance_columns = {row[1] for row in connection.execute("PRAGMA table_info(instances)")}
            if "revision" not in instance_columns:
                connection.execute("ALTER TABLE instances ADD COLUMN revision INTEGER NOT NULL DEFAULT 1")
            if "depot_name" not in instance_columns:
                connection.execute("ALTER TABLE instances ADD COLUMN depot_name TEXT NOT NULL DEFAULT 'Centro de distribución'")
            if "depot_address" not in instance_columns:
                connection.execute("ALTER TABLE instances ADD COLUMN depot_address TEXT NOT NULL DEFAULT ''")
            # Comercial Planner 2.0 (24-nov): folio de guía G-<plaza>-DDMMAA-NNNNN con contador propio, combustible e
            # imagen por unidad, foto y datos de emergencia por operario.
            connection.execute("CREATE TABLE IF NOT EXISTS folio_series (prefix TEXT NOT NULL, day TEXT NOT NULL, "
                               "next_number INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (prefix, day))")
            for tabla, columnas in (("guides", ("folio TEXT",)),
                                    ("vehicles", ("fuel_type TEXT NOT NULL DEFAULT 'regular'", "image_file TEXT", "model_file TEXT")),
                                    ("operators", ("emergency_phone TEXT NOT NULL DEFAULT ''", "nss TEXT NOT NULL DEFAULT ''",
                                                   "blood_type TEXT NOT NULL DEFAULT ''", "photo_file TEXT"))):
                tiene = {row[1] for row in connection.execute(f"PRAGMA table_info({tabla})")}
                for col in columnas:
                    if col.split()[0] not in tiene:
                        connection.execute(f"ALTER TABLE {tabla} ADD COLUMN {col}")
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_guides_folio ON guides(folio)")
            # 2.0.2 (25-nov): catálogo de CEDIS (lo configura el implementador) y varios paquetes por guía.
            connection.execute("CREATE TABLE IF NOT EXISTS cedis (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, "
                               "address TEXT NOT NULL DEFAULT '', lat REAL NOT NULL, lng REAL NOT NULL, "
                               "active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            if "packages_json" not in {row[1] for row in connection.execute("PRAGMA table_info(guides)")}:
                connection.execute("ALTER TABLE guides ADD COLUMN packages_json TEXT")
            for (gid,) in connection.execute("SELECT id FROM guides WHERE folio IS NULL ORDER BY id").fetchall():
                connection.execute("UPDATE guides SET folio=? WHERE id=?", (self._folio_guia(connection), gid))
            operator_columns = {row[1] for row in connection.execute("PRAGMA table_info(operators)")}
            if "avatar_seed" not in operator_columns:   # caricatura del operario (Comercial Planner v2.0)
                connection.execute("ALTER TABLE operators ADD COLUMN avatar_seed INTEGER")
            guide_columns = {row[1] for row in connection.execute("PRAGMA table_info(guides)")}
            if "fragile" not in guide_columns:
                connection.execute("ALTER TABLE guides ADD COLUMN fragile INTEGER NOT NULL DEFAULT 0")
            if "stackable" not in guide_columns:
                connection.execute("ALTER TABLE guides ADD COLUMN stackable INTEGER NOT NULL DEFAULT 1")
            if "keep_upright" not in guide_columns:
                connection.execute("ALTER TABLE guides ADD COLUMN keep_upright INTEGER NOT NULL DEFAULT 0")
            # Ventana de entrega (edición de implementación, 23-nov-2026): minutos desde las 00:00 del día de la
            # operación; NULL = sin ventana. service_min NULL = el tiempo de servicio por omisión del motor.
            for column in ("tw_start_min INTEGER", "tw_end_min INTEGER", "service_min REAL"):
                if column.split()[0] not in guide_columns:
                    connection.execute(f"ALTER TABLE guides ADD COLUMN {column}")
            vehicle_columns = {row[1] for row in connection.execute("PRAGMA table_info(vehicles)")}
            if "doors" not in vehicle_columns:
                # Puertas reales de la caja. Las unidades dadas de alta antes de
                # esta version se quedan con la trasera: es lo mas restrictivo y
                # evita planes de descarga por una puerta que no existe.
                connection.execute("ALTER TABLE vehicles ADD COLUMN doors TEXT NOT NULL DEFAULT 'rear'")
            # La base nueva empieza vacía: el Planner ofrece cargar el ejemplo de Querétaro.

    @staticmethod
    def row_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in row.keys()}

    @staticmethod
    def _con_modelo(v: dict[str, Any]) -> dict[str, Any]:
        v.pop("model_json", None)        # columna de un ensayo de la 2.0.3 que no se publicó; no se usa
        return v

    def guardar_modelo3d(self, ident: int, datos: bytes | None, carpeta: Path) -> dict[str, Any]:
        """Modelo 3D de la unidad (vehicles.model_file): GLB validado por modelo3d.validar_glb. None lo quita."""
        from .modelo3d import validar_glb
        with self._lock, self.connect() as connection:
            if connection.execute("SELECT 1 FROM vehicles WHERE id=? AND active=1", (ident,)).fetchone() is None:
                raise KeyError("Unidad inexistente")
            if datos is None:
                connection.execute("UPDATE vehicles SET model_file=NULL WHERE id=?", (ident,))
                return {"archivo": None, "avisos": []}
            info = validar_glb(datos)
            carpeta.mkdir(parents=True, exist_ok=True)
            nombre = f"unidad_{ident}_{hashlib.sha256(datos).hexdigest()[:10]}.glb"
            (carpeta / nombre).write_bytes(datos)
            connection.execute("UPDATE vehicles SET model_file=? WHERE id=?", (nombre, ident))
        return dict(info, archivo=nombre)

    def ruta_modelo3d(self, ident: int, carpeta: Path) -> Path:
        with self.connect() as connection:
            row = connection.execute("SELECT model_file FROM vehicles WHERE id=?", (ident,)).fetchone()
        if row is None or not row[0]:
            raise KeyError("La unidad no tiene modelo 3D")
        ruta = (carpeta / row[0]).resolve()
        if carpeta.resolve() not in ruta.parents or not ruta.is_file():
            raise KeyError("Modelo 3D no encontrado")
        return ruta

    def list_vehicles(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM vehicles WHERE active = 1 ORDER BY name, id"
            ).fetchall()
        return [self._con_modelo(self.row_dict(row)) for row in rows]

    def save_vehicle(self, payload: dict[str, Any], vehicle_id: int | None = None) -> dict[str, Any]:
        name = text_field(payload, "name")
        if not name:
            raise ValueError("El vehiculo requiere nombre")
        cargo_length = number_field(payload, "cargo_length_cm", minimum=0.01)
        cargo_width = number_field(payload, "cargo_width_cm", minimum=0.01)
        cargo_height = number_field(payload, "cargo_height_cm", minimum=0.01)
        computed_volume = float(cargo_length * cargo_width * cargo_height)
        max_volume = number_field(payload, "max_volume_cm3", computed_volume, minimum=0.01)
        max_weight = number_field(payload, "max_weight_kg", minimum=0.01)
        km_per_liter = number_field(payload, "km_per_liter", minimum=0.01)
        year_value = payload.get("model_year")
        model_year = None if year_value in (None, "") else int(year_value)
        if model_year is not None and not 1900 <= model_year <= 2200:
            raise ValueError("model_year fuera de rango")
        doors = doors_field(payload)
        from .fuel import FUEL_TYPES
        fuel_type = str(payload.get("fuel_type") or "regular").lower()
        if fuel_type not in FUEL_TYPES:
            raise ValueError("fuel_type debe ser regular, premium o diesel")
        values = (
            name,
            text_field(payload, "brand"),
            text_field(payload, "model"),
            text_field(payload, "plate"),
            model_year,
            cargo_length,
            cargo_width,
            cargo_height,
            max_volume,
            max_weight,
            km_per_liter,
            number_field(payload, "insurance_annual_mxn", 0, 0),
            number_field(payload, "depreciation_monthly_mxn", 0, 0),
            number_field(payload, "maintenance_per_km_mxn", 0, 0),
            doors,
            fuel_type,
        )
        with self._lock, self.connect() as connection:
            if vehicle_id is None:
                cursor = connection.execute(
                    """
                    INSERT INTO vehicles (
                        name, brand, model, plate, model_year,
                        cargo_length_cm, cargo_width_cm, cargo_height_cm,
                        max_volume_cm3, max_weight_kg, km_per_liter,
                        insurance_annual_mxn, depreciation_monthly_mxn,
                        maintenance_per_km_mxn, doors, fuel_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    values,
                )
                vehicle_id = int(cursor.lastrowid)
            else:
                cursor = connection.execute(
                    """
                    UPDATE vehicles SET
                        name=?, brand=?, model=?, plate=?, model_year=?,
                        cargo_length_cm=?, cargo_width_cm=?, cargo_height_cm=?,
                        max_volume_cm3=?, max_weight_kg=?, km_per_liter=?,
                        insurance_annual_mxn=?, depreciation_monthly_mxn=?,
                        maintenance_per_km_mxn=?, doors=?, fuel_type=?, active=1
                    WHERE id=?
                    """,
                    (*values, vehicle_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Vehiculo inexistente")
            row = connection.execute("SELECT * FROM vehicles WHERE id=?", (vehicle_id,)).fetchone()
        return self._con_modelo(self.row_dict(row))

    IMAGENES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}

    def guardar_imagen(self, tabla: str, ident: int, datos: bytes, carpeta: Path, max_bytes: int) -> dict[str, Any]:
        """Imagen de unidad (vehicles.image_file) o foto de operario (operators.photo_file): PNG, JPG o WebP."""
        if tabla not in ("vehicles", "operators"):
            raise ValueError("tabla inválida")
        ext = next((e for magia, e in self.IMAGENES.items() if datos.startswith(magia)), None)
        if ext == ".webp" and datos[8:12] != b"WEBP":
            ext = None
        if not ext:
            raise ValueError("La imagen debe ser PNG, JPG o WebP")
        if len(datos) > max_bytes:
            raise ValueError(f"La imagen pesa más de {max_bytes // (1024 * 1024)} MB")
        col = "image_file" if tabla == "vehicles" else "photo_file"
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = f"{'unidad' if tabla == 'vehicles' else 'operario'}_{ident}_{hashlib.sha256(datos).hexdigest()[:10]}{ext}"
        with self._lock, self.connect() as connection:
            row = connection.execute(f"SELECT {col} FROM {tabla} WHERE id=?", (ident,)).fetchone()
            if row is None:
                raise KeyError("Registro inexistente")
            (carpeta / nombre).write_bytes(datos)
            connection.execute(f"UPDATE {tabla} SET {col}=? WHERE id=?", (nombre, ident))
        return {"archivo": nombre, "bytes": len(datos)}

    def ruta_imagen(self, tabla: str, ident: int, carpeta: Path) -> Path:
        col = "image_file" if tabla == "vehicles" else "photo_file"
        with self.connect() as connection:
            row = connection.execute(f"SELECT {col} FROM {tabla} WHERE id=?", (ident,)).fetchone()
        if row is None or not row[0] or not (carpeta / row[0]).is_file():
            raise KeyError("Sin imagen")
        return carpeta / row[0]

    def delete_vehicle(self, vehicle_id: int) -> None:
        with self._lock, self.connect() as connection:
            cursor = connection.execute("UPDATE vehicles SET active=0 WHERE id=?", (vehicle_id,))
            if cursor.rowcount == 0:
                raise KeyError("Vehiculo inexistente")

    def list_operators(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM operators WHERE active = 1 ORDER BY name, id"
            ).fetchall()
        return [self.row_dict(row) for row in rows]

    def save_operator(self, payload: dict[str, Any], operator_id: int | None = None) -> dict[str, Any]:
        name = text_field(payload, "name")
        if not name:
            raise ValueError("El operario requiere nombre")
        nss = "".join(c for c in text_field(payload, "nss") if c.isdigit())
        if nss and len(nss) != 11:
            raise ValueError("El NSS debe tener 11 dígitos")
        sangre = text_field(payload, "blood_type").upper().replace(" ", "")
        if sangre and sangre not in ("O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"):
            raise ValueError("Tipo de sangre inválido")
        values = (
            name,
            text_field(payload, "phone"),
            number_field(payload, "cost_per_day_mxn", 0, 0),
            number_field(payload, "cost_per_hour_mxn", 0, 0),
            int(payload["avatar_seed"]) if str(payload.get("avatar_seed", "")).lstrip("-").isdigit() else secrets.randbelow(2**31),
            text_field(payload, "emergency_phone"), nss, sangre,
        )
        with self._lock, self.connect() as connection:
            if operator_id is None:
                cursor = connection.execute(
                    "INSERT INTO operators (name, phone, cost_per_day_mxn, cost_per_hour_mxn, avatar_seed, emergency_phone, nss, blood_type)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    values,
                )
                operator_id = int(cursor.lastrowid)
            else:
                cursor = connection.execute(
                    """
                    UPDATE operators SET name=?, phone=?, cost_per_day_mxn=?,
                        cost_per_hour_mxn=?, avatar_seed=?, emergency_phone=?, nss=?, blood_type=?, active=1 WHERE id=?
                    """,
                    (*values, operator_id),
                )
                if cursor.rowcount == 0:
                    raise KeyError("Operario inexistente")
            row = connection.execute("SELECT * FROM operators WHERE id=?", (operator_id,)).fetchone()
        return self.row_dict(row)

    def delete_operator(self, operator_id: int) -> None:
        with self._lock, self.connect() as connection:
            cursor = connection.execute("UPDATE operators SET active=0 WHERE id=?", (operator_id,))
            if cursor.rowcount == 0:
                raise KeyError("Operario inexistente")

    def plaza(self) -> str:
        """Clave de plaza para los folios de guía (la fija el implementador; QRO por omisión)."""
        valor = str(self.get_setting("plaza", "QRO") or "QRO").upper()
        return "".join(c for c in valor if c.isalnum())[:6] or "QRO"

    def _folio_guia(self, connection) -> str:
        try:
            plaza = str((json.loads(connection.execute("SELECT value_json FROM settings WHERE key='plaza'").fetchone()[0])) or "QRO")
        except (TypeError, ValueError):
            plaza = "QRO"
        plaza = "".join(c for c in plaza.upper() if c.isalnum())[:6] or "QRO"
        from .registro import siguiente_folio    # consecutivo continuo (2.0.9), igual que los documentos
        return siguiente_folio(connection, f"G-{plaza}")

    MAX_PAQUETES = 500   # unidades por guía (suma de cantidades)

    @staticmethod
    def validate_packages(payload: dict[str, Any], index: int) -> list[dict[str, Any]]:
        """Paquetes de una guía: lista «packages» con medidas, peso, cantidad y restricciones de cada uno.
        Sin lista, la guía es un solo paquete con las medidas de la guía (formato anterior)."""
        raw = payload.get("packages")
        if raw in (None, "", []):
            dims = [number_field(payload, k, None, 0.01) for k in ("length_cm", "width_cm", "height_cm")]
            if not all(d is not None for d in dims):
                return []
            raw = [{"length_cm": dims[0], "width_cm": dims[1], "height_cm": dims[2], "weight_kg": payload.get("weight_kg"),
                    "quantity": 1, "fragile": payload.get("fragile"), "stackable": payload.get("stackable"),
                    "keep_upright": payload.get("keep_upright")}]
        if not isinstance(raw, list):
            raise ValueError(f"Guia {index}: packages debe ser una lista")
        out, total = [], 0
        for k, p in enumerate(raw, 1):
            if not isinstance(p, dict):
                raise ValueError(f"Guia {index}, paquete {k}: formato invalido")
            dims = [number_field(p, key, None, 0.01) for key in ("length_cm", "width_cm", "height_cm")]
            if any(d is None or d > 100_000 for d in dims):
                raise ValueError(f"Guia {index}, paquete {k}: indique largo, ancho y alto en cm")
            qty = number_field(p, "quantity", 1, 1)
            if qty is None or int(qty) != qty or qty > LocalStore.MAX_PAQUETES:
                raise ValueError(f"Guia {index}, paquete {k}: cantidad invalida")
            total += int(qty)
            # auditoría 26-nov: la interfaz y el CSV exigen peso > 0; un peso faltante ya no se guarda como 0 kg
            peso = number_field(p, "weight_kg", None, 0)
            if payload.get("packages") and (peso is None or not 0 < peso <= 1_000_000):
                raise ValueError(f"Guia {index}, paquete {k}: indique el peso en kg (mayor que 0 y hasta 1 000 000)")
            out.append({"description": text_field(p, "description")[:80], "length_cm": dims[0], "width_cm": dims[1], "height_cm": dims[2],
                        "weight_kg": peso or 0.0, "quantity": int(qty),
                        "fragile": package_flag(p, "fragile"),
                        "stackable": package_flag(p, "stackable", True),
                        "keep_upright": package_flag(p, "keep_upright")})
        if total > LocalStore.MAX_PAQUETES:
            raise ValueError(f"Guia {index}: más de {LocalStore.MAX_PAQUETES} paquetes")
        return out

    @staticmethod
    def validate_guide(payload: dict[str, Any], index: int) -> dict[str, Any]:
        lat = number_field(payload, "lat")
        lng = number_field(payload, "lng")
        if lat is None or not -90 <= lat <= 90 or lng is None or not -180 <= lng <= 180:
            raise ValueError(f"Guia {index}: coordenadas invalidas")
        paquetes = LocalStore.validate_packages(payload, index)
        if paquetes:
            p0 = paquetes[0]
            dimensions = [p0["length_cm"], p0["width_cm"], p0["height_cm"]]
            volume = float(sum(p["length_cm"] * p["width_cm"] * p["height_cm"] * p["quantity"] for p in paquetes))
            weight = float(sum(p["weight_kg"] * p["quantity"] for p in paquetes))
            fragile = 1 if any(p["fragile"] for p in paquetes) else 0
            stackable = 1 if all(p["stackable"] for p in paquetes) else 0
            upright = 1 if any(p["keep_upright"] for p in paquetes) else 0
        else:
            dimensions = [None, None, None]
            volume = number_field(payload, "volume_cm3", None, 0.01)
            weight = number_field(payload, "weight_kg", 0, 0)
            fragile = int(package_flag(payload, "fragile"))
            stackable = int(package_flag(payload, "stackable", True))
            upright = int(package_flag(payload, "keep_upright"))
        if volume is None:
            raise ValueError(f"Guia {index}: indique dimensiones o volumen")
        return {
            "tracking_code": text_field(payload, "tracking_code", ""),   # referencia del cliente (opcional; se puede repetir)
            "recipient_name": text_field(payload, "recipient_name"),
            "phone": text_field(payload, "phone"),
            "address": text_field(payload, "address"),
            "lat": lat,
            "lng": lng,
            "length_cm": dimensions[0],
            "width_cm": dimensions[1],
            "height_cm": dimensions[2],
            "volume_cm3": volume,
            "weight_kg": weight,
            "fragile": fragile,
            "stackable": stackable,
            "keep_upright": upright,
            "notes": text_field(payload, "notes"),
            "packages_json": json.dumps(paquetes, ensure_ascii=False) if paquetes else None,
            **LocalStore.validate_time_window(payload, index),
        }

    @staticmethod
    def validate_time_window(payload: dict[str, Any], index: int) -> dict[str, Any]:
        """Ventana de entrega opcional: tw_start / tw_end como "HH:MM" o minutos desde las 00:00, y
        service_min (minutos de servicio en la parada). Se exigen ambos extremos o ninguno."""
        def minutes(key: str) -> int | None:
            raw = payload.get(key)
            if raw in (None, ""):
                return None
            if isinstance(raw, str) and ":" in raw:
                hh, _, mm = raw.strip().partition(":")
                if not (hh.isascii() and hh.isdigit() and 1 <= len(hh) <= 2 and mm.isascii() and mm.isdigit() and len(mm) == 2 and int(mm) < 60):
                    # auditoría 26-nov: «10:75» se guardaba como 11:15 sin avisar
                    raise ValueError(f"Guia {index}: {key} debe tener formato HH:MM")
                value = int(hh) * 60 + int(mm)
            else:
                try:
                    numeric = float(raw)
                    if not numeric.is_integer():
                        raise ValueError
                    value = int(numeric)
                except (TypeError, ValueError):
                    raise ValueError(f"Guia {index}: {key} invalido") from None
            if not 0 <= value <= 1440:
                raise ValueError(f"Guia {index}: {key} fuera del dia (00:00 a 24:00)")
            return value
        start, end = minutes("tw_start"), minutes("tw_end")
        if (start is None) != (end is None):
            raise ValueError(f"Guia {index}: indique el inicio y el fin de la ventana, o ninguno")
        if start is not None and end <= start:
            raise ValueError(f"Guia {index}: la ventana debe terminar despues de empezar")
        service = number_field(payload, "service_min", None, 0)
        if service is not None and service > 480:
            raise ValueError(f"Guia {index}: tiempo de servicio mayor a 8 horas")
        return {"tw_start_min": start, "tw_end_min": end, "service_min": service}

    def create_instance(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = text_field(payload, "name")
        if not name:
            raise ValueError("La instancia requiere nombre")
        depot_lat = number_field(payload, "depot_lat")
        depot_lng = number_field(payload, "depot_lng")
        depot_name = text_field(payload, "depot_name", "Centro de distribución")
        depot_address = text_field(payload, "depot_address")
        if not depot_name:
            raise ValueError("El centro de distribucion requiere nombre")
        if depot_lat is None or not -90 <= depot_lat <= 90:
            raise ValueError("Latitud del centro invalida")
        if depot_lng is None or not -180 <= depot_lng <= 180:
            raise ValueError("Longitud del centro invalida")
        raw_guides = payload.get("guides") or []
        if not isinstance(raw_guides, list):
            raise ValueError("guides debe ser una lista")
        guides = [self.validate_guide(guide, index) for index, guide in enumerate(raw_guides, 1)]
        with self._lock, self.connect() as connection:
            cursor = connection.execute(
                "INSERT INTO instances (name, depot_lat, depot_lng, depot_name, depot_address) VALUES (?, ?, ?, ?, ?)",
                (name, depot_lat, depot_lng, depot_name, depot_address),
            )
            instance_id = int(cursor.lastrowid)
            connection.executemany(
                """
                INSERT INTO guides (
                    instance_id, tracking_code, recipient_name, phone, address,
                    lat, lng, length_cm, width_cm, height_cm, volume_cm3,
                    weight_kg, fragile, stackable, keep_upright, notes,
                    tw_start_min, tw_end_min, service_min, packages_json, folio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        instance_id, guide["tracking_code"], guide["recipient_name"],
                        guide["phone"], guide["address"], guide["lat"], guide["lng"],
                        guide["length_cm"], guide["width_cm"], guide["height_cm"],
                        guide["volume_cm3"], guide["weight_kg"], guide["fragile"],
                        guide["stackable"], guide["keep_upright"], guide["notes"],
                        guide["tw_start_min"], guide["tw_end_min"], guide["service_min"], guide["packages_json"],
                        self._folio_guia(connection),
                    )
                    for guide in guides
                ],
            )
            return self._read_instance(connection, instance_id)

    def update_instance(self, instance_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        name = text_field(payload, "name")
        if not name:
            raise ValueError("La instancia requiere nombre")
        depot_lat = number_field(payload, "depot_lat")
        depot_lng = number_field(payload, "depot_lng")
        depot_name = text_field(payload, "depot_name", "Centro de distribución")
        depot_address = text_field(payload, "depot_address")
        if not depot_name:
            raise ValueError("El centro de distribucion requiere nombre")
        if depot_lat is None or not -90 <= depot_lat <= 90:
            raise ValueError("Latitud del centro invalida")
        if depot_lng is None or not -180 <= depot_lng <= 180:
            raise ValueError("Longitud del centro invalida")
        raw_guides = payload.get("guides")
        if not isinstance(raw_guides, list):
            raise ValueError("guides debe ser una lista")
        with self._lock, self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self.check_revision(connection, instance_id, payload.get("revision"))
            connection.execute(
                "UPDATE instances SET name=?, depot_lat=?, depot_lng=?, depot_name=?, depot_address=?, revision=revision+1 WHERE id=?",
                (name, depot_lat, depot_lng, depot_name, depot_address, instance_id),
            )
            existing_ids = {
                int(row[0])
                for row in connection.execute(
                    "SELECT id FROM guides WHERE instance_id=?", (instance_id,)
                ).fetchall()
            }
            kept_ids: set[int] = set()
            for index, raw in enumerate(raw_guides, 1):
                if not isinstance(raw, dict):
                    raise ValueError(f"Guía {index} inválida")
                raw_id = raw.get("id")
                guide_id = int(raw_id) if raw_id not in (None, "") else None
                if guide_id is not None:
                    if guide_id in kept_ids or guide_id not in existing_ids:
                        raise ValueError(f"Guía {guide_id} repetida o ajena a la operación")
                    kept_ids.add(guide_id)
                    if set(raw) == {"id"}:
                        continue
                guide = self.validate_guide(raw, index)
                values = (
                    guide["tracking_code"], guide["recipient_name"], guide["phone"],
                    guide["address"], guide["lat"], guide["lng"], guide["length_cm"],
                    guide["width_cm"], guide["height_cm"], guide["volume_cm3"],
                    guide["weight_kg"], guide["fragile"], guide["stackable"],
                    guide["keep_upright"], guide["notes"],
                    guide["tw_start_min"], guide["tw_end_min"], guide["service_min"], guide["packages_json"],
                )
                if guide_id is not None:
                    connection.execute(
                        """
                        UPDATE guides SET tracking_code=?, recipient_name=?, phone=?,
                            address=?, lat=?, lng=?, length_cm=?, width_cm=?,
                            height_cm=?, volume_cm3=?, weight_kg=?, fragile=?,
                            stackable=?, keep_upright=?, notes=?,
                            tw_start_min=?, tw_end_min=?, service_min=?, packages_json=?
                        WHERE id=? AND instance_id=?
                        """,
                        (*values, guide_id, instance_id),
                    )
                else:
                    cursor = connection.execute(
                        """
                        INSERT INTO guides (
                            instance_id, tracking_code, recipient_name, phone, address,
                            lat, lng, length_cm, width_cm, height_cm, volume_cm3,
                                weight_kg, fragile, stackable, keep_upright, notes,
                            tw_start_min, tw_end_min, service_min, packages_json, folio
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (instance_id, *values, self._folio_guia(connection)),
                    )
                    kept_ids.add(int(cursor.lastrowid))
            removed_ids = existing_ids - kept_ids
            if removed_ids:
                placeholders = ",".join("?" for _ in removed_ids)
                connection.execute(
                    f"DELETE FROM guides WHERE instance_id=? AND id IN ({placeholders})",
                    (instance_id, *sorted(removed_ids)),
                )
            connection.execute(
                """
                UPDATE planning_state
                SET active_run_id=NULL, updated_at=CURRENT_TIMESTAMP
                WHERE active_instance_id=?
                """,
                (instance_id,),
            )
            return self._read_instance(connection, instance_id)

    @staticmethod
    def check_revision(connection, instance_id, revision):
        row = connection.execute("SELECT revision FROM instances WHERE id=?", (instance_id,)).fetchone()
        if row is None:
            raise KeyError("Instancia inexistente")
        if type(revision) is not int or row[0] != revision:
            raise RevisionConflict("Se requiere la revisión vigente de la operación. Actualice las guías, revise sus cambios y vuelva a guardar.")

    def list_instances(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT i.*, COUNT(g.id) AS guide_count,
                    COALESCE(SUM(g.volume_cm3), 0) AS total_volume_cm3,
                    COALESCE(SUM(g.weight_kg), 0) AS total_weight_kg
                FROM instances i
                LEFT JOIN guides g ON g.instance_id = i.id
                GROUP BY i.id
                ORDER BY i.id DESC
                """
            ).fetchall()
        return [self.row_dict(row) for row in rows]

    def get_instance(self, instance_id: int) -> dict[str, Any]:
        with self.connect() as connection:
            connection.execute("BEGIN")
            return self._read_instance(connection, instance_id)

    def _read_instance(self, connection, instance_id):
        row = connection.execute("SELECT * FROM instances WHERE id=?", (instance_id,)).fetchone()
        if row is None:
            raise KeyError("Instancia inexistente")
        guides = connection.execute(
            "SELECT * FROM guides WHERE instance_id=? ORDER BY id",
            (instance_id,),
        ).fetchall()
        result = self.row_dict(row)
        result["guides"] = [self.guide_dict(guide) for guide in guides]
        return result

    def guide_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        """Guía con su lista de paquetes (las guías anteriores a la 2.0.2 son un solo paquete)."""
        g = self.row_dict(row)
        raw = g.pop("packages_json", None)
        try:
            paquetes = json.loads(raw) if raw else []
        except ValueError:
            paquetes = []
        if not paquetes and g.get("length_cm"):
            paquetes = [{"description": "", "length_cm": g["length_cm"], "width_cm": g["width_cm"], "height_cm": g["height_cm"],
                         "weight_kg": g["weight_kg"], "quantity": 1, "fragile": bool(g["fragile"]),
                         "stackable": bool(g["stackable"]), "keep_upright": bool(g["keep_upright"])}]
        g["packages"] = paquetes
        return g

    # ------------------------------------------------------------------------------------------ CEDIS
    def list_cedis(self, solo_activos: bool = True) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM cedis" + (" WHERE active=1" if solo_activos else "") + " ORDER BY name").fetchall()
        return [self.row_dict(r) for r in rows]

    def save_cedis(self, payload: dict[str, Any], cedis_id: int | None = None) -> dict[str, Any]:
        name = text_field(payload, "name")
        lat, lng = number_field(payload, "lat"), number_field(payload, "lng")
        if not name:
            raise ValueError("El CEDIS requiere nombre")
        if lat is None or not -90 <= lat <= 90 or lng is None or not -180 <= lng <= 180:
            raise ValueError("Coordenadas del CEDIS invalidas")
        active = 0 if payload.get("active") in (False, 0, "0", "false", "no") else 1
        with self._lock, self.connect() as connection:
            if cedis_id is None:
                if connection.execute("SELECT 1 FROM cedis WHERE UPPER(name)=UPPER(?) AND active=1", (name,)).fetchone():
                    raise ValueError(f"Ya existe un CEDIS activo llamado {name}")
                cedis_id = int(connection.execute("INSERT INTO cedis (name, address, lat, lng, active) VALUES (?, ?, ?, ?, ?)",
                                                  (name, text_field(payload, "address"), lat, lng, active)).lastrowid)
            else:
                cur = connection.execute("UPDATE cedis SET name=?, address=?, lat=?, lng=?, active=? WHERE id=?",
                                         (name, text_field(payload, "address"), lat, lng, active, cedis_id))
                if cur.rowcount == 0:
                    raise KeyError("CEDIS inexistente")
            row = connection.execute("SELECT * FROM cedis WHERE id=?", (cedis_id,)).fetchone()
        return self.row_dict(row)

    def delete_instance(self, instance_id: int) -> None:
        """Borra la instancia, sus guías, sus ejecuciones y los archivos de resultados."""
        with self._lock, self.connect() as connection:
            runs = [int(r[0]) for r in connection.execute(
                "SELECT id FROM planning_runs WHERE instance_id=?", (instance_id,)).fetchall()]
            cursor = connection.execute("DELETE FROM instances WHERE id=?", (instance_id,))
            if cursor.rowcount == 0:
                raise KeyError("Instancia inexistente")
        self._delete_run_files(runs)

    def delete_guide(self, instance_id: int, guide_id: int) -> None:
        with self._lock, self.connect() as connection:
            cursor = connection.execute("DELETE FROM guides WHERE id=? AND instance_id=?", (guide_id, instance_id))
            if cursor.rowcount == 0:
                raise KeyError("Guia inexistente")
            connection.execute("UPDATE instances SET revision=revision+1 WHERE id=?", (instance_id,))
            connection.execute("UPDATE planning_state SET active_run_id=NULL WHERE active_instance_id=?", (instance_id,))

    def _delete_run_files(self, run_ids: list[int]) -> None:
        for run_id in run_ids:
            try:
                (self.results_dir / f"ejecucion_{run_id:06d}.json").unlink(missing_ok=True)
            except OSError:
                logging.getLogger(__name__).warning("No se pudo retirar la copia JSON de la corrida %s", run_id, exc_info=True)

    def delete_run(self, run_id: int) -> None:
        with self._lock, self.connect() as connection:
            cursor = connection.execute("DELETE FROM planning_runs WHERE id=?", (run_id,))
            if cursor.rowcount == 0:
                raise KeyError("Ejecucion inexistente")
        self._delete_run_files([run_id])

    def delete_all_runs(self) -> int:
        with self._lock, self.connect() as connection:
            runs = [int(r[0]) for r in connection.execute("SELECT id FROM planning_runs").fetchall()]
            connection.execute("DELETE FROM planning_runs")
        self._delete_run_files(runs)
        return len(runs)

    def save_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock, self.connect() as connection:
            item = self.insert_run(connection, payload)
        self.export_run(item)
        return item

    def insert_run(self, connection, payload):
        instance_id = int(payload.get("instance_id", 0))
        result = payload.get("result")
        if not instance_id or not isinstance(result, dict) or not isinstance(result.get("routes"), list):
            raise ValueError("Ejecucion incompleta")
        name = text_field(payload, "name", "Ejecucion LATTIMEX")
        if connection.execute("SELECT 1 FROM instances WHERE id=?", (instance_id,)).fetchone() is None:
            raise KeyError("Instancia inexistente")
        cursor = connection.execute(
            "INSERT INTO planning_runs (instance_id, name, result_json) VALUES (?, ?, ?)",
            (instance_id, name, json.dumps(result, ensure_ascii=False, allow_nan=False)),
        )
        run_id = int(cursor.lastrowid)
        connection.execute(
            """
            UPDATE planning_state
            SET active_instance_id=?, active_run_id=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=1
            """,
            (instance_id, run_id),
        )
        connection.execute(
            """
            UPDATE results_state
            SET active_run_id=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=1
            """,
            (run_id,),
        )
        return self._read_run(connection, run_id)

    def export_run(self, item):
        try:
            self.results_dir.mkdir(exist_ok=True)
            (self.results_dir / f"ejecucion_{item['id']:06d}.json").write_text(
                json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            logging.getLogger(__name__).warning("No se pudo exportar la copia JSON de la corrida %s", item["id"], exc_info=True)

    def list_runs(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT r.id, r.instance_id, r.name, r.created_at, i.name AS instance_name,
                       CASE WHEN json_valid(r.result_json) THEN CASE WHEN json_type(r.result_json, '$.summary')='object'
                            THEN json_extract(r.result_json, '$.summary') END END AS summary_json
                FROM planning_runs r JOIN instances i ON i.id=r.instance_id ORDER BY r.id DESC
            """).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            summary = item.pop("summary_json")
            item["summary"] = json.loads(summary) if summary else {}
            results.append(item)
        return results

    def get_run(self, run_id: int) -> dict[str, Any]:
        with self.connect() as connection:
            return self._read_run(connection, run_id)

    def _read_run(self, connection, run_id):
        row = connection.execute(
            """
            SELECT r.id, r.instance_id, r.name, r.created_at, i.name AS instance_name,
                r.result_json
            FROM planning_runs r
            JOIN instances i ON i.id = r.instance_id
            WHERE r.id=?
            """,
            (run_id,),
        ).fetchone()
        if row is None:
            raise KeyError("Ejecucion inexistente")
        item = self.row_dict(row)
        item["result"] = json.loads(item.pop("result_json"))
        return item

    def get_planning_state(self) -> dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT active_instance_id, active_run_id, updated_at FROM planning_state WHERE id=1"
            ).fetchone()
        return self.row_dict(row)

    def set_planning_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        instance_value = payload.get("active_instance_id")
        run_value = payload.get("active_run_id")
        instance_id = None if instance_value in (None, "") else int(instance_value)
        run_id = None if run_value in (None, "") else int(run_value)
        with self._lock, self.connect() as connection:
            if instance_id is not None and connection.execute(
                "SELECT 1 FROM instances WHERE id=?", (instance_id,)
            ).fetchone() is None:
                raise KeyError("Instancia inexistente")
            if run_id is not None:
                row = connection.execute(
                    "SELECT instance_id FROM planning_runs WHERE id=?", (run_id,)
                ).fetchone()
                if row is None:
                    raise KeyError("Ejecucion inexistente")
                if instance_id is None:
                    instance_id = int(row["instance_id"])
                elif int(row["instance_id"]) != instance_id:
                    raise ValueError("La ejecucion no pertenece a la instancia activa")
            connection.execute(
                """
                UPDATE planning_state
                SET active_instance_id=?, active_run_id=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=1
                """,
                (instance_id, run_id),
            )
        return self.get_planning_state()

    def get_results_state(self) -> dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT active_run_id, updated_at FROM results_state WHERE id=1"
            ).fetchone()
        return self.row_dict(row)

    def set_results_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        run_value = payload.get("active_run_id")
        run_id = None if run_value in (None, "") else int(run_value)
        with self._lock, self.connect() as connection:
            if run_id is not None and connection.execute(
                "SELECT 1 FROM planning_runs WHERE id=?", (run_id,)
            ).fetchone() is None:
                raise KeyError("Ejecucion inexistente")
            connection.execute(
                """
                UPDATE results_state
                SET active_run_id=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=1
                """,
                (run_id,),
            )
        return self.get_results_state()

    def get_route_tracking_state(self) -> dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT state_json, updated_at FROM route_tracking_state WHERE id=1"
            ).fetchone()
        try:
            state = json.loads(row["state_json"])
        except (TypeError, json.JSONDecodeError):
            state = {"records": [], "progress": []}
        return {
            "records": state.get("records", []),
            "progress": state.get("progress", []),
            "updated_at": row["updated_at"],
        }

    def set_route_tracking_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        records, progress = payload.get("records"), payload.get("progress")
        if not isinstance(records, list) or not isinstance(progress, list):
            raise ValueError("El seguimiento requiere records y progress")
        if len(records) > 100 or len(progress) > 20_000:
            raise ValueError("El seguimiento local supera el limite permitido")
        state_json = json.dumps(
            {"records": records, "progress": progress}, ensure_ascii=False,
            separators=(",", ":"),
        )
        if len(state_json.encode("utf-8")) > 4_000_000:
            raise ValueError("El seguimiento local es demasiado grande")
        with self._lock, self.connect() as connection:
            connection.execute(
                """
                UPDATE route_tracking_state
                SET state_json=?, updated_at=CURRENT_TIMESTAMP
                WHERE id=1
                """,
                (state_json,),
            )
        return self.get_route_tracking_state()

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as connection:
            row = connection.execute("SELECT value_json FROM settings WHERE key=?", (key,)).fetchone()
        try:
            return json.loads(row["value_json"]) if row else default
        except json.JSONDecodeError:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        with self._lock, self.connect() as connection:
            connection.execute(
                """
                INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=CURRENT_TIMESTAMP
                """,
                (key, json.dumps(value, ensure_ascii=False, separators=(",", ":"))),
            )

    FUEL_DEFAULTS = {"mode": "auto", "fuel_type": "regular", "manual_price": 24.5, "auto": None,
                     "manual_prices": {"regular": 24.5, "premium": 26.5, "diesel": 26.0}}

    def get_fuel(self) -> dict[str, Any]:
        """Configuración de combustible y el precio que se usa (automático de la CRE o manual)."""
        from .fuel import STALE_HOURS
        cfg = {**self.FUEL_DEFAULTS, **(self.get_setting("fuel", {}) or {})}
        auto = cfg.get("auto") or None
        auto_price = (auto or {}).get("prices", {}).get(cfg["fuel_type"])
        age_h = (time.time() - float(auto.get("fetched_epoch", 0))) / 3600 if auto else None
        if cfg["mode"] == "auto" and auto_price:
            price, source = float(auto_price), "auto"
        else:
            price, source = float(cfg["manual_price"]), "manual"
        # Si se consultó sin centro de distribución (mediana nacional) y ya hay uno, conviene repetir.
        recenter = bool(auto) and not auto.get("center") and self.fuel_center() is not None
        # Comercial Planner 2.0: precio por tipo (cada unidad usa el de su combustible).
        manual = {**self.FUEL_DEFAULTS["manual_prices"], **(cfg.get("manual_prices") or {})}
        prices, sources = {}, {}
        for kind in manual:
            a = (auto or {}).get("prices", {}).get(kind)
            prices[kind], sources[kind] = (round(float(a), 2), "auto") if cfg["mode"] == "auto" and a else (round(float(manual[kind]), 2), "manual")
        return {**cfg, "manual_prices": manual, "prices": prices, "sources": sources, "effective_price": round(price, 2),
                "effective_source": source, "stale": cfg["mode"] == "auto" and (age_h is None or age_h > STALE_HOURS or recenter)}

    def set_fuel(self, payload: dict[str, Any]) -> dict[str, Any]:
        from .fuel import FUEL_TYPES
        cfg = {**self.FUEL_DEFAULTS, **(self.get_setting("fuel", {}) or {})}
        if "mode" in payload:
            if payload["mode"] not in ("auto", "manual"):
                raise ValueError("mode debe ser auto o manual")
            cfg["mode"] = payload["mode"]
        if "fuel_type" in payload:
            if payload["fuel_type"] not in FUEL_TYPES:
                raise ValueError("fuel_type debe ser regular, premium o diesel")
            cfg["fuel_type"] = payload["fuel_type"]
        if "manual_price" in payload:
            price = number_field(payload, "manual_price")
            if price is None or not 1 <= price <= 200:
                raise ValueError("El precio manual debe estar entre 1 y 200 MXN/L")
            cfg["manual_price"] = round(price, 2)
        if "manual_prices" in payload:
            mp = payload["manual_prices"]
            if not isinstance(mp, dict):
                raise ValueError("manual_prices debe ser un objeto")
            limpio = dict(cfg.get("manual_prices") or self.FUEL_DEFAULTS["manual_prices"])
            for kind, value in mp.items():
                if kind not in FUEL_TYPES:
                    raise ValueError(f"Combustible desconocido: {kind}")
                v = float(value)
                if not 1 <= v <= 200:
                    raise ValueError("Cada precio manual debe estar entre 1 y 200 MXN/L")
                limpio[kind] = round(v, 2)
            cfg["manual_prices"] = limpio
        if "auto" in payload:
            cfg["auto"] = payload["auto"]
        self.set_setting("fuel", cfg)
        return self.get_fuel()

    def fuel_center(self) -> tuple[float, float] | None:
        """Centro de distribución de la operación activa (o de la más reciente) para buscar precios."""
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT i.depot_lat, i.depot_lng FROM planning_state s JOIN instances i ON i.id = s.active_instance_id
                WHERE s.id = 1
                """
            ).fetchone() or connection.execute(
                "SELECT depot_lat, depot_lng FROM instances ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return (float(row[0]), float(row[1])) if row else None

    def get_capture_draft(self) -> dict[str, Any]:
        """Captura de guías aún no guardada como instancia (sobrevive a cerrar el Planner)."""
        with self.connect() as connection:
            row = connection.execute(
                "SELECT draft_json, updated_at FROM capture_draft WHERE id=1"
            ).fetchone()
        try:
            draft = json.loads(row["draft_json"]) if row["draft_json"] else None
        except json.JSONDecodeError:
            draft = None
        return {"draft": draft, "updated_at": row["updated_at"]}

    def set_capture_draft(self, payload: dict[str, Any]) -> dict[str, Any]:
        draft = payload.get("draft")
        if draft is not None:
            if not isinstance(draft, dict) or not isinstance(draft.get("guides", []), list):
                raise ValueError("El borrador requiere un objeto con la lista guides")
            if len(draft.get("guides", [])) > 5000:
                raise ValueError("El borrador supera el limite de 5000 guias")
        draft_json = None if draft is None else json.dumps(
            draft, ensure_ascii=False, separators=(",", ":"))
        if draft_json is not None and len(draft_json.encode("utf-8")) > 4_000_000:
            raise ValueError("El borrador es demasiado grande")
        with self._lock, self.connect() as connection:
            connection.execute(
                "UPDATE capture_draft SET draft_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=1",
                (draft_json,),
            )
        return self.get_capture_draft()


