# Algoritmos para estudio

*[English version](en/ALGORITHMS.md)*

El Planner usa los núcleos más recientes, pero el repositorio conserva **todos los algoritmos puros**, cada
uno en un solo archivo de C++ sin dependencias, con su explicación y sus resultados. Se pueden compilar, leer,
correr y comparar por separado, sin el Planner, el mapa ni el servidor.

```bash
python -m pip install -r requirements.txt
python -m lattimex build          # compila los núcleos de esta página
```

## Ruteo

| Algoritmo | Problema | Fuente | Explicación y resultados | Cómo correrlo solo |
|---|---|---|---|---|
| **SENDA** (1.0.0) | CVRP | [`native/senda_core.cpp`](../native/senda_core.cpp) | [Guía 1](../paper/guia_senda.pdf) | `python -m lattimex cvrp X-n101-k25.vrp --router senda` |
| **SENDA2** (1.1.0) | CVRP | [`native/senda2_core.cpp`](../native/senda2_core.cpp) | [Guía 2](../paper/guia_senda2.pdf) | `... --router senda2` |
| **SENDA3** (1.2.0) | CVRP | [`native/senda3_core.cpp`](../native/senda3_core.cpp) | [Guía 3](../paper/guia_senda3.pdf) | `... --router senda3 --puro` |
| **SENDA5** (1.3.0, en el Planner) | CVRP | [`native/senda5_core.cpp`](../native/senda5_core.cpp) | [SENDA5.md](SENDA5.md) | `... --router senda5 --puro` |
| **SENDA-TW2** (2.0, en el Planner) | VRPTW | [`native/senda_tw_core.cpp`](../native/senda_tw_core.cpp) | [Guía 4](../paper/guia_senda_tw.pdf) | `python -m lattimex vrptw C101.txt --time 10` |

- **Sin `--puro`**, `senda3` y `senda5` usan el selector medido: con menos de 125 nodos corren SENDA2. Con
  `--puro` corren siempre su propio bucle, para compararlos en cualquier tamaño. La salida dice qué núcleo
  corrió (`"core": "s5"`, `"s3"` o `"senda2"`).
- Cada fuente empieza con una cabecera que explica el algoritmo y lo que cambió frente al anterior. Se leen
  en orden: SENDA → SENDA2 → SENDA3 → SENDA5 → SENDA-TW.
- Las instancias de CVRPLIB (`.vrp`) y de Solomon y Gehring-Homberger (`.txt`) se descargan de sus sitios
  públicos; el repositorio no las incluye. `--bks` imprime la brecha contra la mejor solución conocida.
- Desde 2.0.13 SENDA5 corrige la restauración descrita para SENDA-TW en la [guía 4](../paper/guia_senda_tw.pdf). Primero se borran los índices de todas las rutas modificadas y después se reconstruyen. Las cifras publicadas corresponden a versiones anteriores.
- En CVRP, `--reloj-completo` compensa la reserva interna del 20 % y deja margen al cierre. En TW se descuenta la preparación antes de entrar a C++. Revise el tiempo medido y `budget_exceeded` al comparar variantes.

## Acomodo 3D

| Algoritmo | Qué hace | Fuente | Explicación | Cómo correrlo solo |
|---|---|---|---|---|
| **Puntos extremos** (1.0.0) | Empacador de respaldo; traducción exacta del de Python | [`native/pack3d.cpp`](../native/pack3d.cpp) · [`engine/loading3d.py`](../lattimex/engine/loading3d.py) | [Guía 1](../paper/guia_senda.pdf) | (lo usa el motor) |
| **P3L** (1.1.0) | Acomodo con soporte, fragilidad y orden de descarga (LIFO) de Gendreau et al. | [`native/p3l.cpp`](../native/p3l.cpp) | [Guía 2](../paper/guia_senda2.pdf), sección 3 | `python -m lattimex pack cajas.json` |
| **H4** (2.0) | Búsqueda en profundidad con posiciones alineadas; segundo intento del Planner | [`native/h4.cpp`](../native/h4.cpp) | Cabecera de la fuente | `python -m lattimex pack cajas.json --empacador h4` |

Formato de `cajas.json` (medidas en cm; `stop` 1 = primera entrega; `constraints` elige qué restricciones aplicar):

```json
{"cargo_cm": [300, 180, 180],
 "constraints": {"support": true, "fragility": true, "lifo": true},
 "items": [{"id": "c1", "dims_cm": [40, 30, 30], "stop": 1, "fragile": false}]}
```

El verificador `p3l_packer.verify` revisa cualquier acomodo con la misma semántica que el validador público de
Krebs et al.

## Cómo repara y mejora un plan el Planner (2.1)

El ruteo propone y el acomodo 3D decide. Entre ambos, el Planner aplica estos pasos dentro del límite de tiempo de la solicitud:

| Paso | Qué hace | Fuente |
|---|---|---|
| **Reparación de la carga** | Si una ruta no cabe, prueba el sentido inverso, traslada o intercambia entregas y, si hace falta, busca por bisección cuántas sacar y dónde colocarlas | [`engine/plan_fisico.py`](../lattimex/engine/plan_fisico.py) |
| **Reinserción 3D** | Con piezas largas, propone repartos completos que consideran la carga desde el principio. La propuesta nunca autoriza el despacho: todo se vuelve a acomodar y verificar | [`native/reinsert3d.cpp`](../native/reinsert3d.cpp) · [`engine/reinsert3d.py`](../lattimex/engine/reinsert3d.py) |
| **Jornada** | Sin ventanas, si una ruta vuelve tarde mueve pocas entregas antes de rehacer todo el reparto | [`engine/jornada_local.py`](../lattimex/engine/jornada_local.py) |
| **Cierre del plan** | Con un plan que ya se puede despachar, quita kilómetros sin cambiar el servicio, sin retrasar el último regreso y sin pedir más movimientos de carga | [`engine/cierre.py`](../lattimex/engine/cierre.py) |

Cada paso se puede apagar para estudiarlo con el campo `adaptive` de la [API local](API_LOCAL.md).

## Desde Python

```python
from lattimex import native, cvrp, vrptw
native.configure()
res = cvrp.solve(cvrp.read_cvrplib("X-n101-k25.vrp"), time_sec=4, router="senda3", puro=True)
res = vrptw.solve(vrptw.read_solomon("C101.txt"), time_sec=10)
print(res["cost"], res["verified"])
```

Cada resultado se revisa en Python con un verificador independiente del núcleo (cobertura, capacidad, flota y,
con ventanas, horario).

## Licencia

El código es MIT: puede estudiarlo, modificarlo y usarlo en otros proyectos conservando el aviso de
[LICENSE](../LICENSE). Si lo usa en un trabajo académico, cítelo con [CITATION.cff](../CITATION.cff).
