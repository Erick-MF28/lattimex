# Architecture

Version 2.1.0 uses engine `lattimex-engine-2.1.0`: SENDA5 (`native/senda5_core.cpp`) without delivery
windows and with equal vehicles, SENDA-TW (`native/senda_tw_core.cpp`) with windows or mixed fleets, and P3L with H4 as fallback for 3D loading.
[SENDA5 results](SENDA5.md) · [SENDA-TW guide](../../paper/senda_tw_guide_en.pdf).

*[Versión en español](../ARCHITECTURE.md)*

Since version 2.0 the Planner (`lattimex/planner_v2/`), computation and data live on the user's computer:
the local server delivers the interface, requires a session and stores everything in SQLite. No LATTIMEX
server receives addresses, orders, vehicles or results.

```text
Browser                                     User's computer (127.0.0.1)
───────                                     ───────────────────────────
Planner (lattimex/planner_v2)               python -m lattimex serve  → lattimex/server.py
   │  same origin: http://127.0.0.1:<port>            ├── acceso.py   accounts, roles and sessions
   │                                                  ├── registro.py document numbers, documents, audit log
   │                                                  ├── store.py    SQLite: fleet, drivers, shipments,
   └──── fetch + user session ───────────────────────►│               instances and runs
                                                      ├── network.py  road network: snap deliveries,
                                                      │               shortest-path matrix, geometries
                                                      └── Engine      worker thread (one at a time)
                                                            │
                                                            ├── map_preparation.py  road matrix of the job
                                                            └── engine_runtime.solve()
                                                                  ├── SENDA5 routing (native/senda5_core.cpp) or SENDA-TW with windows or mixed fleets (engine/ventanas.py)
                                                                  ├── P3L 3D packing (native/p3l.cpp), H4 fallback (native/h4.cpp) + strict checker
                                                                  ├── R3L (fleet_mode=up_to only, small instances)
                                                                  ├── fixed-fleet mediation
                                                                  ├── load repair (plan_fisico.py, adaptativo.py, reinsert3d.py) and shift repair (jornada_local.py)
                                                                  ├── plan polishing (engine/cierre.py)
                                                                  ├── unloading plan by door
                                                                  └── solution verification
```

## Flow of an optimization

1. The Planner sends `POST /api/engine/v1/solve` with coordinates, fleet, packages and constraints.
2. The server validates the request (same contract that production used) and creates a job.
3. `map_preparation` snaps each point to the road network and computes the street distance matrix.
4. The engine checks routes against their assigned vehicles. For time windows, `plan_fisico` tries moves and swaps and checks timing, weight, volume, packing and door access. The server expands each leg on the same graph and checks its length, including the return trip.
5. The Planner polls `GET /api/engine/v1/jobs/<id>` until the status is `done`, draws the routes on
   the street layer and stores the run in the local database.

## Engine versions

In version 1.0.0 of the repository, the modules in `lattimex/engine/` and `native/` were byte for byte
those of the production version `lattimex-engine-1.6.0`, so that the repository's results were the same
that users of the service obtained. Version 1.1.0 brings engine `lattimex-engine-1.7.0`: the SENDA2 core,
the P3L packer with a strict checker, R3L and the exact-fleet constructor fallback, measured in
[paper/senda2_guide_en.pdf](../../paper/senda2_guide_en.pdf). The 1.0.0 sources (`senda_core.cpp`,
`pack3d.cpp`) remain in the repository unchanged and the engine uses them as fallbacks. Version 1.2.0
brings engine `lattimex-engine-1.8.0`: the SENDA3 core (`senda3_core.cpp`), which runs SENDA2 below 125
nodes and a loop of neighboring strings from 125 on, measured in
[paper/guia_senda3.pdf](../../paper/guia_senda3.pdf) (in Spanish); `senda2_core.cpp` remains in the
repository unchanged. The local server imports the engine unchanged (`lattimex.native.configure()`
exposes the libraries through `LATTIMEX_CORE5`, `LATTIMEX_CORE3`, `LATTIMEX_CORE2`, `LATTIMEX_CORE`, `LATTIMEX_P3L` and
`LATTIMEX_PACK3D`).

## Maps

`lattimex/maps.py` builds two files from an OpenStreetMap extract: the graph used by the engine
(EPSG:6372, weight = meters) and the street layer (`lattimex.roads.v1`), which the Planner draws when
it cannot load the OpenStreetMap tiles. See [MAPS.md](MAPS.md).

## Current limits

- The EPSG:6372 projection is designed for Mexico; it works in other countries, but with more
  distortion over long distances.
- The directed graph follows one-way rules. Turn restrictions and live traffic remain outside the model.
- One job at a time; up to 1000 points per run and 300 s of computation.
