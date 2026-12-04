"""Usuarios, contraseñas y sesiones de Comercial Planner 2.0.

- Contraseñas con scrypt (sal aleatoria por usuario); nunca se guardan ni se registran en texto.
- La sesión es un token aleatorio que vive en una cookie HttpOnly del navegador; la base guarda sólo su SHA-256.
- 5 intentos fallidos en 15 minutos bloquean el usuario 15 minutos. Cada intento queda en login_attempts.
- Recuperación: con correo saliente configurado por el implementador, se envía un código de 6 dígitos válido 15 minutos;
  sin correo, un administrador restablece la contraseña y el usuario debe cambiarla al entrar.
Roles: implementador (configura el equipo), admin, planeacion, despacho, consulta.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any

ROLES = ("implementador", "admin", "planeacion", "despacho", "consulta")
ROL_TXT = {"implementador": "Implementador", "admin": "Administración", "planeacion": "Planeación", "despacho": "Despacho", "consulta": "Consulta"}
MIN_LARGO = 10
INTENTOS, VENTANA_MIN = 5, 15
SESION_HORAS = 12
N, R, PAR = 2 ** 14, 8, 1


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def cifrar(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=N, r=R, p=PAR, dklen=32)
    return f"scrypt${N}${R}${PAR}${dk.hex()}", salt


def coincide(password: str, guardado: str, salt: str) -> bool:
    try:
        _, n, r, p, hexdk = guardado.split("$")
        dk = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), hexdk)


def validar_password(password: str) -> None:
    if not isinstance(password, str) or len(password) < MIN_LARGO:
        raise ValueError(f"La contraseña debe tener al menos {MIN_LARGO} caracteres")
    if password.isdigit() or password.isalpha():
        raise ValueError("La contraseña debe combinar letras con números o signos")


class Acceso:
    def __init__(self, store):
        self.store = store

    # --- usuarios ------------------------------------------------------------------------------------------------
    def hay_usuarios(self) -> bool:
        with self.store.connect() as con:
            return con.execute("SELECT 1 FROM users WHERE active=1 LIMIT 1").fetchone() is not None

    @staticmethod
    def publico(row) -> dict[str, Any]:
        return {"id": row["id"], "username": row["username"], "name": row["display_name"], "role": row["role"],
                "role_txt": ROL_TXT.get(row["role"], row["role"]), "email": row["email"], "active": bool(row["active"]),
                "must_change": bool(row["must_change"])}

    def usuarios(self) -> list[dict[str, Any]]:
        with self.store.connect() as con:
            return [self.publico(r) for r in con.execute("SELECT * FROM users ORDER BY active DESC, username")]

    def usuario(self, uid: int) -> dict[str, Any]:
        with self.store.connect() as con:
            row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise KeyError("Usuario inexistente")
        return self.publico(row)

    def crear(self, username: str, nombre: str, rol: str, password: str, email: str = "", creado_por: int | None = None,
              must_change: bool = True) -> dict[str, Any]:
        username = (username or "").strip().lower()
        if not username or not all(c.isalnum() or c in "._-" for c in username) or len(username) > 40:
            raise ValueError("Usuario: letras, números, punto, guion o guion bajo (máx. 40)")
        if rol not in ROLES:
            raise ValueError("Rol inválido")
        validar_password(password)
        h, salt = cifrar(password)
        with self.store._lock, self.store.connect() as con:
            if con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                raise ValueError(f"Ya existe el usuario {username}")
            cur = con.execute("INSERT INTO users(username, display_name, role, password_hash, password_salt, email, must_change, created_by)"
                              " VALUES (?,?,?,?,?,?,?,?)", (username, (nombre or username).strip()[:80], rol, h, salt,
                                                            (email or "").strip()[:120], 1 if must_change else 0, creado_por))
            uid = cur.lastrowid
        return self.usuario(uid)

    def editar(self, uid: int, datos: dict[str, Any]) -> dict[str, Any]:
        sets, vals = [], []
        if "name" in datos:
            sets.append("display_name=?"); vals.append(str(datos["name"]).strip()[:80] or "Usuario")
        if "email" in datos:
            sets.append("email=?"); vals.append(str(datos["email"] or "").strip()[:120])
        if "role" in datos:
            if datos["role"] not in ROLES:
                raise ValueError("Rol inválido")
            sets.append("role=?"); vals.append(datos["role"])
        if "active" in datos:
            sets.append("active=?"); vals.append(1 if datos["active"] else 0)
        if datos.get("password"):
            validar_password(datos["password"])
            h, salt = cifrar(datos["password"])
            sets += ["password_hash=?", "password_salt=?", "must_change=1"]; vals += [h, salt]
        if not sets:
            return self.usuario(uid)
        with self.store._lock, self.store.connect() as con:
            if con.execute(f"UPDATE users SET {', '.join(sets)} WHERE id=?", (*vals, uid)).rowcount == 0:
                raise KeyError("Usuario inexistente")
            if "active" in datos and not datos["active"] or datos.get("password"):
                con.execute("UPDATE sessions SET ended_at=?, end_reason='revocada' WHERE user_id=? AND ended_at IS NULL", (_iso(_ahora()), uid))
        return self.usuario(uid)

    # --- entrada, sesiones y contraseñas ------------------------------------------------------------------------
    def entrar(self, username: str, password: str, cliente: str = "") -> tuple[dict[str, Any], str]:
        username = (username or "").strip().lower()
        desde = _iso(_ahora() - timedelta(minutes=VENTANA_MIN))
        # El intento se guarda en su propia transacción: si se lanzara el error dentro, se desharía.
        with self.store._lock, self.store.connect() as con:
            fallos = con.execute("SELECT COUNT(*) FROM login_attempts WHERE username=? AND ok=0 AND ts>=?", (username, desde)).fetchone()[0]
            bloqueado = fallos >= INTENTOS
            row = None if bloqueado else con.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
            ok = bool(row) and coincide(password or "", row["password_hash"], row["password_salt"])
            con.execute("INSERT INTO login_attempts(ts, username, ok, client) VALUES (?,?,?,?)", (_iso(_ahora()), username, int(ok), cliente[:200]))
        if bloqueado:
            raise PermissionError(f"Usuario bloqueado por {VENTANA_MIN} minutos tras {INTENTOS} intentos fallidos")
        if not ok:
            raise PermissionError("Usuario o contraseña incorrectos")
        with self.store._lock, self.store.connect() as con:
            token = secrets.token_urlsafe(32)
            con.execute("INSERT INTO sessions(token_hash, user_id, started_at, last_seen, client) VALUES (?,?,?,?,?)",
                        (hashlib.sha256(token.encode()).hexdigest(), row["id"], _iso(_ahora()), _iso(_ahora()), cliente[:200]))
        return self.publico(row), token

    def sesion(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        th = hashlib.sha256(token.encode()).hexdigest()
        with self.store._lock, self.store.connect() as con:
            row = con.execute("SELECT s.id sid, s.last_seen, u.* FROM sessions s JOIN users u ON u.id=s.user_id "
                              "WHERE s.token_hash=? AND s.ended_at IS NULL AND u.active=1", (th,)).fetchone()
            if row is None:
                return None
            visto = datetime.strptime(row["last_seen"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
            if _ahora() - visto > timedelta(hours=SESION_HORAS):
                con.execute("UPDATE sessions SET ended_at=?, end_reason='expirada' WHERE id=?", (_iso(_ahora()), row["sid"]))
                return None
            if _ahora() - visto > timedelta(minutes=1):
                con.execute("UPDATE sessions SET last_seen=? WHERE id=?", (_iso(_ahora()), row["sid"]))
        return self.publico(row)

    def salir(self, token: str) -> None:
        th = hashlib.sha256((token or "").encode()).hexdigest()
        with self.store._lock, self.store.connect() as con:
            con.execute("UPDATE sessions SET ended_at=?, end_reason='salida' WHERE token_hash=? AND ended_at IS NULL", (_iso(_ahora()), th))

    def cambiar(self, uid: int, actual: str, nueva: str) -> None:
        validar_password(nueva)
        with self.store._lock, self.store.connect() as con:
            row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if row is None or not coincide(actual or "", row["password_hash"], row["password_salt"]):
                raise PermissionError("La contraseña actual no coincide")
            if actual == nueva:
                raise ValueError("La nueva contraseña debe ser distinta")
            h, salt = cifrar(nueva)
            con.execute("UPDATE users SET password_hash=?, password_salt=?, must_change=0 WHERE id=?", (h, salt, uid))

    # --- recuperación por correo ---------------------------------------------------------------------------------
    def pedir_codigo(self, username: str, smtp: dict[str, Any] | None) -> str:
        """Envía un código si el usuario tiene correo y hay correo saliente; la respuesta es igual exista o no el usuario."""
        aviso = "Si el usuario tiene correo registrado, recibirá un código válido por 15 minutos."
        if not smtp or not smtp.get("host"):
            return "Este equipo no tiene correo configurado. Pida a su administrador que restablezca la contraseña."
        username = (username or "").strip().lower()
        with self.store._lock, self.store.connect() as con:
            row = con.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
            if row is None or not row["email"]:
                return aviso
            codigo = f"{secrets.randbelow(10 ** 6):06d}"
            con.execute("UPDATE users SET reset_hash=?, reset_expires=? WHERE id=?",
                        (hashlib.sha256(f"{row['id']}:{codigo}".encode()).hexdigest(), _iso(_ahora() + timedelta(minutes=15)), row["id"]))
        msg = EmailMessage()
        msg["Subject"] = "Código para restablecer su contraseña · Comercial Planner"
        msg["From"] = smtp.get("from") or smtp.get("user")
        msg["To"] = row["email"]
        msg.set_content(f"Hola {row['display_name']}:\n\nSu código es {codigo}. Vence en 15 minutos.\n"
                        "Si usted no lo pidió, ignore este mensaje.\n\nComercial Planner · LATTIMEX")
        with smtplib.SMTP(smtp["host"], int(smtp.get("port", 587)), timeout=20) as s:
            if smtp.get("tls", True):
                s.starttls()
            if smtp.get("user"):
                s.login(smtp["user"], smtp.get("password", ""))
            s.send_message(msg)
        return aviso

    def restablecer(self, username: str, codigo: str, nueva: str) -> None:
        validar_password(nueva)
        username = (username or "").strip().lower()
        with self.store._lock, self.store.connect() as con:
            row = con.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
            valido = bool(row and row["reset_hash"] and row["reset_expires"]) and \
                hmac.compare_digest(hashlib.sha256(f"{row['id']}:{(codigo or '').strip()}".encode()).hexdigest(), row["reset_hash"]) and \
                datetime.strptime(row["reset_expires"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) > _ahora()
            con.execute("INSERT INTO login_attempts(ts, username, ok, client) VALUES (?,?,?,?)", (_iso(_ahora()), username, int(valido), "recuperacion"))
        if not valido:
            raise PermissionError("Código inválido o vencido")
        with self.store._lock, self.store.connect() as con:
            h, salt = cifrar(nueva)
            con.execute("UPDATE users SET password_hash=?, password_salt=?, must_change=0, reset_hash=NULL, reset_expires=NULL WHERE id=?",
                        (h, salt, row["id"]))
            con.execute("UPDATE sessions SET ended_at=?, end_reason='revocada' WHERE user_id=? AND ended_at IS NULL", (_iso(_ahora()), row["id"]))
