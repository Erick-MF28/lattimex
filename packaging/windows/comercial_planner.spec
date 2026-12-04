# -*- mode: python ; coding: utf-8 -*-
# PyInstaller · Comercial Planner 2.0: Python, motor compilado (SENDA5, SENDA-TW, P3L, H4), servidor y Planner v2.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parents[1]
PKG = ROOT / "lattimex"

datas = [(str(p), "lattimex/engine") for p in (PKG / "engine").glob("*.py")]
datas += [(str(p), "lattimex/_native") for p in (PKG / "_native").glob("*.dll")]
datas += [(str(p), "lattimex/assets") for p in (PKG / "assets").iterdir()]
datas += [(str(PKG / "esquema_auditoria.sql"), "lattimex")]
for p in (PKG / "planner_v2").rglob("*"):           # el Planner se sirve desde el propio servidor local
    if p.is_file():
        datas.append((str(p), str(Path("lattimex/planner_v2") / p.parent.relative_to(PKG / "planner_v2"))))

ENGINE_IMPORTS = ["array", "collections", "copy", "ctypes", "dataclasses", "hashlib", "itertools", "json",
                  "math", "pickle", "random", "statistics", "networkx", "numpy", "pyproj", "scipy.sparse",
                  "scipy.sparse.csgraph"]
hiddenimports = (collect_submodules("lattimex", filter=lambda name: not name.startswith("lattimex.engine")) + collect_submodules("scipy.sparse.csgraph")
                 + collect_submodules("networkx") + ENGINE_IMPORTS
                 + ["tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"])

a = Analysis([str(Path(SPECPATH) / "lattimex_app.py")], pathex=[str(ROOT)], datas=datas,
             hiddenimports=hiddenimports, excludes=["matplotlib", "pytest", "IPython"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ComercialPlanner", console=False,
          icon=str(PKG / "assets" / "lattimex.ico"), version=None)
coll = COLLECT(exe, a.binaries, a.datas, name="ComercialPlanner")
