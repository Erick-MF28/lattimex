# Using the Planner

*[Versión en español](../PLANNER.md)*

Since version 2.0 the Planner ships in this repository (`lattimex/planner_v2/`) and is served by the local
server itself. No external page is needed. The interface is in English or Spanish: it follows the browser language and switches with **ES | EN** in the top bar.

- **With the Windows installer:** open **Comercial Planner** from the Start menu; the browser opens
  `http://127.0.0.1:8770/`. Step by step in the [implementation guide](../../paper/implementation_guide_en.pdf).
- **From source:** `python -m lattimex serve` and open `http://127.0.0.1:8765/`. Create the first account with
  `python herramientas/implementador.py inicial --usuario administrador --nombre "Your name" --datos data`.

Every view asks for a user name and password. Accounts and roles are created with the setup tool
([`herramientas/LEEME.md`](../../herramientas/LEEME.md), Spanish).

## Where your data is stored

| Installation | Data folder |
|---|---|
| Windows installer | `%LOCALAPPDATA%\ComercialPlanner\data` |
| From source | `data/` inside the repository, or another with `--data` or `LATTIMEX_HOME` |

| File | Content |
|---|---|
| `lattimex.sqlite3` | Accounts, fleet, drivers, depots, operations, waybills, runs, numbered documents and audit log. |
| `resultados/` | Full result of each run (JSON). |
| `maps/` | Road maps built with `python -m lattimex map` or **Preparar mapa**. |

Back up that folder to back up the whole operation. `python -m lattimex serve --data D:\ops\client_a` uses
another folder (created if missing; copy `maps/` there or build the map with `--data`).

## Fuel price

Each route's cost uses the price per liter chosen in **Flota → Combustible** (Fleet → Fuel):

- **Automatic (CRE).** The server downloads the public list of current prices from Mexico's Energy Regulatory
  Commission and uses the median of stations within 25 km of the operation's depot (fewer than five: the
  national median). Refreshed every 12 hours or with *Actualizar ahora*. Mexico only.
- **Manual.** Type the price your company pays; no lookup is made.

Each run stores the price it was computed with, so earlier results do not change.

## Another port and other computers

```bash
python -m lattimex serve --port 9000
```

To use it from other office computers, enable network mode with the setup tool
(`red --activar --hosts <fixed IP>`). Details and warnings in the [implementation guide](IMPLEMENTATION_GUIDE.md#7-several-computers-optional)
and in [SECURITY.md](SECURITY.md).

## Browsers

Desktop Chrome, Edge and Firefox. Safari has not been tested.

## What data travels

Everything travels between the browser and the local server (fleet, waybills, results), without leaving the
computer or the office network. When online, the browser requests map background tiles from
`server.arcgisonline.com` (Esri) and the server downloads, only when you ask, OpenStreetMap streets, public CRE
prices, or sends recovery e-mails through your SMTP server. Waybills, routes, costs and addresses are not sent
to any service.
