# Copyright (c) 2026 LATTIMEX. Licencia MIT (ver LICENSE).
"""Validación del modelo 3D de una unidad: glTF 2.0 binario (.glb), autocontenido.

El modelo lo hace el implementador con la herramienta que prefiera (ver docs/ESPECIFICACION_MODELO_3D.md). El Planner
lo muestra en Flota con <model-viewer> sin internet, así que aquí se rechaza lo que no se podría abrir así:
- un archivo que no sea GLB versión 2 bien formado;
- recursos externos (buffers o texturas con «uri» que no sea data:);
- extensiones obligatorias cuyos decodificadores se descargan de internet (Draco, Meshopt, KTX2/Basis).

También se mide la caja que ocupa la geometría (con las transformaciones de la escena), para avisar si el modelo
parece estar en centímetros, acostado o con el largo de lado, y si es demasiado pesado. Los avisos no impiden cargarlo.
"""
from __future__ import annotations

import json
import math
import struct
from typing import Any

MAX_BYTES = 15 * 1024 * 1024
TRIANGULOS_RECOMENDADOS = 150_000
TRIANGULOS_MAX = 500_000
PROHIBIDAS = {"KHR_draco_mesh_compression": "compresión Draco", "EXT_meshopt_compression": "compresión Meshopt",
              "KHR_texture_basisu": "texturas KTX2/Basis"}
COMPONENTES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def _mat_mul(a: list[float], b: list[float]) -> list[float]:          # matrices 4×4 por columnas (como glTF)
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def _trs(n: dict) -> list[float]:
    if "matrix" in n:
        return [float(x) for x in n["matrix"]]
    tx, ty, tz = n.get("translation", (0, 0, 0))
    qx, qy, qz, qw = n.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = n.get("scale", (1, 1, 1))
    r = [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qz * qw), 2 * (qx * qz - qy * qw), 0,
         2 * (qx * qy - qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz + qx * qw), 0,
         2 * (qx * qz + qy * qw), 2 * (qy * qz - qx * qw), 1 - 2 * (qx * qx + qy * qy), 0, 0, 0, 0, 1]
    for c, s in enumerate((sx, sy, sz)):
        for k in range(3):
            r[c * 4 + k] *= s
    r[12], r[13], r[14] = tx, ty, tz
    return r


def validar_glb(datos: bytes) -> dict[str, Any]:
    """Devuelve {bytes, triangulos, medidas_m: [x, y, z], avisos}. Lanza ValueError si no se puede usar."""
    if len(datos) > MAX_BYTES:
        raise ValueError(f"El modelo pesa {len(datos) / 1048576:.1f} MB; el máximo es {MAX_BYTES // 1048576} MB")
    if len(datos) < 20 or datos[:4] != b"glTF":
        raise ValueError("El archivo no es un modelo GLB (glTF 2.0 binario). Exporte a .glb; .gltf con archivos aparte, .obj, .fbx o .stl no se aceptan")
    version, largo = struct.unpack_from("<II", datos, 4)
    if version != 2:
        raise ValueError(f"GLB versión {version}: se requiere glTF 2.0")
    if largo != len(datos):
        raise ValueError("El GLB está incompleto o dañado (el tamaño no coincide con su encabezado)")
    pos, gltf, binario = 12, None, b""
    while pos + 8 <= len(datos):
        tam, tipo = struct.unpack_from("<II", datos, pos)
        cuerpo = datos[pos + 8:pos + 8 + tam]
        if tipo == 0x4E4F534A:          # JSON
            try:
                gltf = json.loads(cuerpo.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise ValueError("El GLB está dañado: su descripción JSON no se puede leer") from None
        elif tipo == 0x004E4942:        # BIN
            binario = cuerpo
        pos += 8 + tam
    if not isinstance(gltf, dict):
        raise ValueError("El GLB no tiene descripción JSON")
    if not str((gltf.get("asset") or {}).get("version", "")).startswith("2."):
        raise ValueError("El modelo no es glTF 2.0")
    requeridas = set(gltf.get("extensionsRequired") or [])
    malas = [PROHIBIDAS[e] for e in requeridas if e in PROHIBIDAS]
    if malas:
        raise ValueError(f"El modelo usa {', '.join(malas)}, que necesita internet para abrirse. Expórtelo sin compresión")
    for clave, nombre in (("buffers", "datos"), ("images", "texturas")):
        for item in gltf.get(clave) or []:
            uri = item.get("uri")
            if uri and not str(uri).startswith("data:"):
                raise ValueError(f"El modelo hace referencia a {nombre} en archivos aparte ({uri}). Exporte todo dentro del .glb")
    if not gltf.get("meshes"):
        raise ValueError("El modelo no tiene geometría")
    avisos: list[str] = []
    accesores = gltf.get("accessors") or []
    # triángulos y caja envolvente en el espacio de la escena
    tris = 0
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    nodos = gltf.get("nodes") or []

    def recorrer(i: int, padre: list[float], prof: int = 0) -> None:
        nonlocal tris
        if prof > 64 or not 0 <= i < len(nodos):
            return
        n = nodos[i]
        m = _mat_mul(padre, _trs(n))
        if "mesh" in n:
            for prim in (gltf["meshes"][n["mesh"]].get("primitives") or []):
                pa = (prim.get("attributes") or {}).get("POSITION")
                if pa is None or pa >= len(accesores):
                    continue
                acc = accesores[pa]
                idx = prim.get("indices")
                cuenta = accesores[idx]["count"] if idx is not None and idx < len(accesores) else acc.get("count", 0)
                if prim.get("mode", 4) == 4:
                    tris += cuenta // 3
                mn, mx = acc.get("min"), acc.get("max")
                if not (mn and mx and len(mn) == 3):
                    continue
                for x in (mn[0], mx[0]):
                    for y in (mn[1], mx[1]):
                        for z in (mn[2], mx[2]):
                            p = [m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
                                 m[2] * x + m[6] * y + m[10] * z + m[14]]
                            for k in range(3):
                                lo[k], hi[k] = min(lo[k], p[k]), max(hi[k], p[k])
        for h in n.get("children") or []:
            recorrer(h, m, prof + 1)

    escenas = gltf.get("scenes") or [{"nodes": list(range(len(nodos)))}]
    escena = escenas[gltf.get("scene", 0)] if gltf.get("scene", 0) < len(escenas) else escenas[0]
    identidad = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
    for raiz in escena.get("nodes") or []:
        recorrer(raiz, identidad)
    if tris > TRIANGULOS_MAX:
        raise ValueError(f"El modelo tiene {tris:,} triángulos; el máximo es {TRIANGULOS_MAX:,} (recomendado {TRIANGULOS_RECOMENDADOS:,})")
    if tris > TRIANGULOS_RECOMENDADOS:
        avisos.append(f"{tris:,} triángulos: puede girar lento en equipos sencillos (recomendado hasta {TRIANGULOS_RECOMENDADOS:,})")
    medidas = None
    if all(math.isfinite(v) for v in lo + hi):
        dx, dy, dz = (hi[k] - lo[k] for k in range(3))
        medidas = [round(dx, 3), round(dy, 3), round(dz, 3)]
        mayor = max(medidas)
        if mayor > 40:
            avisos.append(f"Mide {mayor:,.0f} unidades de largo: parece estar en centímetros o milímetros; glTF usa metros")
        elif mayor < 1:
            avisos.append(f"Mide {mayor:.2f} m de largo: parece estar a escala reducida; use la medida real en metros")
        if dy > max(dx, dz):
            avisos.append("Es más alto que largo: puede estar acostado (glTF usa Y hacia arriba)")
        elif dx > dz * 1.15:
            avisos.append("El largo va sobre el eje X: el frente debe mirar hacia +Z (el visor lo mostrará de costado)")
        if lo[1] < -0.05 or lo[1] > 0.3:
            avisos.append(f"Las llantas no tocan el piso en Y = 0 (la parte más baja está en {lo[1]:.2f} m)")
    if binario and not gltf.get("buffers"):
        avisos.append("El GLB trae datos binarios que no usa")
    return {"bytes": len(datos), "triangulos": tris, "medidas_m": medidas, "avisos": avisos}
