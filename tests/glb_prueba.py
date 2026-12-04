"""GLB de prueba para las pruebas de modelo 3D (pickup con caja hecha de cajas y cilindros), en metros, Y arriba, frente hacia +Z."""
import json, math, struct, sys


def caja(x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    caras = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    pos, nor, idx = [], [], []
    normales = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]
    for c, n in zip(caras, normales):
        b = len(pos)
        pos += [v[i] for i in c]
        nor += [n] * 4
        idx += [b, b + 1, b + 2, b, b + 2, b + 3]
    return pos, nor, idx


def cilindro_x(cx, cy, cz, r, ancho, s=24):          # eje a lo largo de X (llanta)
    pos, nor, idx = [], [], []
    for i in range(s):
        a0, a1 = 2 * math.pi * i / s, 2 * math.pi * (i + 1) / s
        for a in (a0, a1):
            for x in (cx - ancho / 2, cx + ancho / 2):
                pos.append((x, cy + r * math.sin(a), cz + r * math.cos(a)))
                nor.append((0, math.sin(a), math.cos(a)))
        b = len(pos) - 4
        idx += [b, b + 2, b + 3, b, b + 3, b + 1]
    for x, nx in ((cx - ancho / 2, -1), (cx + ancho / 2, 1)):
        c = len(pos)
        pos.append((x, cy, cz)); nor.append((nx, 0, 0))
        for i in range(s + 1):
            a = 2 * math.pi * i / s
            pos.append((x, cy + r * math.sin(a), cz + r * math.cos(a))); nor.append((nx, 0, 0))
        for i in range(s):
            idx += [c, c + 1 + i, c + 2 + i] if nx > 0 else [c, c + 2 + i, c + 1 + i]
    return pos, nor, idx


def glb(piezas, escala=1.0, eje_largo="z"):
    gltf = {"asset": {"version": "2.0", "generator": "prueba LATTIMEX"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
            "materials": [], "accessors": [], "bufferViews": [], "buffers": []}
    binario = bytearray()
    for k, ((pos, nor, idx), color) in enumerate(piezas):
        if eje_largo == "x":
            pos = [(z, y, x) for x, y, z in pos]; nor = [(z, y, x) for x, y, z in nor]
        pos = [(x * escala, y * escala, z * escala) for x, y, z in pos]
        base = len(gltf["accessors"])
        for datos, tipo, comp in ((pos, "VEC3", 5126), (nor, "VEC3", 5126)):
            off = len(binario)
            for p in datos:
                binario += struct.pack("<3f", *p)
            gltf["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(binario) - off, "target": 34962})
            acc = {"bufferView": len(gltf["bufferViews"]) - 1, "componentType": comp, "count": len(datos), "type": tipo}
            if datos is pos:
                acc["min"] = [min(p[i] for p in pos) for i in range(3)]; acc["max"] = [max(p[i] for p in pos) for i in range(3)]
            gltf["accessors"].append(acc)
        off = len(binario)
        for i in idx:
            binario += struct.pack("<I", i)
        while len(binario) % 4:
            binario += b"\0"
        gltf["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(idx) * 4, "target": 34963})
        gltf["accessors"].append({"bufferView": len(gltf["bufferViews"]) - 1, "componentType": 5125, "count": len(idx), "type": "SCALAR"})
        gltf["materials"].append({"pbrMetallicRoughness": {"baseColorFactor": list(color) + [1], "metallicFactor": 0.1, "roughnessFactor": 0.6}})
        gltf["meshes"].append({"primitives": [{"attributes": {"POSITION": base, "NORMAL": base + 1}, "indices": base + 2, "material": k}]})
        gltf["nodes"].append({"mesh": k}); gltf["scenes"][0]["nodes"].append(k)
    gltf["buffers"].append({"byteLength": len(binario)})
    j = json.dumps(gltf).encode()
    j += b" " * (-len(j) % 4)
    total = 12 + 8 + len(j) + 8 + len(binario)
    return struct.pack("<III", 0x46546C67, 2, total) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(binario), 0x004E4942) + bytes(binario)


def pickup(escala=1.0, eje_largo="z"):
    blanco, gris, negro, vidrio, aluminio = (0.92, 0.93, 0.95), (0.8, 0.82, 0.85), (0.1, 0.1, 0.12), (0.15, 0.2, 0.28), (0.75, 0.76, 0.78)
    W = 1.85
    p = [(caja(-W / 2, W / 2, 0.45, 1.0, 0.0, 1.8), blanco),                     # batea (z: 0 atrás → 5.26 frente)
         (caja(-W / 2, W / 2, 0.45, 1.05, 3.6, 5.26 - 2.63 + 2.63), blanco),     # cofre
         (caja(-W / 2 + 0.02, W / 2 - 0.02, 1.0, 1.82, 1.75, 3.7), blanco),       # cabina
         (caja(-W / 2 + 0.01, W / 2 - 0.01, 1.2, 1.7, 3.1, 3.72), vidrio),        # parabrisas/ventanas
         (caja(-0.55, 0.55, 0.86, 3.0, -0.25, 1.75), aluminio),                    # caja de carga 2.0 × 1.0 × 2.0 (sobresale atrás)
         (caja(-W / 2 - 0.02, W / 2 + 0.02, 0.35, 0.6, 5.2, 5.3), negro)]          # defensa
    for z in (0.95, 4.1):
        for x in (-W / 2 + 0.15, W / 2 - 0.15):
            p.append((cilindro_x(x, 0.38, z, 0.38, 0.27), negro))
    return glb(p, escala, eje_largo)


if __name__ == "__main__":
    open(sys.argv[1], "wb").write(pickup())
    print(sys.argv[1])
