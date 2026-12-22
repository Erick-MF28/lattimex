<div align="center">

<img src="docs/img/lattimex-marca.svg" width="300" alt="LATTIMEX · Rutas que caben.">

### Rutas, ventanas de entrega y acomodo de carga en un solo plan, calculados en su propia computadora

Un **Planner listo para instalar**, el **motor de optimización** que lo mueve<br>
y la **investigación** que lo respalda. Todo con licencia MIT.

[![Versión](https://img.shields.io/badge/versi%C3%B3n-2.1.0-2747d9)](CHANGELOG.md)
[![Núcleos](https://img.shields.io/badge/n%C3%BAcleos-SENDA5%20%C2%B7%20SENDA--TW-2747d9)](#resultados)
[![Pruebas](https://github.com/Erick-MF28/lattimex/actions/workflows/ci.yml/badge.svg)](https://github.com/Erick-MF28/lattimex/actions/workflows/ci.yml)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-f59e0b)](LICENSE)
[![Windows](https://img.shields.io/badge/instalador-Windows-5f6779)](https://github.com/Erick-MF28/lattimex/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-5f6779)](pyproject.toml)

[**⬇ Descargar el Planner**](https://github.com/Erick-MF28/lattimex/releases/latest) · [Guía de implementación](paper/guia_implementacion.pdf) · [Recorrido](#recorrido-del-planner) · [Resultados](#resultados) · [Desde el código](#desde-el-código) · [English](README.en.md)

</div>

<br>

<p align="center"><img src="docs/img/planner2/rutas-mapa.webp" width="100%" alt="Comercial Planner, vista de Optimización: seis rutas sobre la red vial de Monterrey, cada una con su unidad, operario, entregas, costo y ocupación."></p>

<p align="center"><sub>Comercial Planner 2.0 con datos de demostración: 160 guías ficticias en Monterrey, tres estaquitas y tres Hino, con ventanas de entrega. Teselas © Esri; calles © <a href="https://www.openstreetmap.org/copyright">colaboradores de OpenStreetMap</a>.</sub></p>

## Qué hay en este repositorio

<table>
<tr>
<td width="33%" valign="top">
<h4>🖥️ Un Planner ejecutable</h4>
<b>Comercial Planner</b> se instala en Windows y se usa desde el navegador. Captura de guías, flota y operarios, optimización con ventanas de entrega, acomodo 3D, hojas de carga y descarga con folio, cuentas por rol, bitácora y modo red para la oficina.
<br><br><a href="https://github.com/Erick-MF28/lattimex/releases/latest">Descargar</a> · <a href="paper/guia_implementacion.pdf">Guía de implementación</a>
</td>
<td width="33%" valign="top">
<h4>⚙️ El motor</h4>
Núcleos en C++: <b>SENDA5</b> para rutas con capacidad, <b>SENDA-TW</b> para ventanas de tiempo, y <b>P3L</b> y <b>H4</b> para el acomodo 3D. Servidor local con API, mapas de OpenStreetMap y comandos para resolver instancias de la literatura.
<br><br><a href="docs/ARCHITECTURE.md">Arquitectura</a> · <a href="docs/API_LOCAL.md">API local</a>
</td>
<td width="33%" valign="top">
<h4>📚 La investigación</h4>
Los algoritmos puros, cada uno en un archivo de C++, y guías educativas que explican cómo funcionan, cómo se midieron contra los solucionadores de referencia y dónde no ganan.
<br><br><a href="docs/ALGORITMOS.md">Algoritmos para estudio</a> · <a href="paper/guia_senda_tw.pdf">Guía de SENDA-TW</a>
</td>
</tr>
</table>

## Instalar en Windows

**Actualización a 2.1.0.** Si viene de la 2.0.12 o anterior, vuelva a preparar el mapa desde el extracto OSM para aplicar sentidos de circulación. Los mapas anteriores siguen abriendo y las rutas quedan pendientes de revisión.

1. Descargue `ComercialPlanner-2.1.0-setup.exe` y `implementador-2.1.0-windows.zip` del paquete local o de [Releases](https://github.com/Erick-MF28/lattimex/releases) cuando figure la versión 2.1.0.
2. Instale el Planner y ábralo desde el menú Inicio. La primera vez, elija su ciudad y pulse **Preparar mapa**. El Planner se abre en español o en inglés según el idioma de Windows; el selector **ES | EN** de la barra superior lo cambia.
3. Con la herramienta de configuración, cree su cuenta y dé de alta sus centros de distribución, unidades y operarios:

```powershell
.\implementador.exe inicial --usuario administrador --nombre "Su nombre"
.\implementador.exe --login administrador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899
.\implementador.exe --login administrador catalogo --vehiculos vehiculos.csv --operarios operarios.csv
```

La [guía de implementación](paper/guia_implementacion.pdf) explica cada paso, los roles de las cuentas, cómo usarlo desde varias computadoras de la oficina y qué hacer si algo falla. El instalador no tiene firma digital, así que Windows puede pedir **Más información → Ejecutar de todas formas**. Antes de instalar, compruebe que la descarga es la publicada: la huella SHA-256 de cada archivo aparece en la página de la versión.

```powershell
Get-FileHash .\ComercialPlanner-2.1.0-setup.exe -Algorithm SHA256
```

> [!NOTE]
> Los datos se quedan en `%LOCALAPPDATA%\ComercialPlanner`. El Planner no envía los datos de su operación a internet. Con conexión, descarga una vez las calles de su ciudad y el fondo del mapa (teselas de Esri); si usted lo activa, consulta los precios públicos de combustible o envía correos para recuperar contraseñas. Sin internet sigue funcionando con las calles locales.

## Recorrido del Planner

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/img/planner2/flota-3d.webp" width="100%" alt="Flota: la ficha de una Nissan NP300 de estacas con su caja de carga de 250 × 185 × 150 cm dibujada sobre el modelo 3D de la unidad.">
<p><b>1 · Su flota con medidas reales.</b> Cada unidad con su caja de carga, capacidad, puertas, rendimiento, combustible y costos. Si tiene un modelo 3D de la unidad (GLB), se muestra girable.</p>
</td>
<td width="50%" valign="top">
<img src="docs/img/planner2/rutas-mapa.webp" width="100%" alt="Optimización: rutas de colores sobre la red vial de Monterrey y la lista de rutas con costo y ocupación.">
<p><b>2 · Rutas sobre calles reales.</b> Elija unidades, hora de salida y operarios. El motor respeta capacidad, ventanas de entrega y jornada. Lo que no se puede entregar se informa con su motivo.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/img/planner2/acomodo-3d.webp" width="100%" alt="Carga y despacho: acomodo 3D verificado de 148 cajas en una Hino, con la lista de descarga por parada.">
<p><b>3 · Acomodo 3D verificado.</b> Cada caja en su lugar, respetando peso, apoyo, fragilidad, paquetes no apilables y el orden de descarga por la puerta. Se recorre caja por caja.</p>
</td>
<td width="50%" valign="top">
<img src="docs/img/planner2/hoja-carga.webp" width="100%" alt="Hoja de carga con folio: planta y corte de la caja en rejilla de tramos, carriles y niveles, y la posición de cada caja.">
<p><b>4 · Hojas de carga y descarga con folio.</b> La posición de cada caja por tramo, carril y nivel para el patio, y el orden de entrega para el operario. Todo queda en la bitácora.</p>
</td>
</tr>
</table>

## Cómo funciona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/readme/flujo-oscuro.svg">
  <img src="docs/img/readme/flujo-claro.svg" width="100%" alt="Flujo en cinco pasos: guías y flota, mapa vial, ruteo, acomodo 3D y verificación, todo en la computadora del usuario.">
</picture>

El Planner y el motor corren en la misma computadora. El servidor escucha en `127.0.0.1` (o en la red local si usted lo activa), pide usuario y contraseña, y registra cada cambio en una bitácora con cadena de huellas ([seguridad](docs/SECURITY.md)).

| Pieza | Qué hace | Dónde está |
|---|---|---|
| **SENDA5** | Ruteo con capacidad (CVRP). Se usa sin ventanas de entrega y con unidades iguales. | [`native/senda5_core.cpp`](native/senda5_core.cpp) |
| **SENDA-TW** | Ruteo con ventanas de tiempo duras (VRPTW): puede esperar, nunca entrega fuera de la ventana y vuelve antes del cierre de la jornada. Desde 2.1 también reparte la flota mixta sin ventanas. | [`native/senda_tw_core.cpp`](native/senda_tw_core.cpp) · [`engine/ventanas.py`](lattimex/engine/ventanas.py) |
| **P3L y H4** | Acomodo 3D con peso, apoyo, fragilidad, no apilables y orden de descarga por puerta. H4 es el segundo intento cuando P3L no coloca todo. | [`native/p3l.cpp`](native/p3l.cpp) · [`native/h4.cpp`](native/h4.cpp) |
| **Cierre del plan** | Desde 2.1, con el plan ya listo, usa el tiempo sobrante para quitar kilómetros y vuelve a verificar la carga en cada cambio. | [`engine/cierre.py`](lattimex/engine/cierre.py) |
| **Servidor y Planner** | API local, SQLite, cuentas por rol, folios, bitácora y la interfaz web. | [`lattimex/server.py`](lattimex/server.py) · [`lattimex/planner_v2/`](lattimex/planner_v2/) |
| **Herramienta de configuración** | Cuentas, CEDIS, mapa, catálogo, imágenes, correo y modo red. | [`herramientas/`](herramientas/) |

## Resultados

Medimos cada núcleo contra los solucionadores de referencia en las instancias públicas de la literatura, con el mismo reloj para todos, un hilo y verificación independiente de cada ruta. Los resultados se publican con sus límites.

### Planner 2.1: solicitudes que se pueden despachar

Solicitudes sintéticas sobre calles de Querétaro y Monterrey, con el reloj del Planner. El código se congeló antes de generar los dos paneles y cada solicitud trae un plan de carga comprobado, así que todas tienen solución. Un verificador independiente revisó cada plan.

| Panel | Solicitudes | 2.0.13 | **2.1.0** |
|---|---:|---:|---:|
| Carga general: flota igual y mixta, con y sin ventanas | 32 | 27 | **32** |
| Piezas largas | 24 | 1 | **24** |

- En los 27 casos de carga general que ambas versiones resuelven, 2.1.0 recorre **5.9 % menos** (IC 95 % de 3.0 a 9.1 %) y en ninguno recorre más.
- **Límites:** son pedidos sintéticos, no jornadas reales. La diferencia de 5 despachos en carga general no es concluyente por sí sola (p = 0.06). El último regreso puede ser más tarde dentro de la jornada, hasta 37 min en un caso. [Datos por corrida](docs/planner_2_1_medicion.csv).

### SENDA-TW: ventanas de tiempo

En **60 instancias de Gehring y Homberger** (200 a 1,000 clientes), cinco semillas y **10 segundos** por corrida, con un contrato congelado antes de correr:

| Solucionador | Brecha media contra la mejor conocida | Corridas con solución |
|---|---:|---:|
| **SENDA-TW2** (el del Planner) | **0.94 %** | 300/300 |
| PyVRP 0.14.1 | 3.24 % | 300/300 |
| HGS-VRPTW | 4.58 % | 296/300 |
| OR-Tools 9.15 | 71.00 % | 261/300 |

- El contraste principal del contrato, SENDA-TW1 (la configuración de control) contra HGS-VRPTW, dio **3.54 puntos** menos de brecha (IC 97.5 % de −4.38 a −2.74). La ventaja crece con el tamaño. SENDA-TW2 mejora a la de control en 0.10 puntos (IC 97.5 % de −0.18 a −0.02) y por eso es la que usa el Planner.
- **Límites:** con 200 clientes HGS-VRPTW sigue por delante (≈0.3 puntos). Es un presupuesto corto de 10 s; no afirmamos nada sobre corridas de minutos. VROOM y jsprit no entregaron a tiempo en la mayoría de las instancias grandes.

📘 [Guía de SENDA-TW](paper/guia_senda_tw.pdf) ([English](paper/senda_tw_guide_en.pdf)) · [Datos por tamaño](paper/datos_tw/)

### SENDA5: rutas con capacidad

En las **100 instancias X de CVRPLIB** (100 a 1,000 clientes) a 4 s, SENDA5 resolvió todas con una brecha media de **0.549 %**. La ventaja frente a FILO2, HGS, PyVRP y OR-Tools es estadísticamente significativa; frente a AILS-II no lo es.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/readme/senda5-brecha-oscuro.svg">
  <img src="docs/img/readme/senda5-brecha-claro.svg" width="100%" alt="Brecha media en 98 instancias comunes: SENDA5 0,534 %, AILS-II 0,581 %, FILO2 0,707 %, HGS 1,694 %, PyVRP 2,210 %, OR-Tools 7,810 %.">
</picture>

📊 [Resultados completos y límites](docs/SENDA5.md) · [Resumen de la auditoría (JSON)](docs/senda5_auditoria.json)

## Algoritmos para estudio

El repositorio conserva **todos los algoritmos puros**, no sólo los que usa el Planner: SENDA, SENDA2, SENDA3, SENDA5 y SENDA-TW para ruteo, y puntos extremos, P3L y H4 para el acomodo 3D. Cada uno está en un solo archivo de C++ sin dependencias, con una cabecera que explica qué cambió frente al anterior, y se puede correr por separado sobre instancias de la literatura:

```bash
python -m lattimex cvrp X-n101-k25.vrp --router senda3 --puro   # SENDA3 tal cual, sin el selector por tamaño
python -m lattimex vrptw C101.txt --time 10                       # SENDA-TW
python -m lattimex pack cajas.json --empacador h4                 # H4 sobre una ruta
```

📖 [Mapa de algoritmos, fuentes y guías](docs/ALGORITMOS.md)

## Desde el código

Para Linux, macOS o Windows, o para modificar el motor. **Requisitos:** Python 3.10+ y un compilador de C++ (o `python -m pip install ziglang`).

```bash
git clone https://github.com/Erick-MF28/lattimex.git && cd lattimex
python -m pip install -r requirements.txt
python -m lattimex build                                                   # compila los núcleos
python -m lattimex map --bbox 20.47,-100.52,20.82,-100.22 --name queretaro  # mapa vial (OpenStreetMap)
python -m lattimex serve                                                   # Planner en http://127.0.0.1:8765/
```

En otra terminal, cree la primera cuenta y entre al Planner con ella:

```bash
python herramientas/implementador.py inicial --usuario administrador --nombre "Su nombre" --datos data
```

> [!TIP]
> `python -m lattimex doctor` revisa la instalación y `python -m lattimex app` abre la ventana de inicio sin terminal.

## Úselo a su manera

| Si quiere… | Use | Más información |
|---|---|---|
| Planear la operación diaria con mapa, ventanas y vista 3D | El **Planner** | [Guía de implementación](paper/guia_implementacion.pdf) |
| Conectar su ERP, WMS o TMS | La **API local**: recibe guías, ventanas y flota; devuelve rutas, horarios y acomodo | [API local](docs/API_LOCAL.md) |
| Resolver una instancia de Solomon u Homberger | `python -m lattimex vrptw C101.txt --time 10` | [Guía de SENDA-TW](paper/guia_senda_tw.pdf) |
| Resolver una instancia de CVRPLIB | `python -m lattimex cvrp X-n101-k25.vrp --time 4` | [SENDA5](docs/SENDA5.md) |
| Estudiar o comparar los algoritmos | `--router senda` … `senda5`, `--puro`, `--empacador h4` | [Algoritmos para estudio](docs/ALGORITMOS.md) |
| Acomodar sólo las cajas de una ruta | `python -m lattimex pack cajas.json` | [Arquitectura](docs/ARCHITECTURE.md) |

## Implementación en su empresa

El software es gratuito. Si prefiere que lo instalemos y lo dejemos funcionando, ofrecemos **implementación, integración y capacitación**:

| Pregunta | Respuesta |
|---|---|
| **¿Dónde quedan los datos?** | En sus equipos. El Planner funciona sin internet una vez descargado el mapa. |
| **¿Cómo se conecta con nuestro sistema?** | Por CSV desde el primer día, o con la [API local](docs/API_LOCAL.md) para una conexión automática. |
| **¿Funciona en varias computadoras?** | Sí, en la red de la oficina, con una cuenta por persona y roles de planeación, despacho, administración y consulta. |
| **¿Cómo se cotiza?** | Díganos sus centros de salida, sus unidades, las entregas de un día típico y los sistemas que quiere conectar. |

<p align="center">
<a href="mailto:contacto@lattimex.com"><b>✉ contacto@lattimex.com</b></a> &nbsp;·&nbsp; <a href="https://lattimex.com"><b>lattimex.com</b></a>
</p>

## Desarrollo e investigación

```bash
python -m unittest discover -s tests/engine                                    # motor, ventanas y acomodo
python -m unittest tests.test_senda3 tests.test_senda5 tests.test_local_api -v  # núcleos y API
python -m unittest discover -s tests/planner                                   # registro y bitácora
python -m lattimex probe                                                       # huella determinista
```

- **Guías educativas:** [SENDA](paper/guia_senda.pdf), [SENDA2](paper/guia_senda2.pdf), [SENDA3](paper/guia_senda3.pdf) y [SENDA-TW](paper/guia_senda_tw.pdf). Bibliografía en las [notas académicas](docs/ACADEMIC_NOTES.md).
- **Código:** [algoritmos para estudio](docs/ALGORITMOS.md) · [núcleos nativos](native/) · [motor](lattimex/engine/) · [servidor](lattimex/server.py) · [Planner](lattimex/planner_v2/) · [pruebas](tests/) · [procedencia del código](AUTHORSHIP.md).
- **Citar:** use [CITATION.cff](CITATION.cff) o el botón *Cite this repository* de GitHub.

## Licencias

| Componente | Licencia |
|---|---|
| Planner, motor, servidor, herramienta de configuración y generador de mapas | [MIT](LICENSE). Permite usarlos, modificarlos y distribuirlos, también con fines comerciales, si se conservan los avisos. |
| Guías educativas (`paper/`) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es) |
| Datos de calles | © colaboradores de OpenStreetMap, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/) |
| Marca «LATTIMEX» y logotipo | La licencia MIT no los cubre. Ver [NOTICE](NOTICE). |

Bibliotecas y fuentes de terceros (Leaflet, model-viewer, Manrope, JetBrains Mono, Black Ops One y dependencias de Python): [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Apoye el proyecto

LATTIMEX es gratuito y de código abierto. Si el Planner, el motor o las guías le resultan útiles, su donación financia el mantenimiento, nuevas funciones y más material educativo. Para patrocinar una función o una integración, escriba a contacto@lattimex.com.

<p align="center">
<a href="https://www.paypal.com/donate/?hosted_button_id=ZAAQQDBG2C4ZE"><img src="https://img.shields.io/badge/%E2%99%A5%20Donar%20con%20PayPal-2747d9?style=for-the-badge" alt="Donar a LATTIMEX con PayPal"></a>
<br><sub>Donaciones únicas, mensuales o anuales, con tarjeta o cuenta de PayPal.</sub>
</p>

<p align="center"><sub>Hecho en Querétaro, México · <a href="https://lattimex.com">lattimex.com</a></sub></p>
