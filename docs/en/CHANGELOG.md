# Changes

## 2.1.0 — December 22, 2026

**More operations ready to dispatch, fewer kilometers.** On new requests no version had seen, 2.1.0 gets 32 of 32 general cargo requests ready (2.0.13: 27) and 24 of 24 with long items (2.0.13: 1). These are synthetic orders on real streets; [results and limits](../../README.en.md#results).

**Planner**

- The route detail tells you when a vehicle can leave later and return at the same time, for example "It can leave at 08:35 and still return at the same time, avoiding 35 min of waiting". It does not change the departure you chose.
- With a mixed fleet and no time windows, departure and return times now come from the engine instead of an estimate.

**Documentation**

- [Implementation guide as a PDF](../../paper/implementation_guide_en.pdf), with contents, screenshots and a checklist.

**Engine**

- **Long items:** reinsertion that considers the load while assigning stops (`native/reinsert3d.cpp`), plus side-by-side loading.
- **Mixed fleet without time windows:** SENDA-TW assigns stops across all vehicles using the shift as the schedule. Stops used to stay fixed to each vehicle, and the answer could exceed the time limit.
- **Routes that do not fit:** it tries the reverse direction, moves, swaps and searches how many stops to take out. If time remains, it tries another assignment.
- **Shift without time windows:** only the routes that return late are adjusted. A plan is no longer replaced by one with more kilometers and a later return.
- **Plan polishing:** once the plan is ready, the remaining time is used to remove kilometers. Every change keeps the service, does not delay the last return and checks the load again.
- **Time limit:** R3L and the repairs share one deadline.
- **Study options:** the `adaptive` field of the API turns each step off separately.

**Known limits.** The engine minimizes kilometers and does not balance work between vehicles. With very tight loads the result can vary between runs because it depends on the time available.

## 2.0.13 — December 2026

- SENDA5 restores route and position indices correctly after rolling back moves.
- SENDA-TW2 checks the assigned vehicle, departure, time windows and 3D loading. It tries moving or swapping orders before leaving stops unassigned. An unavailable time-window library now stops jobs that require it.
- The Planner distinguishes exact and maximum fleet sizes, supports strict unloading order and displays coverage and dispatch status.
- New maps use a directed road graph. The server checks each selected path and the return trip against the distance matrix. Rebuild older maps from OSM.
- Results include the map fingerprint, engine information, stage timings and seed. The API accepts an optional travel-time matrix. CVRP adds the `--reloj-completo` command-line flag.

## 2.0.12 — December 2026

**The Planner in English or Spanish.** Everything the user sees now has an English version; the code and the
Spanish text are unchanged.

- **Planner** (`lattimex/planner_v2/i18n.js`, `i18n_en.js`): on first use it follows the browser or Windows
  language and switches with **ES | EN** in the top bar or on the sign-in screen (remembered by the browser).
  It translates screens, loading and unloading sheets, engine notices, server messages, confirmation boxes
  and the WhatsApp message; dates and numbers follow the language. Data you enter (names, addresses, notes)
  and CSV column names are not translated.
- **Start window:** opens the Planner the first time in the Windows language.
- **Setup tool:** messages and help in English with Windows in English or `LTX_LANG=en`; commands, options
  and CSV columns stay the same.
- **Installer:** asks for the language (Spanish or English), including the question about deleting data.
- How to add or fix texts: [TRANSLATING.md](TRANSLATING.md).

## 2.0.11 — December 4, 2026

**The installable Planner joins the repository, under the MIT license.** Up to 1.3.0 this repository held the
engine and the research, and the Planner lived only on lattimex.com. From this version it includes
**Comercial Planner**, a complete application that installs on Windows (or runs from source on any system) and
is used from the browser, with engine `lattimex-engine-2.0.0`. Its interface is in Spanish.

- **Planner** (`lattimex/planner_v2/`): operations and waybills with several packages, CSV import with per-row
  validation, delivery windows, optimization with the chosen vehicles, departure time and drivers, routes on
  the road map, undeliverable waybills with their reason, step-by-step 3D loading, numbered loading and
  unloading sheets, daily dashboard, fleet with 3D models (GLB), fuel, work day and history.
- **Accounts and records:** mandatory sign-in (scrypt, lockout after 5 attempts), implementer, administration,
  planning, dispatch and read-only roles; `CLASS-DDMMYY-NNNNN` document numbers, immutable documents and an
  audit log with a hash chain; concurrent editing with revision control.
- **SENDA-TW** (`native/senda_tw_core.cpp`, `lattimex/engine/ventanas.py`): routing with hard time windows.
  Used when any waybill has a window; without windows SENDA5 is used. It never delivers outside a window:
  whatever does not fit is reported with its reason and the suggestion to add a vehicle or leave it for the
  next operation. Results in the new guide, [paper/senda_tw_guide_en.pdf](../../paper/senda_tw_guide_en.pdf).
- **H4** (`native/h4.cpp`): second 3D packer when P3L does not place everything, capped at 6 s per optimization.
- **Low loading** for non-stackable packages: if placement is rejected because something sits on top of a
  non-stackable package, it is retried reserving its column, so the load stays low and easy to unload.
- **Setup tool** (`herramientas/implementador.py`, also as `implementador.exe`): accounts, document prefix,
  depots, map, e-mail, network mode, catalog and images. [Implementation guide](IMPLEMENTATION_GUIDE.md).
- **New command** `python -m lattimex vrptw instance.txt --time 10` for Solomon and Gehring-Homberger
  instances, with independent route verification.
- **Windows installer** `ComercialPlanner-2.0.11-setup.exe` (`packaging/windows/build_comercial.ps1`);
  replaces the previous start-window installer.
- **The web Planner at lattimex.com/planner is retired:** the local server serves the Planner at its own
  address, every API route requires a user session and `https://lattimex.com` is no longer an allowed origin by
  default (`--allow-origin` remains). The `pen3q.*` contracts are kept.
- **Algorithms for study** ([ALGORITHMS.md](ALGORITHMS.md)): `cvrp --puro` runs SENDA5 or SENDA3 without the
  size selector and `pack --empacador h4` runs H4 alone; the eight cores are built and tested separately.

## 1.3.0 — November 17, 2026

**SENDA5 with the corrected clock**, engine `lattimex-engine-1.9.0`. Integrates the latest measured
variant (November 15), with local search on reinserted customers and free-fleet route elimination.
See [SENDA5: audited results](SENDA5.md). SENDA4 is an experimental predecessor.

- `cvrp` defaults to `senda5`; historical cores remain selectable through `--router`.
- Adds `native/senda5_core.cpp` and `libsenda5`: six libraries. Fixed parameters, no experimental
  environment switches. The five historical native sources remain unchanged.
- Parallel product runs now include initial polishing in their budget; the additional 12% budget
  discount is removed for SENDA5. The existing `auto` policy for short routes is preserved.
- API: accepts `senda5`; `senda5`, `senda3` and `senda2` are aliases for the loaded current core.
  Responses report `senda5` when selected. The Planner workflow and packers are preserved.
- Audits 19,300 contracted trials and 384 corrected-clock trials, with explicit denominators,
  November 17 CVRPLIB bounds and reproducibility limits. No superiority over AILS-II at 4 s,
  or general leadership from 10 s onward, is established.
- Tests cover size selection, fallback, free/fixed fleets, directed matrices and timing. CI retains
  SENDA3, full-engine and local-API tests.

## 1.2.0 — November 12, 2026

A new routing core for large problems. Versions 1.0.0 and 1.1.0 remain available at their `v1.0.0` and
`v1.1.0` tags. The measurements are in the new guide, [paper/guia_senda3.pdf](../../paper/guia_senda3.pdf)
(in Spanish); the SENDA and SENDA2 guides are kept unchanged.

**Engine changes (`lattimex-engine-1.8.0`):**

- **SENDA3 routing by default** (`native/senda3_core.cpp`): a selector by size. Below 125 nodes (customers +
  depot) SENDA2 runs unchanged; from 125 nodes on, a loop of neighboring strings modifies the solution in
  place, so the cost of one iteration does not grow with the number of customers. The published ideas it
  builds on are listed in [ACADEMIC_NOTES.md](ACADEMIC_NOTES.md).
- **Measurement** (one thread, same clock, same session, new seeds, contract frozen before running): on 97
  X instances at 4 s, SENDA3 is 0.79 % from the best known solution, SENDA2 2.03 %, HGS-CVRP 1.78 % and
  FILO2 0.78 %. On the 32 X instances with 500 to 1,001 nodes its lead over HGS-CVRP is 2.25 points at 4 s
  and 1.23 at 30 s. Limits: below 200 nodes HGS-CVRP is still ahead, against FILO2 it is a tie, and on
  A/B/E with a fixed fleet (2 s) SENDA3 matches SENDA2 (0.065 % vs 0.062 %; HGS-CVRP 0.005 %).
- **`python -m lattimex cvrp` uses SENDA3 by default.** `--router senda2` and `--router senda` run the
  1.1.0 and 1.0.0 cores, to reproduce the earlier guides. If SENDA2 ends without a valid solution (tight
  fixed fleet), SENDA3 spends the remaining time on the new loop.
- **The Planner and the local API do not change.** The engine reports `senda3` in the `router` and
  `nucleo` fields of the response; in the request, `"router": "senda3"` and `"senda2"` are synonyms (the
  loaded core) and `"senda"` still forces the 1.0.0 one. With fewer than 6 deliveries per vehicle the
  engine keeps using the 1.0.0 SENDA core, as in 1.1.0.
- `python -m lattimex build` compiles five libraries (`libsenda3` is added); `native/senda2_core.cpp` is
  unchanged and its 1.1.0 hash still holds.
- New deterministic fingerprint (it includes the engine version).

## 1.1.0 — October 23, 2026

An advance over 1.0.0: a better routing core, a new 3D packer and the integration of both. Version
1.0.0 remains available at its `v1.0.0` tag. The measurements are in the new guide,
[paper/senda2_guide_en.pdf](../../paper/senda2_guide_en.pdf); the SENDA guide
([paper/senda_guide_en.pdf](../../paper/senda_guide_en.pdf)) is kept unchanged.

**Three ways to use the engine** (try them separately or together):

- **SENDA2 alone, classic CVRP:** `python -m lattimex cvrp X-n101-k25.vrp --time 4`. Reads CVRPLIB files
  and splits the time as in the guide's comparison. Against HGS-CVRP, on the same machine and clock:
  +0.33 gap points on 41 X instances (4 s) and +0.07 on 60 A/B/E (2 s, fixed fleet). FILO2 is stronger
  on X (0.72 % versus 1.74 % for SENDA2).
- **The packer alone:** `python -m lattimex pack boxes.json` packs one route (P3L) and checks the result
  against the constraints of Gendreau et al. (2006).
- **The full engine** (what the Planner uses): routing, packing, mediation and unloading plan.

**Engine changes (`lattimex-engine-1.7.0`):**

- **SENDA2 routing by default** (`native/senda2_core.cpp`): cached regret repair, discarding repairs that
  do not fit, and a 0.02 s polish cap per new best. With fewer than 6 deliveries per vehicle the engine
  uses the 1.0.0 SENDA core (`native/senda_core.cpp`), which was better there. It can be forced with
  `"router": "senda2" | "senda"` in the request or `LATTIMEX_ROUTER`.
- **P3L packer by default** (`native/p3l.cpp`). On the optimal routes of Tamke et al. (2026), which are
  known to fit, the 1.0.0 packer rejected 34 % to 61 % depending on the variant; P3L, 24 % to 36 %. On
  product routes of 60–97 boxes with all constraints, from at least 71 % to at least 15 % (4 % when given
  500 ms per route). If P3L does not
  place everything, the 1.0.0 packer is tried in the same variant.
- **Strict, verified unloading order:** every packing goes through a checker with Gendreau's semantics
  (it agrees with Krebs's validator on 2,436 of 2,436 packings). Fixes a 1.0.0 defect: a box of a later
  delivery could end up on top of an earlier one.
- **Transparency fix:** in 1.0.0, if a route did not fit with the unloading order, the engine relaxed it
  silently, route by route, before trying mediation. Now mediation first works with the strict order
  and only if a route still does not fit is it relaxed **and reported**: new `lifo_estricto` and
  `advertencias` fields in the response (besides the existing per-route `lifo_respetado`). On the 12
  product instances with all constraints, 1.0.0 returned 24 of 24 "feasible" plans without unloading
  order; 1.1.0 returns 19 of 24 with strict order and warns on the other 5.
- **Fleet "up to k"** (`"fleet_mode": "up_to"`, optional): the engine may use fewer vehicles than
  available. On small instances (up to 60 deliveries and 30 boxes per vehicle) it enables **R3L**, a
  routing search that checks whether the load fits at every step: on the 19 Gendreau instances with
  Tamke's optima, 284 of 285 valid solutions and +8.1 % distance at 10 s (1.0.0: 81 of 285 valid, +26 %).
  By default the fleet stays exact, as in 1.0.0.
- **Exact-fleet constructor fallback:** when the load barely fits in k vehicles, the 1.0.0 constructor
  could fail (11 of 41 X instances); it now assigns accepting overload and removes it with local search.
- Build with MinGW g++ on Windows: the GCC runtime is linked into the DLLs
  (`-static-libgcc -static-libstdc++`). Before, the DLLs depended on `libstdc++-6.dll`, which Python
  3.8+ does not look up in the PATH, and the engine did not load.
- Documented the two deterministic fingerprints by C++ standard library (zig/libc++ and
  g++/libstdc++); CI publishes its own as an annotation.
- 3D packer: with identical boxes, if the extreme-point greedy does not place them all, a layered
  pattern is tried (optimal guillotine base layout, repeated in height) and whichever places more is
  kept. Example: 40 × 30 × 30 cm boxes in a 337 × 137 × 178 cm van go from 160 to 175. Mixed loads
  do not change; neither does the deterministic fingerprint.
- New deterministic fingerprint; from this version on it includes the engine version, so it never
  matches another version's.

*Translation of [CHANGELOG.md](../../CHANGELOG.md).*

## 1.0.0 — September 30, 2026

First public release.

- Engine `lattimex-engine-1.6.0`, the same one running in production: SENDA routing in C++ with a
  parallel portfolio, effective capacity, native 3D packer, fixed-fleet mediation and unloading plan
  by door. Deterministic fingerprint: `6457b2dd44660773` with zig/libc++ (see [AUTHORSHIP.md](AUTHORSHIP.md)).
- Local server (`python -m lattimex serve`) for the LATTIMEX Planner: listens on 127.0.0.1 only,
  accepts only the Planner's origin, validates Host and uses a session token per start.
  - A single server per port (on Windows, `SO_EXCLUSIVEADDRUSE`): a second server fails with a clear
    error instead of silently sharing the port.
  - `--allow-origin` adds allowed origins; lattimex.com is always allowed.
  - The portfolio uses up to 4 threads (configurable with `LATTIMEX_THREADS`).
  - The distance matrix is computed in the background when the shipments are placed and reused while
    the deliveries do not change (300 deliveries: ~24 s per run in the Planner, versus ~60 s if it
    were recomputed every time).
  - The active operation and shipments captured but not saved (draft) are kept when the Planner is
    closed or the server restarts.
  - Automatic fuel price (median of current CRE prices near the distribution center) or manual
    (`/api/settings/fuel`).
  - `--data FOLDER` chooses the data folder (database, results and maps) in any command.
  - Deletion of shipments and saved runs (`DELETE /api/instances/<id>/guides/<shipment>`,
    `DELETE /api/planning-runs[/id]`).
- Own maps from OpenStreetMap (`python -m lattimex map`): road graph for the engine and own street
  layer; computation uses no external services (the Planner only requests OpenStreetMap tiles as a
  visual background).
- Portable build (`python -m lattimex build`) with g++, clang++ or `ziglang`.
- Start window without a terminal (`python -m lattimex app`): starts the engine, prepares the city
  map, opens the Planner and changes the data folder. Packaged as a Windows application and installer
  (`packaging/windows/`).
- Educational guide to the routing core in `paper/` (CC BY 4.0), in Spanish and English, with a
  section on computational complexity and one for repeating the measurements.
- Provenance notices for Mulberry32 (Tommy Ettinger, CC0-1.0), distinction between OpenStreetMap
  data and images, and license notice of the guide included in the PDF and its metadata.
- Tests: 42 for the engine, 72 C++/Python equivalence cases for the packer, 13 for the server and the
  deterministic fingerprint (`python -m lattimex probe`).
