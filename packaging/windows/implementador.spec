# -*- mode: python ; coding: utf-8 -*-
# PyInstaller · herramienta del implementador (consola). Va en la USB del implementador, no en el instalador del cliente.
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parents[1]
PKG = ROOT / "lattimex"
datas = [(str(PKG / "esquema_auditoria.sql"), "lattimex"),
         (str(ROOT / "herramientas" / "LEEME.md"), "."), (str(ROOT / "docs" / "ESPECIFICACION_IMAGENES.md"), "."),
         (str(ROOT / "herramientas" / "plantillas" / "vehiculos.csv"), "plantillas"),
         (str(ROOT / "herramientas" / "plantillas" / "operarios.csv"), "plantillas"),
         (str(ROOT / "herramientas" / "plantillas" / "cedis.csv"), "plantillas"),
         (str(ROOT / "herramientas" / "PROMPT_IMAGEN_UNIDAD.md"), "."), (str(ROOT / "docs" / "ESPECIFICACION_MODELO_3D.md"), ".")]
# «inicial» abre la base directamente: sólo necesita store, registro y acceso (sin motor).
a = Analysis([str(ROOT / "herramientas" / "implementador.py")], pathex=[str(ROOT), str(ROOT / "herramientas")], datas=datas,
             hiddenimports=["lattimex.store", "lattimex.registro", "lattimex.acceso", "lattimex.fuel"],
             excludes=["matplotlib", "pytest", "IPython", "numpy", "scipy", "networkx", "pyproj", "tkinter", "lattimex.engine"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="implementador", console=True, icon=str(PKG / "assets" / "lattimex.ico"))
coll = COLLECT(exe, a.binaries, a.datas, name="implementador")
