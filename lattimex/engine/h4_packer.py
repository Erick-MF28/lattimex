"""Empacador H4 (Comercial Planner v2.0): búsqueda en profundidad con posiciones alineadas y orden «frente mínimo».

Evaluado el 21-nov-2026 (reserva Krebs–Ehmke–Koch, 600 instancias, 7.747 tours: 83,75 % de acomodos
válidos en 50 ms contra 52,51 % de P3L, 0 inválidos) y adoptado como empacador de referencia el 22-nov. Misma
interfaz C que P3L (`p3l_pack`) y la misma salida que `p3l_packer.pack`, para usarlo como segundo intento cuando
P3L no coloca todo. Fuente: native/h4.cpp (opciones del contrato fijas). La biblioteca se ubica con LATTIMEX_H4."""
from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path

from p3l_packer import VARIANT_FLAGS, SUPPORT_ALPHA

H4_FLAGS = 10            # flags del contrato
_D = ctypes.POINTER(ctypes.c_double)
_I = ctypes.POINTER(ctypes.c_int32)
_B = ctypes.POINTER(ctypes.c_uint8)
_FN = None
_PATH = os.environ.get("LATTIMEX_H4")
if _PATH and Path(_PATH).exists():
    _lib = ctypes.CDLL(_PATH)
    _FN = _lib.p3l_pack
    _FN.restype = ctypes.c_int
    _FN.argtypes = [ctypes.c_int, _D, _I, _B, _B, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_int,
                    ctypes.c_double, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_double,
                    ctypes.c_uint32, _D, _D, _B, _D]
AVAILABLE = _FN is not None


def pack(items: list[dict], cargo, variant: str, *, time_ms: float = 50.0, max_iters: int = 2000, seed: int = 1,
         alpha: float = SUPPORT_ALPHA):
    """items: [{'id', 'dims', 'rank', 'fragile', 'rot'?}]. Devuelve (todas_colocadas, [{'id','x','y','z','l','w','h'}])."""
    if _FN is None:
        raise RuntimeError("H4 no está compilado: ejecute `python -m lattimex build`")
    n = len(items)
    sup, fra, lifo = VARIANT_FLAGS[variant]
    arr = lambda t, v: (t * max(1, len(v)))(*v)
    dims = arr(ctypes.c_double, [float(d) for it in items for d in it["dims"]])
    rank = arr(ctypes.c_int32, [int(it["rank"]) for it in items])
    frag = arr(ctypes.c_uint8, [1 if it.get("fragile") else 0 for it in items])
    rot = arr(ctypes.c_uint8, [1 if it.get("rot", True) else 0 for it in items])
    pos = (ctypes.c_double * (3 * n + 3))()
    od = (ctypes.c_double * (3 * n + 3))()
    placed = (ctypes.c_uint8 * (n + 1))()
    stats = (ctypes.c_double * 3)()
    ok = _FN(n, dims, rank, frag, rot, float(cargo[0]), float(cargo[1]), float(cargo[2]), sup, alpha, fra, lifo,
             H4_FLAGS, int(max_iters), float(time_ms), int(seed) & 0xFFFFFFFF, pos, od, placed, stats)
    out = [{"id": items[i]["id"], "x": pos[3 * i], "y": pos[3 * i + 1], "z": pos[3 * i + 2],
            "l": od[3 * i], "w": od[3 * i + 1], "h": od[3 * i + 2]} for i in range(n) if placed[i]]
    return bool(ok), out
