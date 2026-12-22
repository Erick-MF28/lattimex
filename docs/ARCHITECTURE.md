# Arquitectura

La versión 2.1.0 usa el motor `lattimex-engine-2.1.0`: SENDA5 (`native/senda5_core.cpp`) sin ventanas de
entrega y con unidades iguales, SENDA-TW (`native/senda_tw_core.cpp`) con ventanas o con flota mixta, y P3L con H4 de respaldo para el acomodo 3D.
[Resultados de SENDA5](SENDA5.md) · [guía de SENDA-TW](../paper/guia_senda_tw.pdf).

*[English version](en/ARCHITECTURE.md)*

Desde la versión 2.0, el Planner (`lattimex/planner_v2/`), el cómputo y los datos viven en la computadora del
usuario: el servidor local entrega la interfaz, pide sesión y guarda todo en SQLite. Ningún servidor de
LATTIMEX recibe direcciones, pedidos, vehículos ni resultados.

```text
Navegador                                   Computadora del usuario (127.0.0.1)
─────────                                   ──────────────────────────────────
Planner (lattimex/planner_v2)               python -m lattimex serve  → lattimex/server.py
   │  mismo origen: http://127.0.0.1:<puerto>         ├── acceso.py   cuentas, roles y sesiones
   │                                                  ├── registro.py folios, documentos y bitácora
   │                                                  ├── store.py    SQLite: flota, operarios, guías,
   └──── fetch + sesión de usuario ──────────────────►│               instancias y corridas
                                                      ├── network.py  red vial: ubicar entregas,
                                                      │               matriz de caminos mínimos, geometrías
                                                      └── Engine      hilo de trabajo (uno a la vez)
                                                            │
                                                            ├── map_preparation.py  matriz vial del trabajo
                                                            └── engine_runtime.solve()
                                                                  ├── ruteo SENDA5 (native/senda5_core.cpp) o SENDA-TW con ventanas o flota mixta (engine/ventanas.py)
                                                                  ├── acomodo 3D P3L (native/p3l.cpp), H4 de respaldo (native/h4.cpp) + verificador estricto
                                                                  ├── R3L (sólo fleet_mode=up_to, instancias pequeñas)
                                                                  ├── mediación con flota fija
                                                                  ├── reparación de la carga (plan_fisico.py, adaptativo.py, reinsert3d.py) y de la jornada (jornada_local.py)
                                                                  ├── cierre del plan (engine/cierre.py)
                                                                  ├── plan de descarga por puertas
                                                                  └── verificación de la solución
```

## Flujo de una optimización

1. El Planner envía `POST /api/engine/v1/solve` con coordenadas, flota, paquetes y restricciones.
2. El servidor valida la solicitud (mismo contrato que usaba producción) y crea un trabajo.
3. `map_preparation` ubica cada punto en la red vial y calcula la matriz de distancias por calle.
4. El motor valida cada ruta según la unidad asignada. Con ventanas, `plan_fisico` intenta traslados e intercambios y verifica horarios, kg, volumen, acomodo y acceso a las puertas. El servidor expande cada tramo sobre la misma red y comprueba los metros, incluido el regreso.
5. El Planner consulta `GET /api/engine/v1/jobs/<id>` hasta que el estado es `done`, dibuja las rutas
   sobre la capa de calles y guarda la corrida en la base local.

## Versiones del motor

En la versión 1.0.0 del repositorio, los módulos de `lattimex/engine/` y `native/` eran byte por byte
los de la versión de producción `lattimex-engine-1.6.0`, para que los resultados del repositorio fueran
los mismos que obtuvieron los usuarios del servicio. La versión 1.1.0 trae el motor
`lattimex-engine-1.7.0`: núcleo SENDA2, acomodador P3L con verificador estricto, R3L y el respaldo del
constructor de flota exacta, medidos en [paper/guia_senda2.pdf](../paper/guia_senda2.pdf). Los fuentes
de 1.0.0 (`senda_core.cpp`, `pack3d.cpp`) siguen en el repositorio sin cambios y el motor los usa como
respaldo. La versión 1.2.0 trae el motor `lattimex-engine-1.8.0`: el núcleo SENDA3
(`senda3_core.cpp`), que con menos de 125 nodos corre SENDA2 y desde 125 un bucle de cadenas vecinas,
medido en [paper/guia_senda3.pdf](../paper/guia_senda3.pdf); `senda2_core.cpp` sigue en el repositorio
sin cambios. El servidor local importa el motor sin cambios (`lattimex.native.configure()` expone las
bibliotecas mediante `LATTIMEX_CORE5`, `LATTIMEX_CORE3`, `LATTIMEX_CORE2`, `LATTIMEX_CORE`, `LATTIMEX_P3L` y
`LATTIMEX_PACK3D`).

## Mapas

`lattimex/maps.py` construye dos archivos desde un extracto de OpenStreetMap: el grafo que usa el
motor (EPSG:6372, peso = metros) y la capa de calles (`lattimex.roads.v1`), que el Planner dibuja cuando
no puede cargar las teselas de OpenStreetMap. Ver [MAPS.md](MAPS.md).

## Límites actuales

- La proyección EPSG:6372 está pensada para México; en otros países funciona, pero con más
  distorsión en distancias largas.
- El grafo dirigido respeta el sentido de las vías. Las restricciones de giro y el tráfico en vivo quedan fuera del modelo.
- Un trabajo a la vez; hasta 1000 puntos por corrida y 300 s de cómputo.
