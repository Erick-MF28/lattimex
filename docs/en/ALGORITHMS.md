# Algorithms for study

*[Versión en español](../ALGORITMOS.md)*

The Planner uses the latest cores, but the repository keeps **every pure algorithm**, each in a single C++ file
with no dependencies, together with its explanation and results. They can be compiled, read, run and compared
on their own, without the Planner, the map or the server.

```bash
python -m pip install -r requirements.txt
python -m lattimex build          # compiles the cores on this page
```

## Routing

| Algorithm | Problem | Source | Explanation and results | How to run it alone |
|---|---|---|---|---|
| **SENDA** (1.0.0) | CVRP | [`native/senda_core.cpp`](../../native/senda_core.cpp) | [Guide 1](../../paper/senda_guide_en.pdf) | `python -m lattimex cvrp X-n101-k25.vrp --router senda` |
| **SENDA2** (1.1.0) | CVRP | [`native/senda2_core.cpp`](../../native/senda2_core.cpp) | [Guide 2](../../paper/senda2_guide_en.pdf) | `... --router senda2` |
| **SENDA3** (1.2.0) | CVRP | [`native/senda3_core.cpp`](../../native/senda3_core.cpp) | [Guide 3](../../paper/guia_senda3.pdf) (Spanish) | `... --router senda3 --puro` |
| **SENDA5** (1.3.0, in the Planner) | CVRP | [`native/senda5_core.cpp`](../../native/senda5_core.cpp) | [SENDA5.md](SENDA5.md) | `... --router senda5 --puro` |
| **SENDA-TW2** (2.0, in the Planner) | VRPTW | [`native/senda_tw_core.cpp`](../../native/senda_tw_core.cpp) | [Guide 4](../../paper/senda_tw_guide_en.pdf) | `python -m lattimex vrptw C101.txt --time 10` |

- **Without `--puro`**, `senda3` and `senda5` use the measured selector: below 125 nodes they run SENDA2. With
  `--puro` they always run their own loop, so they can be compared at any size. The output says which core ran
  (`"core": "s5"`, `"s3"` or `"senda2"`).
- Each source file starts with a header that explains the algorithm and what changed from the previous one.
  Read them in order: SENDA → SENDA2 → SENDA3 → SENDA5 → SENDA-TW. Source comments are in Spanish.
- CVRPLIB (`.vrp`) and Solomon and Gehring-Homberger (`.txt`) instances are downloaded from their public sites;
  the repository does not include them. `--bks` prints the gap to the best known solution.
- In 2.0.13 SENDA5 fixes the restore issue described for SENDA-TW in [Guide 4](../../paper/senda_tw_guide_en.pdf). All affected indices are cleared before any route is rebuilt. Published benchmarks refer to earlier versions.
- For CVRP, `--reloj-completo` compensates for the internal 20% reserve with a small margin for finishing. TW deducts preparation time before invoking C++. Compare measured times and `budget_exceeded` across runs.

## 3D loading

| Algorithm | What it does | Source | Explanation | How to run it alone |
|---|---|---|---|---|
| **Extreme points** (1.0.0) | Fallback packer; exact translation of the Python one | [`native/pack3d.cpp`](../../native/pack3d.cpp) · [`engine/loading3d.py`](../../lattimex/engine/loading3d.py) | [Guide 1](../../paper/senda_guide_en.pdf) | (used by the engine) |
| **P3L** (1.1.0) | Packing with Gendreau et al.'s support, fragility and unloading-order (LIFO) constraints | [`native/p3l.cpp`](../../native/p3l.cpp) | [Guide 2](../../paper/senda2_guide_en.pdf), section 3 | `python -m lattimex pack boxes.json` |
| **H4** (2.0) | Depth-first search over aligned positions; the Planner's second attempt | [`native/h4.cpp`](../../native/h4.cpp) | Source header | `python -m lattimex pack boxes.json --empacador h4` |

`boxes.json` format (sizes in cm; `stop` 1 = first delivery; `constraints` chooses which constraints apply):

```json
{"cargo_cm": [300, 180, 180],
 "constraints": {"support": true, "fragility": true, "lifo": true},
 "items": [{"id": "c1", "dims_cm": [40, 30, 30], "stop": 1, "fragile": false}]}
```

The checker `p3l_packer.verify` reviews any placement with the same semantics as Krebs et al.'s public validator.

## How the Planner repairs and improves a plan (2.1)

Routing proposes and 3D loading decides. In between, the Planner applies these steps within the time limit of the request:

| Step | What it does | Source |
|---|---|---|
| **Load repair** | If a route does not fit, it tries the reverse direction, moves or swaps stops and, if needed, uses bisection to find how many to take out and where to place them | [`engine/plan_fisico.py`](../../lattimex/engine/plan_fisico.py) |
| **3D reinsertion** | With long items, it proposes complete assignments that consider the load from the start. The proposal never authorizes dispatch: everything is loaded and checked again | [`native/reinsert3d.cpp`](../../native/reinsert3d.cpp) · [`engine/reinsert3d.py`](../../lattimex/engine/reinsert3d.py) |
| **Shift** | Without time windows, if a route returns late it moves a few stops before rebuilding the whole assignment | [`engine/jornada_local.py`](../../lattimex/engine/jornada_local.py) |
| **Plan polishing** | With a plan that can already be dispatched, it removes kilometers without changing the service, delaying the last return or asking for more handling | [`engine/cierre.py`](../../lattimex/engine/cierre.py) |

Each step can be turned off for study with the `adaptive` field of the [local API](API_LOCAL.md).

## From Python

```python
from lattimex import native, cvrp, vrptw
native.configure()
res = cvrp.solve(cvrp.read_cvrplib("X-n101-k25.vrp"), time_sec=4, router="senda3", puro=True)
res = vrptw.solve(vrptw.read_solomon("C101.txt"), time_sec=10)
print(res["cost"], res["verified"])
```

Each result is checked in Python by a verifier independent of the core (coverage, capacity, fleet and, with
windows, schedule).

## License

The code is MIT: you may study it, modify it and use it in other projects as long as the [LICENSE](../../LICENSE)
notice is kept. If you use it in academic work, cite it with [CITATION.cff](../../CITATION.cff).
