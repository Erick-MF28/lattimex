# Comercial Planner para Windows

*English below.*

Un instalador que deja en el menú Inicio el acceso **Comercial Planner**. Al abrirlo, una ventana arranca
el motor local, prepara el mapa de su ciudad la primera vez (se descarga una sola vez de OpenStreetMap) y
abre el Planner en el navegador, en `http://127.0.0.1:8770/`.

- Se instala para el usuario actual, sin permisos de administrador.
- Incluye Python, el motor compilado (SENDA5, SENDA-TW, P3L y H4) y sus dependencias.
- Los datos quedan en `%LOCALAPPDATA%\ComercialPlanner` y no se envían a ningún servidor.
- Las cuentas, los CEDIS, el catálogo y el modo red se configuran con `implementador.exe`
  ([guía de implementación](../../paper/guia_implementacion.pdf)).

## Construir el instalador y la herramienta

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build_comercial.ps1
```

Requiere Python 3.11 (`py -3.11`) y, para el instalador, [Inno Setup 6](https://jrsoftware.org/isinfo.php).
Genera `dist\ComercialPlanner-2.x.y-setup.exe` y `dist\usb\implementador\implementador.exe`.

La misma ventana existe sin instalador: `python -m lattimex app`.

El logotipo y el ícono de `lattimex/assets/` y `lattimex/planner_v2/marca/` son parte de la marca LATTIMEX
y no están cubiertos por la licencia MIT (ver [NOTICE](../../NOTICE)).

---

## English

An installer that adds a **Comercial Planner** entry to the Start menu. When opened, a window starts the
local engine, prepares your city map the first time (downloaded once from OpenStreetMap) and opens the
Planner in the browser at `http://127.0.0.1:8770/`.

- Installs for the current user, without administrator rights.
- Bundles Python, the compiled engine (SENDA5, SENDA-TW, P3L and H4) and its dependencies.
- Data lives in `%LOCALAPPDATA%\ComercialPlanner` and is never sent to a server.
- Accounts, depots, catalog and network mode are set up with `implementador.exe`
  ([implementation guide](../../paper/implementation_guide_en.pdf)).

Build both with `packaging\windows\build_comercial.ps1` (Python 3.11; Inno Setup 6 for the setup file).
The same window is available without the installer: `python -m lattimex app`.

The logo and icon in `lattimex/assets/` and `lattimex/planner_v2/marca/` are part of the LATTIMEX
trademark and are not covered by the MIT license (see [NOTICE](../../NOTICE)).
