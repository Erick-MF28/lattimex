# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""Compilación y localización de las bibliotecas nativas del motor.

Los núcleos de ruteo (native/senda5_core.cpp, por omisión desde 1.3.0, con reloj corregido;
native/senda3_core.cpp, el de 1.2.0: SENDA2 con el bucle de cadenas
vecinas desde 125 nodos; native/senda2_core.cpp, el de 1.1.0; y native/senda_core.cpp, el de 1.0.0) y
los acomodadores 3D (native/p3l.cpp, por omisión desde 1.1.0, y
native/pack3d.cpp) se compilan en la computadora del usuario. Se usa, en este orden:
  1. el compilador indicado en la variable CXX,
  2. g++ o clang++ del sistema,
  3. el compilador zig distribuido por PyPI (`pip install ziglang`), útil en Windows
     cuando no hay Visual Studio ni MinGW.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NATIVE_SRC = ROOT / "native"
NATIVE_DIR = Path(__file__).resolve().parent / "_native"
ENGINE_DIR = Path(__file__).resolve().parent / "engine"

SUFFIX = {"Windows": ".dll", "Darwin": ".dylib"}.get(platform.system(), ".so")
CORE_LIB = NATIVE_DIR / f"libsenda{SUFFIX}"
CORE2_LIB = NATIVE_DIR / f"libsenda2{SUFFIX}"
CORE3_LIB = NATIVE_DIR / f"libsenda3{SUFFIX}"
CORE5_LIB = NATIVE_DIR / f"libsenda5{SUFFIX}"
PACK_LIB = NATIVE_DIR / f"liblattimex_pack3d{SUFFIX}"
P3L_LIB = NATIVE_DIR / f"liblattimex_p3l{SUFFIX}"
# Comercial Planner v2.0: núcleo con ventanas de tiempo (SENDA-TW2) y empacador H4.
TW_LIB = NATIVE_DIR / f"libsenda_tw{SUFFIX}"
H4_LIB = NATIVE_DIR / f"liblattimex_h4{SUFFIX}"
INSERT_LIB = NATIVE_DIR / f"liblattimex_reinsert3d{SUFFIX}"
TARGETS = ((NATIVE_SRC / "reinsert3d.cpp", INSERT_LIB), (NATIVE_SRC / "senda5_core.cpp", CORE5_LIB), (NATIVE_SRC / "senda3_core.cpp", CORE3_LIB), (NATIVE_SRC / "senda2_core.cpp", CORE2_LIB),
           (NATIVE_SRC / "senda_core.cpp", CORE_LIB),
           (NATIVE_SRC / "pack3d.cpp", PACK_LIB), (NATIVE_SRC / "p3l.cpp", P3L_LIB),
           (NATIVE_SRC / "senda_tw_core.cpp", TW_LIB), (NATIVE_SRC / "h4.cpp", H4_LIB))


def _compiler() -> list[str]:
    if os.environ.get("CXX"):
        return os.environ["CXX"].split()
    for name in ("g++", "clang++"):
        if shutil.which(name):
            return [name]
    try:
        import ziglang  # noqa: F401,PLC0415
        return [sys.executable, "-m", "ziglang", "c++"]
    except ImportError as exc:
        raise RuntimeError(
            "No se encontró un compilador de C++. Instale g++/clang++ o ejecute "
            "`pip install ziglang` y vuelva a intentar."
        ) from exc


def build(verbose: bool = True) -> list[Path]:
    """Compila las bibliotecas nativas en lattimex/_native/."""
    NATIVE_DIR.mkdir(parents=True, exist_ok=True)
    cxx = _compiler()
    zig = "ziglang" in " ".join(cxx)
    flags = ["-O3", "-std=c++17", "-shared", "-Wno-nullability-completeness" if zig else "-Wall"]
    if platform.system() != "Windows":
        flags += ["-fPIC", "-pthread"]
    elif zig:
        flags += ["-target", "x86_64-windows-gnu"]
    elif "g++" in os.path.basename(cxx[0]).lower():
        # MinGW: sin esto la DLL depende de libstdc++-6.dll y libgcc_s_seh-1.dll, que Python 3.8+
        # no busca en el PATH, y el motor no carga ("Could not find module ... or one of its
        # dependencies"). Enlazar el runtime de GCC dentro de la DLL la deja autónoma.
        flags += ["-static", "-static-libgcc", "-static-libstdc++"]
    built = []
    for source, target in TARGETS:
        cmd = [*cxx, *flags, "-o", str(target), str(source)]
        if verbose:
            print("compilando", source.name, "->", target.name)
        subprocess.run(cmd, check=True, cwd=NATIVE_DIR)
        built.append(target)
    for extra in NATIVE_DIR.glob("*.pdb"):
        extra.unlink()
    for extra in NATIVE_DIR.glob("*.lib"):
        extra.unlink()
    return built


def configure() -> None:
    """Expone el motor a Python: rutas de las bibliotecas y módulos del motor.

    Los módulos de lattimex/engine se conservan idénticos a los de producción y
    se importan por nombre (import engine_runtime), por eso se agregan a sys.path.
    """
    if str(ENGINE_DIR) not in sys.path:
        sys.path.insert(0, str(ENGINE_DIR))
    if CORE_LIB.exists():
        os.environ.setdefault("LATTIMEX_CORE", str(CORE_LIB))
    if CORE2_LIB.exists():
        os.environ.setdefault("LATTIMEX_CORE2", str(CORE2_LIB))
    if CORE3_LIB.exists():
        os.environ.setdefault("LATTIMEX_CORE3", str(CORE3_LIB))
    if CORE5_LIB.exists():
        os.environ.setdefault("LATTIMEX_CORE5", str(CORE5_LIB))
    if PACK_LIB.exists():
        os.environ.setdefault("LATTIMEX_PACK3D", str(PACK_LIB))
    if P3L_LIB.exists():
        os.environ.setdefault("LATTIMEX_P3L", str(P3L_LIB))
    if TW_LIB.exists():
        os.environ.setdefault("LATTIMEX_TW", str(TW_LIB))
    if H4_LIB.exists():
        os.environ.setdefault("LATTIMEX_H4", str(H4_LIB))


def status() -> dict:
    return {
        "platform": f"{platform.system()} {platform.machine()}",
        "python": sys.version.split()[0],
        "core": str(CORE5_LIB) if CORE5_LIB.exists() else None,
        "core_1_2": str(CORE3_LIB) if CORE3_LIB.exists() else None,
        "core_1_1": str(CORE2_LIB) if CORE2_LIB.exists() else None,
        "core_1_0": str(CORE_LIB) if CORE_LIB.exists() else None,
        "p3l": str(P3L_LIB) if P3L_LIB.exists() else None,
        "pack3d": str(PACK_LIB) if PACK_LIB.exists() else None,
        "ventanas": str(TW_LIB) if TW_LIB.exists() else None,
        "h4": str(H4_LIB) if H4_LIB.exists() else None,
    }
