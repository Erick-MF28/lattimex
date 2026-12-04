"""Servidor real del Planner sobre una carpeta TEMPORAL con un mapa sintético (cuadrícula de calles en Querétaro) y una
cuenta de prueba. Lo lanza tests/ui/flujo_ui.mjs; imprime «LISTO <puerto> <carpeta>» y atiende hasta que lo maten.
Nunca toca la carpeta de datos del Planner instalado."""
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))
from lattimex import maps, server  # noqa: E402
import test_local_api as base  # noqa: E402

tmp = tempfile.mkdtemp(prefix="lattimex_ui_")
data = Path(tmp)
base.synthetic_osm(data / "grid.osm", size=18)
maps.build_map(data / "grid.osm", "grid", data / "maps")
httpd = server.serve(data, 0, None, ())
server.Handler.acceso.crear("ui.prueba", "UI prueba", "implementador", "clave-de-prueba-2026", must_change=False)
print("LISTO", httpd.server_address[1], tmp, flush=True)
httpd.serve_forever()
