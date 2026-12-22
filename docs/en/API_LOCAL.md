# Local server API

*[Versión en español](../API_LOCAL.md)*

Every `/api/*` route requires an allowed `Origin` (a local program sends `Origin: http://127.0.0.1:<port>`), the
`X-LATTIMEX-Runtime-Token` header (obtained from `GET /api/runtime`) and, since version 2.0, a user session.
To connect a program (ERP, WMS):

1. `GET /api/runtime` → `runtime_token`.
2. `POST /api/auth/login` with `{"username": …, "password": …}` → `ltx_sesion` cookie (12 hours).
3. On every request, send the cookie (or its value in the `X-LTX-Sesion` header) and `X-LATTIMEX-Runtime-Token`.

Create a dedicated account for the program with the minimum role it needs. See [SECURITY.md](SECURITY.md).

| Method and route | Use |
|---|---|
| `GET /health` | Server status (no data). |
| `GET /api/runtime` | Session token, engine version and loaded map. |
| `GET /api/map/roads` | Street layer `lattimex.roads.v1`. |
| `GET/POST/PUT/DELETE /api/catalog/vehicles[/id]` | Fleet: interior dimensions, maximum load, doors, fuel efficiency and costs. |
| `GET/POST/PUT/DELETE /api/catalog/operators[/id]` | Drivers: phone and cost per shift or hour. |
| `GET/POST/PUT/DELETE /api/instances[/id]` | Sets of shipments with their distribution center (deleting an instance also deletes its runs and files). |
| `POST /api/network/snap` | Snaps points to the road network. |
| `POST /api/network/paths` | Geometry of the routes along the streets. |
| `POST /api/engine/v1/solve` | Creates an optimization job (202 response with `id`). |
| `GET /api/engine/v1/jobs/<id>` | Status per stage (`map`, `solver`) and, when finished, the result. |
| `GET/PUT /api/planning-state` | Active instance and run in Planning; the Planner uses them to restore the last operation when you come back. |
| `GET/PUT/DELETE /api/capture-draft` | Draft of shipments captured but not yet saved as an instance; the Planner saves it automatically and recovers it when you come back. |
| `GET/PUT /api/settings/fuel` | Fuel price: mode (`auto` or `manual`), type (`regular`, `premium`, `diesel`), manual price and price in use. |
| `POST /api/settings/fuel/refresh` | In automatic mode, fetches the current CRE prices and stores the median of the stations near the distribution center. |
| `GET/POST /api/planning-runs[/id]` | Saved runs. |
| `DELETE /api/planning-runs[/id]` | Deletes a run (or all of them) and its result file. |
| `DELETE /api/instances/<id>/guides/<shipment>` | Removes a shipment from an instance. |

## Contract identifiers

Responses carry a `contract` field with values such as `pen3q.lattimex.solve.v1` or
`pen3q.3l.loading.result.v1`, which identify the message type and the protocol version between the
local server and the Planner.

## Example optimization request

```json
{
  "points": [{"lat": 20.5888, "lng": -100.3899}, {"lat": 20.5879, "lng": -100.3819}],
  "fleet": [{"cargo_cm": [365, 139, 165], "max_weight_kg": 1900, "doors": ["rear"]}],
  "fleet_count": 1,
  "packages": [{"id": "QRO-181", "node": 1, "dims_cm": [45, 35, 25], "weight_kg": 6.2}],
  "constraints": {"support": true, "fragility": false, "lifo": false},
  "budget_sec": 10
}
```

Point 0 is the distribution center. Each destination needs at least one package. The result
includes `routes[].sequence`, `routes[].placements` (x, y, z and dimensions of each box), the
utilization and the unloading plan by door.

Optional fields since version 1.1.0:

| Field | Values | Effect |
|---|---|---|
| `fleet_mode` | `exact` (default), `up_to` | `up_to` allows using fewer vehicles than sent; on small instances (up to 60 destinations and 30 boxes per vehicle) it enables R3L, the routing search that checks the load at every step. |
| `router` | `auto` (default), `senda5`, `senda3`, `senda2`, `senda` | Routing core. `auto` uses SENDA5 (since 1.3.0) and, with fewer than 6 destinations per vehicle, the 1.0.0 SENDA core. `senda5`, `senda3` and `senda2` are synonyms: they force the current core. |

New response fields:

| Field | Meaning |
|---|---|
| `lifo_estricto` | `true` if every route respects the requested unloading order; `false` if any was relaxed. |
| `advertencias` | List of warnings. `orden-de-descarga-relajado` tells which routes did not fit with the unloading order and were packed without it (the operator will have to move boxes when delivering). |
| `routes[].lifo_respetado` | Already existed: `false` on each relaxed route. |

## Dispatch contract in 2.0.13

- `exact` requires one nonempty route per vehicle. `up_to` allows spare vehicles, including fleets larger than the stop count. The maximum is 64 vehicles. Set `strict_lifo: true` to require unloading order.
- `time_windows` and `service_min` require one entry per point including the depot at index zero. A window limits service start in minutes since midnight. Use `null` for stops without windows. `schedule.vehicle_start_min` follows the order of `fleet`.
- Optional `matrix_sec` accepts a square matrix of travel times in seconds in point order, with values between 0 and 86400 and a zero diagonal. Supply shortest travel times consistent with the graph. Times may be asymmetric. Meters always come from the map. The default uses `schedule.speed_kmh`. `seed` accepts integers from 0 through 2147483647.
- Job status `done` means computation finished. Check `despachable` before automated dispatch. Possible values of `estado_despacho` are `listo`, `parcial`, `requiere-revision` and `sin-rutas`. A partial plan has `feasible=false`. Overtime, relaxed unloading order or blocked access require review.
- **Since 2.1**, `routes[].horario` adds `espera_total_min`, `espera_evitable_min` and `salida_sugerida_min`: the latest time the vehicle can leave without moving its return or missing a window. It is informative. With mixed fleets and no windows, routes also include `horario`.
- **Since 2.1**, `adaptive` accepts an object of boolean options that turn engine steps off for study, for example `{"closing": false}`. Names are listed in `lattimex/policy.py`. Time limits and checks always apply.
- `cobertura` counts stops received, assigned, verified and awaiting verification. `sin_asignar` explains omissions. `engine.directed` indicates one-way support. `engine.map_sha256` identifies the graph. See `metrics` for map, solver and path expansion timings.
