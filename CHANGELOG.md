# Cambios

## 2.1.0 — 22 de diciembre de 2026

**Más operaciones que se pueden despachar y menos kilómetros.** En solicitudes nuevas que ninguna versión había visto, 2.1.0 deja listas 32 de 32 de carga general (2.0.13: 27) y 24 de 24 con piezas largas (2.0.13: 1). Son pedidos sintéticos sobre calles reales; [resultados y límites](README.md#resultados).

**Planner**

- El detalle de la ruta avisa cuando la unidad puede salir más tarde y volver a la misma hora, por ejemplo «Puede salir a las 08:35 y regresar a la misma hora: evita 35 min de espera». No cambia la salida elegida.
- Con flota mixta sin ventanas, la salida y el regreso son los calculados por el motor y no un estimado.

**Documentación**

- [Guía de implementación en PDF](paper/guia_implementacion.pdf), con índice, capturas y lista de revisión.

**Motor**

- **Piezas largas:** reinserción que considera la carga desde el reparto (`native/reinsert3d.cpp`) y acomodo lateral.
- **Flota mixta sin ventanas:** SENDA-TW reparte entre todas las unidades con la jornada como horario. Antes las entregas de cada unidad quedaban fijas y la respuesta podía rebasar el límite de tiempo.
- **Rutas que no caben:** prueba el sentido inverso, traslada, intercambia y busca cuántas entregas sacar. Si queda tiempo, intenta otro reparto.
- **Jornada sin ventanas:** ajusta sólo las rutas que vuelven tarde. Ya no cambia un plan por otro con más kilómetros y peor regreso.
- **Cierre del plan:** con el plan listo, usa el tiempo sobrante para quitar kilómetros. Cada cambio conserva el servicio, no retrasa el último regreso y vuelve a verificar la carga.
- **Límite de tiempo:** R3L y las reparaciones respetan un plazo común.
- **Opciones de estudio:** el campo `adaptive` de la API apaga cada paso por separado.

**Límites conocidos.** El motor minimiza kilómetros y no reparte el trabajo por igual entre unidades. Con cargas muy justas el resultado puede variar entre corridas porque depende del tiempo disponible.

## 2.0.13 — diciembre de 2026

- SENDA5 corrige la restauración de los índices de ruta y posición tras deshacer movimientos.
- SENDA-TW2 comprueba la unidad asignada, la hora de salida, las ventanas y el acomodo 3D. Puede trasladar e intercambiar entregas antes de dejar una guía pendiente. Si falta la biblioteca de ventanas, la operación con ventanas avisa y se detiene.
- El Planner distingue entre usar todas las unidades y disponer de ellas como máximo. Permite exigir el orden de descarga. Muestra cobertura, guías pendientes y estado de despacho.
- Los mapas nuevos usan una red dirigida. El servidor comprueba los caminos elegidos y el retorno contra la matriz de distancias. Reconstruya los mapas anteriores a partir de OSM.
- El resultado incluye la huella del mapa, el motor, los tiempos por etapa y la semilla. La API acepta una matriz opcional de segundos. La línea de comandos de CVRP añade `--reloj-completo`.

## 2.0.12 — diciembre de 2026

**El Planner, en español o en inglés.** Todo lo que ve el usuario tiene versión en inglés; el código y el
español no cambian.

- **Planner** (`lattimex/planner_v2/i18n.js`, `i18n_en.js`): la primera vez toma el idioma del navegador o de
  Windows y se cambia con **ES | EN** en la barra superior o en la pantalla de acceso (se recuerda en el
  navegador). Traduce pantallas, hojas de carga y descarga, avisos del motor, mensajes del servidor, cuadros
  de confirmación y el mensaje de WhatsApp; fechas y números siguen el idioma. Los datos capturados (nombres,
  direcciones, notas) y las columnas del CSV no se traducen.
- **Ventana de inicio:** abre el Planner la primera vez en el idioma de Windows.
- **Herramienta de configuración:** mensajes y ayuda en inglés con Windows en inglés o `LTX_LANG=en`; los
  comandos, opciones y columnas CSV siguen igual.
- **Instalador:** pregunta el idioma (español o inglés), también al preguntar si se borran los datos.
- Cómo agregar o corregir textos: [docs/en/TRANSLATING.md](docs/en/TRANSLATING.md).

## 2.0.11 — 4 de diciembre de 2026

**El Planner ejecutable llega al repositorio, con licencia MIT.** Hasta la 1.3.0 este repositorio tenía el
motor y la investigación, y el Planner vivía sólo en lattimex.com. Desde esta versión incluye
**Comercial Planner**, una aplicación completa que se instala en Windows (o se ejecuta desde el código en
cualquier sistema) y se usa desde el navegador, con el motor `lattimex-engine-2.0.0`.

- **Planner** (`lattimex/planner_v2/`): operaciones y guías con varios paquetes, CSV con validación por fila,
  ventanas de entrega, optimización con unidades, hora de salida y operarios elegidos, rutas sobre el mapa
  vial, guías no entregables con su motivo, acomodo 3D paso a paso, hojas de carga y descarga con folio,
  panel del día, flota con modelos 3D (GLB), combustible, jornada e historial.
- **Cuentas y registro:** inicio de sesión obligatorio (scrypt, bloqueo tras 5 intentos), roles de
  implementador, administración, planeación, despacho y consulta; folios `CLASE-DDMMAA-NNNNN`, documentos
  inmutables y bitácora con cadena de huellas; edición concurrente con control de revisión.
- **SENDA-TW** (`native/senda_tw_core.cpp`, `lattimex/engine/ventanas.py`): ruteo con ventanas de tiempo
  duras. Se usa cuando alguna guía trae ventana; sin ventanas sigue SENDA5. Nunca entrega fuera de ventana:
  lo que no cabe se informa con su motivo y la sugerencia de agregar una unidad o dejarlo para la
  siguiente operación. Resultados en la guía nueva, [paper/guia_senda_tw.pdf](paper/guia_senda_tw.pdf).
- **H4** (`native/h4.cpp`): segundo empacador 3D cuando P3L no coloca todo, con tope de 6 s por optimización.
- **Acomodo bajo** para paquetes no apilables: si el acomodo se rechaza por algo encima de un paquete no
  apilable, se repite reservando su columna, y la carga queda baja y fácil de descargar por la puerta.
- **Herramienta de configuración** (`herramientas/implementador.py`, también como `implementador.exe`):
  cuentas, plaza de folios, CEDIS, mapa, correo, modo red, catálogo e imágenes.
  [Guía de implementación](docs/GUIA_IMPLEMENTACION.md).
- **Comando nuevo** `python -m lattimex vrptw instancia.txt --time 10` para instancias de Solomon y
  Gehring-Homberger, con verificación independiente de las rutas.
- **Instalador de Windows** `ComercialPlanner-2.0.11-setup.exe` (`packaging/windows/build_comercial.ps1`);
  reemplaza al instalador anterior de la ventana de inicio.
- **Se retira el Planner web** de lattimex.com/planner: el servidor local sirve el Planner en su propia
  dirección, todas las rutas de la API piden una sesión de usuario y `https://lattimex.com` deja de ser un
  origen permitido por omisión (`--allow-origin` sigue disponible). Los contratos `pen3q.*` se conservan.
- **Algoritmos para estudio** ([docs/ALGORITMOS.md](docs/ALGORITMOS.md)): `cvrp --puro` corre SENDA5 o SENDA3
  sin el selector por tamaño y `pack --empacador h4` corre H4 solo; los ocho núcleos se compilan y prueban
  por separado.

## 1.3.0 — 17 de noviembre de 2026

**SENDA5 con reloj corregido**, motor `lattimex-engine-1.9.0`. Integra la última variante medida
(15-nov), con búsqueda local sobre clientes reinsertados y eliminación de rutas en flota libre.
La documentación principal es [SENDA5: resultados auditados](docs/SENDA5.md); SENDA4 queda como
antecedente experimental.

- `cvrp` usa `senda5` por omisión; conserva los núcleos anteriores mediante `--router`.
- Se agrega `native/senda5_core.cpp` y `libsenda5`: seis bibliotecas en la compilación. Parámetros
  fijos, sin interruptores experimentales de entorno. Los cinco fuentes anteriores no cambian.
- El portafolio del producto cuenta el pulido inicial dentro de cada corrida; deja de descontar
  otro 12 % al asignar presupuesto a SENDA5. Se conserva la política de rutas cortas de `auto`.
- API: acepta `senda5`; `senda5`, `senda3` y `senda2` son alias del núcleo actual cargado, y la respuesta
  informa `senda5` cuando corresponde. El Planner y los empacadores mantienen su funcionamiento.
- Auditoría de 19,300 ensayos de contratos y 384 de reloj corregido; resultados actuales con
  denominadores explícitos, BKS consultadas el 17-nov y límites de reproducibilidad.
  No se demuestra superioridad sobre AILS-II a 4 s ni liderazgo general desde 10 s.
- Pruebas nuevas del selector, respaldo, flota libre/fija, matriz dirigida y reloj; CI conserva
  las pruebas de SENDA3, motor completo y API local.

## 1.2.0 — 12 de noviembre de 2026

Un núcleo de ruteo nuevo para problemas grandes. Las versiones 1.0.0 y 1.1.0 siguen disponibles en sus
etiquetas `v1.0.0` y `v1.1.0`. Las mediciones están en la guía nueva,
[paper/guia_senda3.pdf](paper/guia_senda3.pdf); las guías de SENDA y SENDA2 se conservan sin cambios.

**Cambios en el motor (`lattimex-engine-1.8.0`):**

- **Ruteo SENDA3 por omisión** (`native/senda3_core.cpp`): un selector por tamaño. Con menos de 125 nodos
  (clientes + depósito) corre SENDA2 sin cambios; desde 125 nodos corre un bucle de cadenas vecinas que
  modifica la solución en sitio, de modo que el costo de una iteración no crece con el número de clientes.
  Las ideas publicadas en que se apoya están en [docs/ACADEMIC_NOTES.md](docs/ACADEMIC_NOTES.md).
- **Medición** (un hilo, mismo reloj, misma sesión, semillas nuevas, contrato congelado antes de correr):
  en 97 instancias X a 4 s, SENDA3 queda a 0.79 % de la mejor solución conocida, SENDA2 a 2.03 %, HGS-CVRP
  a 1.78 % y FILO2 a 0.78 %. En las 32 instancias X de 500 a 1 001 nodos la ventaja sobre HGS-CVRP es de
  2.25 puntos a 4 s y de 1.23 a 30 s. Límites: bajo 200 nodos HGS-CVRP sigue por delante, con FILO2 es
  empate y en A/B/E con flota fija (2 s) SENDA3 iguala a SENDA2 (0.065 % contra 0.062 %; HGS-CVRP 0.005 %).
- **`python -m lattimex cvrp` usa SENDA3 por omisión.** `--router senda2` y `--router senda` corren los
  núcleos de 1.1.0 y 1.0.0, para reproducir las guías anteriores. Si SENDA2 termina sin solución válida
  (flota fija apretada), SENDA3 usa el tiempo que queda con el bucle nuevo.
- **El Planner y la API local no cambian.** El motor informa `senda3` en los campos `router` y `nucleo`
  de la respuesta; en la petición, `"router": "senda3"` y `"senda2"` son sinónimos (el núcleo cargado) y
  `"senda"` sigue forzando el de 1.0.0. Con menos de 6 entregas por unidad el motor sigue usando el núcleo
  SENDA de 1.0.0, como en 1.1.0.
- `python -m lattimex build` compila cinco bibliotecas (se agrega `libsenda3`); `native/senda2_core.cpp`
  no cambia y su huella de 1.1.0 sigue valiendo.
- Huella determinista nueva (incluye la versión del motor).

## 1.1.0 — 23 de octubre de 2026

Avance sobre la 1.0.0: un núcleo de ruteo mejor, un acomodador 3D nuevo y la integración de ambos. La
versión 1.0.0 sigue disponible en su etiqueta `v1.0.0`. Las mediciones están en la guía nueva,
[paper/guia_senda2.pdf](paper/guia_senda2.pdf); la guía de SENDA ([paper/guia_senda.pdf](paper/guia_senda.pdf))
se conserva sin cambios.

**Tres formas de usar el motor** (pruébelas por separado o juntas):

- **SENDA2 solo, CVRP clásico:** `python -m lattimex cvrp X-n101-k25.vrp --time 4`. Lee archivos de
  CVRPLIB y reparte el tiempo como en la comparación de la guía. Frente a HGS-CVRP, en la misma máquina
  y con el mismo reloj: +0.33 puntos de gap en 41 instancias X (4 s) y +0.07 en 60 A/B/E (2 s, flota
  fija). FILO2 es más fuerte en X (0.72 % contra 1.74 % de SENDA2).
- **El acomodador solo:** `python -m lattimex pack cajas.json` acomoda una ruta (P3L) y verifica el
  resultado con las restricciones de Gendreau et al. (2006).
- **El motor completo** (lo que usa el Planner): ruteo, acomodo, mediación y plan de descarga.

**Cambios en el motor (`lattimex-engine-1.7.0`):**

- **Ruteo SENDA2 por omisión** (`native/senda2_core.cpp`): reparación regret con caché, descarte de
  reparaciones que no caben y tope de pulido de 0.02 s por nuevo mejor. Con menos de 6 entregas por
  unidad el motor usa el núcleo SENDA de 1.0.0 (`native/senda_core.cpp`), que fue mejor ahí. Se puede
  forzar con `"router": "senda2" | "senda"` en la petición o `LATTIMEX_ROUTER`.
- **Acomodador P3L por omisión** (`native/p3l.cpp`). Con las rutas óptimas de Tamke et al. (2026), que se
  sabe que caben, el empacador de 1.0.0 rechazaba entre 34 % y 61 % según la variante; P3L, entre 24 % y
  36 %. En rutas de producto de 60–97 cajas con todas las restricciones, de al menos 71 % a al menos
  15 % (4 % si se le dan 500 ms por ruta). Si P3L no coloca todo, se intenta el empacador de 1.0.0 en la misma variante.
- **Orden de descarga estricto y verificado:** todo acomodo pasa por un verificador con la semántica de
  Gendreau (coincide con el validador de Krebs en 2,436 de 2,436 acomodos). Corrige un defecto de 1.0.0:
  una caja de una entrega posterior podía quedar encima de una anterior.
- **Corrección de transparencia:** en 1.0.0, si una ruta no cabía respetando el orden de descarga, el
  motor lo relajaba en silencio, ruta por ruta, antes de intentar la mediación. Ahora la mediación trabaja
  primero con el orden estricto y, sólo si una ruta sigue sin caber, se relaja **y se informa**: campos
  nuevos `lifo_estricto` y `advertencias` en la respuesta (además de `lifo_respetado` por ruta, que ya
  existía). En las 12 instancias de producto con todas las restricciones, la 1.0.0 entregaba 24 de 24
  planes "factibles" sin orden de descarga; la 1.1.0 entrega 19 de 24 con orden estricto y avisa en las
  otras 5.
- **Flota "hasta k"** (`"fleet_mode": "up_to"`, opcional): el motor puede usar menos unidades de las
  disponibles. En instancias pequeñas (hasta 60 entregas y 30 cajas por unidad) activa **R3L**, un ruteo
  que revisa si la carga cabe en cada paso de la búsqueda: en las 19 instancias de Gendreau con
  óptimos de Tamke, 284 de 285 soluciones válidas y +8.1 % de distancia a 10 s (1.0.0: 81 de 285 válidas,
  +26 %). Por omisión la flota sigue siendo exacta, como en 1.0.0.
- **Respaldo del constructor de flota exacta:** cuando la carga apenas cabe en k unidades, el constructor
  de 1.0.0 podía fallar (11 de 41 instancias X); ahora se reparte aceptando sobrecarga y se elimina con
  búsqueda local.
- Compilación con MinGW g++ en Windows: el runtime de GCC queda dentro de las DLL
  (`-static-libgcc -static-libstdc++`). Antes las DLL dependían de `libstdc++-6.dll`, que Python
  3.8+ no busca en el PATH, y el motor no cargaba.
- Documentadas las dos huellas deterministas según la biblioteca estándar de C++ (zig/libc++ y
  g++/libstdc++); el CI publica la suya como anotación.
- Empacador 3D: con cajas idénticas, si el voraz de puntos extremos no las coloca todas, se
  prueba un patrón por capas (guillotina óptima de la base, repetida en altura) y se conserva el
  que coloque más. Ejemplo: cajas de 40 × 30 × 30 cm en una van de 337 × 137 × 178 cm pasan de
  160 a 175. Las cargas mixtas no cambian; la huella determinista tampoco.
- Huella determinista nueva; desde esta versión incluye la versión del motor, para que nunca coincida con
  la de otra versión.

*[English version](docs/en/CHANGELOG.md)*

## 1.0.0 — 30 de septiembre de 2026

Primera versión pública.

- Motor `lattimex-engine-1.6.0`, el mismo que corre en producción: ruteo SENDA en C++ con portafolio
  en paralelo, capacidad efectiva, empacador 3D nativo, mediación con flota fija y plan de descarga
  por puertas. Huella determinista: `6457b2dd44660773` con zig/libc++ (ver [AUTHORSHIP.md](AUTHORSHIP.md)).
- Servidor local (`python -m lattimex serve`) para el LATTIMEX Planner: escucha solo en 127.0.0.1,
  acepta únicamente el origen del Planner, valida Host y usa un token de sesión por arranque.
  - Un solo servidor por puerto (en Windows, `SO_EXCLUSIVEADDRUSE`): un segundo servidor falla con
    un error claro en lugar de compartir el puerto en silencio.
  - `--allow-origin` agrega orígenes permitidos; lattimex.com siempre está permitido.
  - El portafolio usa hasta 4 hilos (configurable con `LATTIMEX_THREADS`).
  - La matriz de distancias se calcula en segundo plano al ubicar las guías y se reutiliza mientras
    las entregas no cambien (300 entregas: ~24 s por corrida en el Planner, frente a ~60 s si se
    recalculara cada vez).
  - La operación activa y las guías capturadas sin guardar (borrador) se conservan al cerrar el
    Planner o reiniciar el servidor.
  - Precio del combustible automático (mediana de los precios vigentes de la CRE cerca del centro de
    distribución) o manual (`/api/settings/fuel`).
  - `--data CARPETA` elige la carpeta de datos (base, resultados y mapas) en cualquier comando.
  - Borrado de guías y de ejecuciones guardadas (`DELETE /api/instances/<id>/guides/<guía>`,
    `DELETE /api/planning-runs[/id]`).
- Mapas propios desde OpenStreetMap (`python -m lattimex map`): grafo vial para el motor y capa de
  calles propia; el cálculo no usa servicios externos (el Planner solo pide teselas de OpenStreetMap
  como fondo visual).
- Compilación portátil (`python -m lattimex build`) con g++, clang++ o `ziglang`.
- Ventana de inicio sin terminal (`python -m lattimex app`): arranca el motor, prepara el mapa de la
  ciudad, abre el Planner y cambia la carpeta de datos. Se empaqueta como aplicación e instalador de
  Windows (`packaging/windows/`).
- Guía educativa del núcleo de ruteo en `paper/` (CC BY 4.0), en español y en inglés, con una
  sección de complejidad computacional y otra para repetir las mediciones.
- Avisos de procedencia de Mulberry32 (Tommy Ettinger, CC0-1.0), distinción entre datos e imágenes
  de OpenStreetMap y aviso de licencia de la guía incluido en el PDF y sus metadatos.
- Pruebas: 42 del motor, 72 casos de equivalencia C++/Python del empacador, 13 del servidor y huella
  determinista (`python -m lattimex probe`).
