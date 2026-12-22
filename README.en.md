<div align="center">

<img src="docs/img/lattimex-marca.svg" width="300" alt="LATTIMEX · Rutas que caben.">

### Routes, delivery windows and load placement in one plan, computed on your own computer

A **ready-to-install Planner**, the **optimization engine** that drives it<br>
and the **research** behind it. All under the MIT license.

[![Version](https://img.shields.io/badge/version-2.1.0-2747d9)](CHANGELOG.md)
[![Cores](https://img.shields.io/badge/cores-SENDA5%20%C2%B7%20SENDA--TW-2747d9)](#results)
[![Tests](https://github.com/Erick-MF28/lattimex/actions/workflows/ci.yml/badge.svg)](https://github.com/Erick-MF28/lattimex/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-f59e0b)](LICENSE)
[![Windows](https://img.shields.io/badge/installer-Windows-5f6779)](https://github.com/Erick-MF28/lattimex/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-5f6779)](pyproject.toml)

[**⬇ Download the Planner**](https://github.com/Erick-MF28/lattimex/releases/latest) · [Implementation guide](paper/implementation_guide_en.pdf) · [Tour](#planner-tour) · [Results](#results) · [From source](#from-source) · [Español](README.md)

</div>

<br>

<p align="center"><img src="docs/img/planner2/rutas-mapa.webp" width="100%" alt="Comercial Planner, Optimization view: six routes on the Monterrey road network, each with its vehicle, driver, deliveries, cost and load."></p>

<p align="center"><sub>Comercial Planner 2.0 with demo data: 160 fictitious waybills in Monterrey, Mexico, three light trucks and three Hino trucks, with delivery windows. Tiles © Esri; streets © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>. The Planner's interface is in Spanish.</sub></p>

## What is in this repository

<table>
<tr>
<td width="33%" valign="top">
<h4>🖥️ A Planner you can install</h4>
<b>Comercial Planner</b> installs on Windows and runs in the browser. Waybills, fleet and drivers, optimization with delivery windows, 3D load placement, numbered loading and unloading sheets, role-based accounts, an audit log and a network mode for the office.
<br><br><a href="https://github.com/Erick-MF28/lattimex/releases/latest">Download</a> · <a href="paper/implementation_guide_en.pdf">Implementation guide</a>
</td>
<td width="33%" valign="top">
<h4>⚙️ The engine</h4>
C++ cores: <b>SENDA5</b> for capacitated routing, <b>SENDA-TW</b> for time windows, and <b>P3L</b> and <b>H4</b> for 3D loading. A local server with an API, OpenStreetMap road maps and commands to solve benchmark instances.
<br><br><a href="docs/en/ARCHITECTURE.md">Architecture</a> · <a href="docs/en/API_LOCAL.md">Local API</a>
</td>
<td width="33%" valign="top">
<h4>📚 The research</h4>
The pure algorithms, each in one C++ file, and educational guides that explain how they work, how they were measured against reference solvers and where they do not win.
<br><br><a href="docs/en/ALGORITHMS.md">Algorithms for study</a> · <a href="paper/senda_tw_guide_en.pdf">SENDA-TW guide</a>
</td>
</tr>
</table>

## Install on Windows

**Upgrading to 2.1.0.** If you come from 2.0.12 or earlier, rebuild the map from OSM to apply one-way rules. Older maps still open and plans generated with them require review.

1. Download `ComercialPlanner-2.1.0-setup.exe` and `implementador-2.1.0-windows.zip` from the local build or from [Releases](https://github.com/Erick-MF28/lattimex/releases) once version 2.1.0 is listed.
2. Install the Planner and open it from the Start menu. The first time, choose your city and click **Prepare map**. The Planner opens in English or Spanish, following your Windows language; the **ES | EN** switch in the top bar changes it.
3. With the setup tool, create your account and register your distribution centers, vehicles and drivers:

```powershell
.\implementador.exe inicial --usuario administrador --nombre "Your name"
.\implementador.exe --login administrador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899
.\implementador.exe --login administrador catalogo --vehiculos vehiculos.csv --operarios operarios.csv
```

The [implementation guide](paper/implementation_guide_en.pdf) explains each step, the account roles, how to use it from several office computers and what to do if something fails. The installer has no digital signature, so Windows may ask for **More info → Run anyway**. Before installing, check that the download is the published one: each file's SHA-256 hash is listed on the release page.

```powershell
Get-FileHash .\ComercialPlanner-2.1.0-setup.exe -Algorithm SHA256
```

> [!NOTE]
> Data stays in `%LOCALAPPDATA%\ComercialPlanner`. The Planner does not send your operational data to the internet. When online, it downloads your city's streets once and the map background (Esri tiles); if you enable them, it looks up public fuel prices or sends password-recovery e-mails. Without internet it keeps working with the local streets.

## Planner tour

<table>
<tr>
<td width="50%" valign="top">
<img src="docs/img/planner2/flota-3d.webp" width="100%" alt="Fleet: a Nissan NP300 stake truck's card with its 250 × 185 × 150 cm cargo box drawn over the vehicle's 3D model.">
<p><b>1 · Your fleet with real dimensions.</b> Each vehicle with its cargo box, capacity, doors, fuel efficiency, fuel type and costs. If you have a 3D model of the vehicle (GLB), it is shown and can be rotated.</p>
</td>
<td width="50%" valign="top">
<img src="docs/img/planner2/rutas-mapa.webp" width="100%" alt="Optimization: colored routes on the Monterrey road network and the route list with cost and load.">
<p><b>2 · Routes on real streets.</b> Choose vehicles, departure time and drivers. The engine respects capacity, delivery windows and the work day. Whatever cannot be delivered is reported with its reason.</p>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/img/planner2/acomodo-3d.webp" width="100%" alt="Loading and dispatch: verified 3D placement of 148 boxes in a Hino truck, with the unloading list per stop.">
<p><b>3 · Verified 3D loading.</b> Every box in its place, respecting weight, support, fragility, non-stackable packages and unloading order through the door. You can step through it box by box.</p>
</td>
<td width="50%" valign="top">
<img src="docs/img/planner2/hoja-carga.webp" width="100%" alt="Numbered loading sheet: plan and section of the cargo box on a grid of sections, lanes and levels, with the position of each box.">
<p><b>4 · Numbered loading and unloading sheets.</b> The position of each box by section, lane and level for the yard, and the delivery order for the driver. Everything goes to the audit log.</p>
</td>
</tr>
</table>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/readme/flujo-oscuro-en.svg">
  <img src="docs/img/readme/flujo-claro-en.svg" width="100%" alt="Five-step flow: orders and fleet, road map, routing, 3D loading and verification, all on the user's computer.">
</picture>

The Planner and the engine run on the same computer. The server listens on `127.0.0.1` (or on the local network if you enable it), asks for a user name and password, and records every change in an audit log with a hash chain ([security](docs/en/SECURITY.md)).

| Piece | What it does | Where |
|---|---|---|
| **SENDA5** | Capacitated routing (CVRP). Used without delivery windows and with equal vehicles. | [`native/senda5_core.cpp`](native/senda5_core.cpp) |
| **SENDA-TW** | Routing with hard time windows (VRPTW): it may wait, never delivers outside the window and returns before the work day closes. Since 2.1 it also assigns mixed fleets without windows. | [`native/senda_tw_core.cpp`](native/senda_tw_core.cpp) · [`engine/ventanas.py`](lattimex/engine/ventanas.py) |
| **P3L and H4** | 3D loading with weight, support, fragility, non-stackable packages and unloading order by door. H4 is the second attempt when P3L does not place everything. | [`native/p3l.cpp`](native/p3l.cpp) · [`native/h4.cpp`](native/h4.cpp) |
| **Plan polishing** | Since 2.1, once the plan is ready, it uses the remaining time to remove kilometers and checks the load again after every change. | [`engine/cierre.py`](lattimex/engine/cierre.py) |
| **Server and Planner** | Local API, SQLite, role-based accounts, document numbers, audit log and the web interface. | [`lattimex/server.py`](lattimex/server.py) · [`lattimex/planner_v2/`](lattimex/planner_v2/) |
| **Setup tool** | Accounts, depots, map, catalog, images, e-mail and network mode. | [`herramientas/`](herramientas/) |

## Results

Each core is measured against reference solvers on public benchmark instances, with the same clock for all, one thread and independent verification of every route. Results are published with their limits.

### Planner 2.1: requests that can be dispatched

Synthetic requests on the streets of Querétaro and Monterrey, using the Planner's own time limits. The code was frozen before both panels were generated, and every request comes with a checked loading plan, so all of them have a solution. An independent checker reviewed every plan.

| Panel | Requests | 2.0.13 | **2.1.0** |
|---|---:|---:|---:|
| General cargo: equal and mixed fleets, with and without time windows | 32 | 27 | **32** |
| Long items | 24 | 1 | **24** |

- On the 27 general cargo cases both versions solve, 2.1.0 drives **5.9 % less** (95 % CI 3.0 to 9.1 %) and never more.
- **Limits:** these are synthetic orders, not real working days. The 5 extra general cargo requests are not conclusive on their own (p = 0.06). The last return can be later within the shift, by up to 37 min in one case. [Data for every run](docs/planner_2_1_medicion.csv).

### SENDA-TW: time windows

On **60 Gehring and Homberger instances** (200 to 1,000 customers), five seeds and **10 seconds** per run, under a contract frozen before running:

| Solver | Mean gap to the best known solution | Runs with a solution |
|---|---:|---:|
| **SENDA-TW2** (the Planner's) | **0.94 %** | 300/300 |
| PyVRP 0.14.1 | 3.24 % | 300/300 |
| HGS-VRPTW | 4.58 % | 296/300 |
| OR-Tools 9.15 | 71.00 % | 261/300 |

- The contract's main contrast, SENDA-TW1 (the control configuration) against HGS-VRPTW, gave a gap **3.54 points** lower (97.5 % CI −4.38 to −2.74). The lead grows with size. SENDA-TW2 improves on the control by 0.10 points (97.5 % CI −0.18 to −0.02), which is why the Planner uses it.
- **Limits:** with 200 customers HGS-VRPTW is still ahead (≈0.3 points). This is a short 10 s budget; we claim nothing about runs of minutes. VROOM and jsprit missed the deadline on most large instances.

📘 [SENDA-TW guide](paper/senda_tw_guide_en.pdf) ([Español](paper/guia_senda_tw.pdf)) · [Data by size](paper/datos_tw/)

### SENDA5: capacitated routes

On the **100 X instances of CVRPLIB** (100 to 1,000 customers) at 4 s, SENDA5 solved all of them with a mean gap of **0.549 %**. Its lead over FILO2, HGS, PyVRP and OR-Tools is statistically significant; over AILS-II it is not.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/readme/senda5-brecha-oscuro-en.svg">
  <img src="docs/img/readme/senda5-brecha-claro-en.svg" width="100%" alt="Mean gap on 98 common instances: SENDA5 0.534%, AILS-II 0.581%, FILO2 0.707%, HGS 1.694%, PyVRP 2.210%, OR-Tools 7.810%.">
</picture>

📊 [Full results and limits](docs/en/SENDA5.md) · [Audit summary (JSON)](docs/senda5_auditoria.json)

## Algorithms for study

The repository keeps **every pure algorithm**, not only the ones the Planner uses: SENDA, SENDA2, SENDA3, SENDA5 and SENDA-TW for routing, and extreme points, P3L and H4 for 3D loading. Each lives in a single C++ file with no dependencies, with a header explaining what changed from the previous one, and can be run on its own on benchmark instances:

```bash
python -m lattimex cvrp X-n101-k25.vrp --router senda3 --puro   # SENDA3 as is, without the size selector
python -m lattimex vrptw C101.txt --time 10                       # SENDA-TW
python -m lattimex pack boxes.json --empacador h4                 # H4 on one route
```

📖 [Map of algorithms, sources and guides](docs/en/ALGORITHMS.md)

## From source

For Linux, macOS or Windows, or to modify the engine. **Requirements:** Python 3.10+ and a C++ compiler (or `python -m pip install ziglang`).

```bash
git clone https://github.com/Erick-MF28/lattimex.git && cd lattimex
python -m pip install -r requirements.txt
python -m lattimex build                                                   # compile the cores
python -m lattimex map --bbox 20.47,-100.52,20.82,-100.22 --name queretaro  # road map (OpenStreetMap)
python -m lattimex serve                                                   # Planner at http://127.0.0.1:8765/
```

In another terminal, create the first account and sign in to the Planner with it:

```bash
python herramientas/implementador.py inicial --usuario administrador --nombre "Your name" --datos data
```

> [!TIP]
> `python -m lattimex doctor` checks the installation and `python -m lattimex app` opens the start window without a terminal.

## Use it your way

| If you want to… | Use | More information |
|---|---|---|
| Plan the daily operation with a map, windows and 3D view | The **Planner** | [Implementation guide](paper/implementation_guide_en.pdf) |
| Connect your ERP, WMS or TMS | The **local API**: receives waybills, windows and fleet; returns routes, schedules and loading | [Local API](docs/en/API_LOCAL.md) |
| Solve a Solomon or Homberger instance | `python -m lattimex vrptw C101.txt --time 10` | [SENDA-TW guide](paper/senda_tw_guide_en.pdf) |
| Solve a CVRPLIB instance | `python -m lattimex cvrp X-n101-k25.vrp --time 4` | [SENDA5](docs/en/SENDA5.md) |
| Study or compare the algorithms | `--router senda` … `senda5`, `--puro`, `--empacador h4` | [Algorithms for study](docs/en/ALGORITHMS.md) |
| Place only the boxes of one route | `python -m lattimex pack cajas.json` | [Architecture](docs/en/ARCHITECTURE.md) |

## Implementation for your company

The software is free. If you would rather have us install it and leave it running, we offer **implementation, integration and training**:

| Question | Answer |
|---|---|
| **Where does the data live?** | On your computers. The Planner works offline once the map is downloaded. |
| **How does it connect to our system?** | Via CSV from day one, or through the [local API](docs/en/API_LOCAL.md) for an automatic connection. |
| **Does it work on several computers?** | Yes, on the office network, with one account per person and planning, dispatch, administration and read-only roles. |
| **How is it quoted?** | Tell us your depots, your vehicles, the deliveries of a typical day and the systems you want to connect. |

<p align="center">
<a href="mailto:contacto@lattimex.com"><b>✉ contacto@lattimex.com</b></a> &nbsp;·&nbsp; <a href="https://lattimex.com"><b>lattimex.com</b></a>
</p>

## Development and research

```bash
python -m unittest discover -s tests/engine                                    # engine, windows and loading
python -m unittest tests.test_senda3 tests.test_senda5 tests.test_local_api -v  # cores and API
python -m unittest discover -s tests/planner                                   # audit log
python -m lattimex probe                                                       # deterministic fingerprint
```

- **Educational guides:** [SENDA](paper/senda_guide_en.pdf), [SENDA2](paper/senda2_guide_en.pdf), [SENDA3](paper/guia_senda3.pdf) (Spanish) and [SENDA-TW](paper/senda_tw_guide_en.pdf). Bibliography in the [academic notes](docs/en/ACADEMIC_NOTES.md).
- **Code:** [algorithms for study](docs/en/ALGORITHMS.md) · [native cores](native/) · [engine](lattimex/engine/) · [server](lattimex/server.py) · [Planner](lattimex/planner_v2/) · [tests](tests/) · [code provenance](docs/en/AUTHORSHIP.md).
- **Cite:** use [CITATION.cff](CITATION.cff) or GitHub's *Cite this repository* button.

## Licenses

| Component | License |
|---|---|
| Planner, engine, server, setup tool and map builder | [MIT](LICENSE). You may use, modify and distribute them, commercially too, as long as the notices are kept. |
| Educational guides (`paper/`) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Street data | © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/) |
| "LATTIMEX" name and logo | Not covered by the MIT license. See [NOTICE](NOTICE). |

Third-party libraries and fonts (Leaflet, model-viewer, Manrope, JetBrains Mono, Black Ops One and Python dependencies): [THIRD_PARTY_LICENSES.md](docs/en/THIRD_PARTY_LICENSES.md).

## Support the project

LATTIMEX is free and open source. If the Planner, the engine or the guides are useful to you, your donation funds maintenance, new features and more educational material. To sponsor a feature or an integration, write to contacto@lattimex.com.

<p align="center">
<a href="https://www.paypal.com/donate/?hosted_button_id=ZAAQQDBG2C4ZE"><img src="https://img.shields.io/badge/%E2%99%A5%20Donate%20with%20PayPal-2747d9?style=for-the-badge" alt="Donate to LATTIMEX with PayPal"></a>
<br><sub>One-time, monthly or yearly donations, by card or PayPal account.</sub>
</p>

<p align="center"><sub>Made in Querétaro, Mexico · <a href="https://lattimex.com">lattimex.com</a></sub></p>
