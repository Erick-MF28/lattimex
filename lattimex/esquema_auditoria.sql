-- LATTIMEX Planner · extensión de la base local (SQLite) para usuarios, bitácora, folios,
-- archivos y avisos. Propuesta del 22-nov-2026.
--
-- Es ADITIVA: no modifica ni borra las tablas actuales de lattimex/store.py (vehicles,
-- operators, instances, guides, planning_runs, …). Se aplica después del esquema actual.
-- Las columnas nuevas de planning_runs se agregan con ALTER TABLE desde store.py, como ya
-- se hace con depot_name y depot_address.

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------- usuarios y sesiones
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name  TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('implementador', 'admin', 'planeacion', 'despacho', 'consulta')),
    password_hash TEXT NOT NULL,              -- scrypt o PBKDF2-SHA256, nunca texto plano
    password_salt TEXT NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    created_by    INTEGER REFERENCES users(id),
    email         TEXT NOT NULL DEFAULT '',     -- opcional: recuperar la contraseña por correo
    must_change   INTEGER NOT NULL DEFAULT 0,   -- 1: debe cambiar la contraseña al entrar
    reset_hash    TEXT,                         -- SHA-256 del código de recuperación vigente
    reset_expires TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash  TEXT NOT NULL UNIQUE,         -- SHA-256 del token; el token sólo vive en el navegador
    user_id     INTEGER NOT NULL REFERENCES users(id),
    started_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    last_seen   TEXT,
    ended_at    TEXT,
    end_reason  TEXT CHECK (end_reason IN ('salida', 'expirada', 'revocada')),
    client      TEXT NOT NULL DEFAULT ''      -- navegador y equipo, para auditoría
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, started_at);

-- Intentos de acceso, incluidos los fallidos (no requieren usuario válido).
CREATE TABLE IF NOT EXISTS login_attempts (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    username  TEXT NOT NULL,
    ok        INTEGER NOT NULL,
    client    TEXT NOT NULL DEFAULT ''
);

-- ---------------------------------------------------------------- folios
-- Formato CLASE-DDMMAA-NNNNN, secuencia diaria por clase (autor, 23-nov). Prefijos: IMP importación
-- de guías · OPE operación (conjunto de guías) · OPT ejecución del optimizador · A asignación de
-- operarios · HC hoja de carga · HD hoja de descarga · ARC archivo · CFG cambio de configuración · ED edición manual de guías
-- (flota, operarios, combustible). Las guías usan G-<CIUDAD>-DDMMAA-NNNNN (p. ej. G-QRO-231126-00001)
-- con la serie prefix = 'G-QRO'.
CREATE TABLE IF NOT EXISTS folio_series (
    prefix      TEXT NOT NULL,
    day         TEXT NOT NULL,                 -- DDMMAA
    next_number INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (prefix, day)
);

CREATE TABLE IF NOT EXISTS documents (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    folio        TEXT NOT NULL UNIQUE,         -- p. ej. OPT-231126-00001
    doc_type     TEXT NOT NULL CHECK (doc_type IN ('IMP','OPE','OPT','A','HC','HD','ARC','CFG','ED')),
    parent_folio TEXT REFERENCES documents(folio),   -- flujo de documentos: OPE → OPT → A → HC/HD
    instance_id  INTEGER REFERENCES instances(id) ON DELETE SET NULL,
    run_id       INTEGER REFERENCES planning_runs(id) ON DELETE SET NULL,
    route_no     INTEGER,
    title        TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'vigente' CHECK (status IN ('vigente','reemplazado','cancelado')),
    summary_json TEXT NOT NULL DEFAULT '{}',   -- cifras para buscar sin abrir el resultado completo
    content_sha256 TEXT,                       -- huella del contenido congelado del documento
    created_by   INTEGER NOT NULL REFERENCES users(id),
    created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_documents_type_date ON documents(doc_type, created_at);
CREATE INDEX IF NOT EXISTS idx_documents_parent ON documents(parent_folio);
CREATE INDEX IF NOT EXISTS idx_documents_user ON documents(created_by, created_at);

-- Un documento emitido no se edita: se reemplaza por otro con el mismo parent_folio.
CREATE TRIGGER IF NOT EXISTS documents_inmutables
BEFORE UPDATE OF folio, doc_type, parent_folio, summary_json, content_sha256, created_by, created_at ON documents
BEGIN
    SELECT RAISE(ABORT, 'documento emitido: no se modifica, se reemplaza');
END;
CREATE TRIGGER IF NOT EXISTS documents_sin_borrado
BEFORE DELETE ON documents
BEGIN
    SELECT RAISE(ABORT, 'documento emitido: no se borra, se cancela');
END;

-- ---------------------------------------------------------------- bitácora (sólo agregar)
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    user_id     INTEGER REFERENCES users(id),
    session_id  INTEGER REFERENCES sessions(id),
    action      TEXT NOT NULL,      -- login, logout, crear, editar, borrar, importar, optimizar,
                                    -- asignar, imprimir, exportar, descargar_archivo, consultar_folio
    entity      TEXT NOT NULL,      -- vehicle, operator, instance, guide, run, document, file, setting, user
    entity_id   TEXT,
    folio       TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}',    -- antes/después en ediciones; parámetros al optimizar
    prev_hash   TEXT NOT NULL,                 -- cadena de huellas: detecta registros alterados o faltantes
    hash        TEXT NOT NULL UNIQUE           -- SHA-256(prev_hash | ts | user_id | action | entity | entity_id | folio | detail_json)
);
CREATE INDEX IF NOT EXISTS idx_audit_user_ts ON audit_log(user_id, ts);
CREATE INDEX IF NOT EXISTS idx_audit_folio ON audit_log(folio);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_log(entity, entity_id);

CREATE TRIGGER IF NOT EXISTS audit_sin_editar BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'bitácora de sólo agregar'); END;
CREATE TRIGGER IF NOT EXISTS audit_sin_borrar BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'bitácora de sólo agregar'); END;

-- ---------------------------------------------------------------- archivos
CREATE TABLE IF NOT EXISTS files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    folio       TEXT NOT NULL UNIQUE REFERENCES documents(folio),   -- cada archivo tiene folio ARC
    linked_folio TEXT REFERENCES documents(folio),                  -- documento al que pertenece
    kind        TEXT NOT NULL CHECK (kind IN ('csv_importado','hoja_carga','hoja_descarga','resultado_json','respaldo','adjunto')),
    filename    TEXT NOT NULL,
    mime        TEXT NOT NULL,
    size_bytes  INTEGER NOT NULL,
    sha256      TEXT NOT NULL,
    stored_path TEXT NOT NULL,      -- relativo a la carpeta de datos de LATTIMEX
    created_by  INTEGER NOT NULL REFERENCES users(id),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    archived_at TEXT,               -- archivar oculta; no borra
    archived_by INTEGER REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS idx_files_linked ON files(linked_folio);

-- ---------------------------------------------------------------- asignaciones y avisos
CREATE TABLE IF NOT EXISTS route_assignments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    folio       TEXT NOT NULL REFERENCES documents(folio),          -- A
    run_id      INTEGER NOT NULL REFERENCES planning_runs(id),
    route_no    INTEGER NOT NULL,
    vehicle_id  INTEGER REFERENCES vehicles(id),
    operator_id INTEGER REFERENCES operators(id),
    assigned_by INTEGER NOT NULL REFERENCES users(id),
    assigned_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (folio, route_no)
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ts         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    channel    TEXT NOT NULL CHECK (channel IN ('app', 'ruta')),
    severity   TEXT NOT NULL CHECK (severity IN ('info', 'ok', 'aviso', 'alerta')),
    title      TEXT NOT NULL,
    body       TEXT NOT NULL DEFAULT '',
    folio      TEXT REFERENCES documents(folio),
    route_no   INTEGER,
    vehicle_id INTEGER REFERENCES vehicles(id),
    user_id    INTEGER REFERENCES users(id)   -- NULL: para todos
);
CREATE TABLE IF NOT EXISTS notification_reads (
    notification_id INTEGER NOT NULL REFERENCES notifications(id),
    user_id         INTEGER NOT NULL REFERENCES users(id),
    read_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    PRIMARY KEY (notification_id, user_id)
);

-- Lecturas GPS (formato lattimex.gps.v1, docs/rediseno/API_GPS.md). Sin back-end todavía.
CREATE TABLE IF NOT EXISTS gps_positions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_ref TEXT NOT NULL,
    route_folio TEXT REFERENCES documents(folio),
    ts          TEXT NOT NULL,
    lat REAL NOT NULL, lng REAL NOT NULL,
    speed_kmh REAL, heading_deg REAL, odometer_km REAL,
    event_type TEXT, stop_index INTEGER, guide_code TEXT,
    source     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gps_vehicle_ts ON gps_positions(vehicle_ref, ts);

-- ---------------------------------------------------------------- vistas de consulta
-- Búsqueda por folio con su origen y su autor (la usa la pantalla 05 · Consulta).
CREATE VIEW IF NOT EXISTS v_documentos AS
SELECT d.folio, d.doc_type, d.parent_folio, d.title, d.status, d.created_at,
       u.username AS creado_por, u.display_name AS creado_por_nombre,
       d.instance_id, d.run_id, d.route_no, d.summary_json
FROM documents d JOIN users u ON u.id = d.created_by;

-- Actividad por usuario: quién entró, qué cargó, qué ejecutó.
CREATE VIEW IF NOT EXISTS v_actividad AS
SELECT a.ts, u.username, a.action, a.entity, a.entity_id, a.folio, a.detail_json
FROM audit_log a LEFT JOIN users u ON u.id = a.user_id;
