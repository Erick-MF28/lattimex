# API del servidor local

*[English version](en/API_LOCAL.md)*

Todas las rutas `/api/*` exigen un `Origin` permitido (un programa local envía `Origin: http://127.0.0.1:<puerto>`), la cabecera
`X-LATTIMEX-Runtime-Token` (que se obtiene de `GET /api/runtime`) y, desde la versión 2.0, una sesión de usuario.
Para conectar un programa (ERP, WMS):

1. `GET /api/runtime` → `runtime_token`.
2. `POST /api/auth/login` con `{"username": …, "password": …}` → cookie `ltx_sesion` (12 horas).
3. En cada petición, envíe la cookie (o su valor en la cabecera `X-LTX-Sesion`) y `X-LATTIMEX-Runtime-Token`.

Cree para el programa una cuenta propia con el rol mínimo que necesite. Ver [SECURITY.md](SECURITY.md).

| Método y ruta | Uso |
|---|---|
| `GET /health` | Estado del servidor (sin datos). |
| `GET /api/runtime` | Token de sesión, versión del motor y mapa cargado. |
| `GET /api/map/roads` | Capa de calles `lattimex.roads.v1`. |
| `GET/POST/PUT/DELETE /api/catalog/vehicles[/id]` | Flota: medidas interiores, carga máxima, puertas, rendimiento y costos. |
| `GET/POST/PUT/DELETE /api/catalog/operators[/id]` | Operarios: teléfono y costo por jornada u hora. |
| `GET/POST/PUT/DELETE /api/instances[/id]` | Conjuntos de guías con su centro de distribución (borrar una instancia elimina también sus corridas y archivos). |
| `POST /api/network/snap` | Ubica puntos sobre la red vial. |
| `POST /api/network/paths` | Geometría de las rutas sobre las calles. |
| `POST /api/engine/v1/solve` | Crea un trabajo de optimización (respuesta 202 con `id`). |
| `GET /api/engine/v1/jobs/<id>` | Estado por etapa (`map`, `solver`) y, al terminar, el resultado. |
| `GET/PUT /api/planning-state` | Instancia y corrida activas en Planificación; con ellas el Planner restaura la última operación al volver. |
| `GET/PUT/DELETE /api/capture-draft` | Borrador de la captura de guías que aún no se guarda como instancia; el Planner lo guarda solo y lo recupera al volver. |
| `GET/PUT /api/settings/fuel` | Precio del combustible: modo (`auto` o `manual`), tipo (`regular`, `premium`, `diesel`), precio manual y precio en uso. |
| `POST /api/settings/fuel/refresh` | En modo automático, consulta los precios vigentes de la CRE y guarda la mediana de las estaciones cercanas al centro de distribución. |
| `GET/POST /api/planning-runs[/id]` | Corridas guardadas. |
| `DELETE /api/planning-runs[/id]` | Borra una corrida (o todas) y su archivo de resultados. |
| `DELETE /api/instances/<id>/guides/<guía>` | Quita una guía de una instancia. |

## Identificadores de contrato

Las respuestas llevan un campo `contract` con valores como `pen3q.lattimex.solve.v1` o
`pen3q.3l.loading.result.v1`, que identifican el tipo de mensaje y la versión del protocolo entre
el servidor local y el Planner.

## Ejemplo de solicitud de optimización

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

El punto 0 es el centro de distribución. Cada destino necesita al menos un paquete. El resultado
incluye `routes[].sequence`, `routes[].placements` (x, y, z y medidas de cada caja), la ocupación y el
plan de descarga por puertas.

Campos opcionales desde la versión 1.1.0:

| Campo | Valores | Efecto |
|---|---|---|
| `fleet_mode` | `exact` (predeterminado), `up_to` | `up_to` permite usar menos unidades de las enviadas; en instancias pequeñas (hasta 60 destinos y 30 cajas por unidad) activa R3L, el ruteo que revisa la carga en cada paso. |
| `router` | `auto` (predeterminado), `senda5`, `senda3`, `senda2`, `senda` | Núcleo de ruteo. `auto` usa SENDA5 (desde 1.3.0) y, con menos de 6 destinos por unidad, el núcleo SENDA de 1.0.0. `senda5`, `senda3` y `senda2` son sinónimos: fuerzan el núcleo actual. |

Campos nuevos en la respuesta:

| Campo | Significado |
|---|---|
| `lifo_estricto` | `true` si todas las rutas respetan el orden de descarga pedido; `false` si alguna se relajó. |
| `advertencias` | Lista de avisos. `orden-de-descarga-relajado` indica qué rutas no cupieron respetando el orden de descarga y se acomodaron sin él (el operador tendrá que mover cajas al entregar). |
| `routes[].lifo_respetado` | Ya existía: `false` en cada ruta relajada. |

## Contrato de despacho de 2.0.13

- `exact` exige una ruta con entregas por cada unidad. `up_to` admite unidades de reserva, incluso si hay más vehículos que destinos. El límite es de 64 vehículos. `strict_lifo: true` obliga a respetar el orden de descarga.
- `time_windows` y `service_min` usan una entrada por punto, incluido el CEDIS en la posición cero. Cada ventana indica el intervalo permitido para iniciar el servicio, en minutos desde medianoche. Use `null` para las paradas sin ventana. `schedule.vehicle_start_min` sigue el orden de `fleet`.
- `matrix_sec` es opcional. Envíe una matriz cuadrada de segundos de viaje entre los puntos en el mismo orden, de 0 a 86400 por celda y diagonal cero. Utilice tiempos de caminos mínimos compatibles con la red. La matriz puede ser asimétrica. Los metros siguen procediendo del mapa. Sin matriz se usa `schedule.speed_kmh`. `seed` acepta enteros de 0 a 2147483647.
- El estado del trabajo `done` sólo indica que terminó el cálculo. Verifique `despachable` antes de emitir automáticamente. `estado_despacho` puede ser `listo`, `parcial`, `requiere-revision` o `sin-rutas`. Una solución parcial tiene `feasible=false`. Una ruta con horas extra, descarga relajada o acceso bloqueado requiere revisión.
- **Desde 2.1**, `routes[].horario` añade `espera_total_min`, `espera_evitable_min` y `salida_sugerida_min`: la hora más tardía a la que puede salir la unidad sin mover su regreso ni incumplir una ventana. Es informativa. Con flota mixta sin ventanas las rutas también traen `horario`.
- **Desde 2.1**, `adaptive` acepta un objeto con opciones booleanas para apagar pasos del motor al estudiarlo, por ejemplo `{"closing": false}`. Los nombres están en `lattimex/policy.py`. Los límites de tiempo y las verificaciones se aplican siempre.
- `cobertura` cuenta destinos recibidos, asignados, verificados y pendientes de verificación. `sin_asignar` explica cada omisión. `engine.directed` indica si el mapa conserva sentidos. `engine.map_sha256` identifica el grafo. Consulte `metrics` para los tiempos del mapa, el motor y la expansión final.
