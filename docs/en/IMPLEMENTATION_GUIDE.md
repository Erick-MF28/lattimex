# Implementation guide · Comercial Planner 2.1.0

**Upgrading to 2.1.0.** If you come from 2.0.12 or earlier, rebuild the map: in the Comercial Planner window click **Map…** and then **Prepare map**. Routes will then follow one-way streets. Older maps still open, but their routes stay pending review.

📄 [Download this guide as a PDF](../../paper/implementation_guide_en.pdf) · [Español](../GUIA_IMPLEMENTACION.md)

This guide takes a Windows computer from scratch to the first optimized operation: install the Planner, create the accounts, register the distribution centers, prepare the map, load the fleet and the drivers, and, if needed, open it to other computers in the office. Users can follow it on their own, or the person implementing it in a company can.

Everything runs on your computer. Data is stored in `%LOCALAPPDATA%\ComercialPlanner` and is never sent to a server.

> The Planner's interface is in English or Spanish (ES | EN in the top bar; the first time it follows the browser or Windows language). Setup-tool commands, options and CSV column names are in Spanish and are shown exactly as the software expects them; the tool's messages follow the Windows language, or set `LTX_LANG=en`.

## 0. What you need

| File | Purpose | Where |
|---|---|---|
| `ComercialPlanner-2.1.0-setup.exe` | Installs the Planner, the local server and the engine | [Releases](https://github.com/Erick-MF28/lattimex/releases) |
| `implementador-2.1.0-windows.zip` | Setup tool: accounts, depots, map, catalog, images, e-mail and network | [Releases](https://github.com/Erick-MF28/lattimex/releases) |
| Your vehicle and driver CSV files | Fleet catalog | Templates in the `plantillas` folder of the tool |

Requirements: 64-bit Windows 10 or 11 and a current browser (Edge, Chrome or Firefox). Downloading your city map requires internet once.

To build from source instead, see [Windows packaging](../../packaging/windows/README.md): `packaging\windows\build_comercial.ps1` produces the same installer and tool.

## 1. Install the Planner

1. Sign in to Windows with the account of the person who will use the Planner. Installation is per Windows user.
2. Check the download: in PowerShell, `Get-FileHash .\ComercialPlanner-2.1.0-setup.exe` must give the SHA-256 hash published on the release page. If it does not match, do not install it.
3. Run `ComercialPlanner-2.1.0-setup.exe`. The installer has no digital signature; if Windows shows "Windows protected your PC", click **More info → Run anyway**.
4. Open **Comercial Planner** from the Start menu. A small window starts the local engine.
5. **Map:** choose your city or adjust the box and click **Preparar mapa** (Prepare map). It takes a few minutes and is done once. Streets come from OpenStreetMap.
6. The browser opens `http://127.0.0.1:8770/` and says "Este equipo todavía no está configurado" (this computer is not configured yet). That is expected: there are no accounts yet.

**To upgrade** from an earlier version, close Comercial Planner and run the new installer with the same Windows account. Your operations are kept.

## 2. Open the setup tool

1. Unzip `implementador-2.1.0-windows.zip` into a folder, for example `C:\implementador` or a USB drive.
2. In File Explorer, open that folder, click the address bar, type `powershell` and press Enter.
3. Try `.\implementador.exe --help`. It lists the commands. In PowerShell always prefix `.\`.

When the tool asks for a password, what you type is not shown. Type it and press Enter.

## 3. Create the first account

The Planner must have been opened at least once (step 1). This is the only command that needs no session: it writes directly to the computer's database.

```powershell
.\implementador.exe inicial --usuario administrador --nombre "Your name" --correo you@yourcompany.com
```

1. The tool prints a temporary password. Do not save it in a file on the computer.
2. Reload the browser (F5) and sign in as `administrador` with that password.
3. The Planner asks for a new password: at least 10 characters, with letters and numbers or symbols.

This account has the **implementador** role: it is the only one that manages accounts. If the command says an implementer is already active, the computer was already configured. If you lost the password, `inicial --usuario administrador2 --nombre "Your name" --forzar` creates another implementer account; then deactivate the old one with `--login administrador2 cuenta --objetivo administrador --baja`.

## 4. Computer settings

From here on the Planner must be open and every command takes `--login administrador`. The tool asks for your password on each command, and every change is logged under your name.

### 4.1 Waybill prefix

Waybills are numbered `G-PLAZA-DDMMYY-NNNNN`. The default prefix is `QRO`. Change it before loading waybills if you operate in another city (letters or digits, up to 6):

```powershell
.\implementador.exe --login administrador plaza MTY
```

### 4.2 Distribution centers (depots)

Register each center routes leave from once. When creating an operation you pick it from a list.

```powershell
.\implementador.exe --login administrador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899 --direccion "100 Example Ave., Querétaro"
.\implementador.exe --login administrador cedis
```

Coordinates in decimal degrees. Several at once: `cedis --csv cedis.csv` with columns `nombre,direccion,latitud,longitud`. To fix one: `cedis --cambiar "CEDI Centro" --lat ... --lng ...`. To remove it from the list: `cedis --baja "CEDI Centro"` (past operations keep their data).

### 4.3 Map extent

Waybills and depots must fall inside the downloaded map; outside it there are no streets to measure distances. In Optimization the area is drawn as a dashed box and waybills outside it are shown in red.

```powershell
.\implementador.exe --login administrador mapa                                  # current map and its box
.\implementador.exe --login administrador mapa --ampliar-km 5                   # 5 km more on each side
.\implementador.exe --login administrador mapa --bbox 20.50,-100.52,20.76,-100.28 --nombre queretaro
```

`--bbox` is south, west, north, east. It needs internet and takes a few minutes. When done, close and reopen Comercial Planner. The **Mapa…** button in the Comercial Planner window does the same without a console.

### 4.4 E-mail for password recovery (optional)

Without e-mail, forgotten passwords are reset with the tool (section 5.3). With a notification mailbox:

```powershell
.\implementador.exe --login administrador smtp --host smtp.yourcompany.com --puerto 587 --cuenta alerts@yourcompany.com
```

It asks for two passwords: yours for the Planner and the mailbox's. Gmail and Microsoft 365 require an "app password".

## 5. User accounts

### 5.1 Roles

| Role (`--rol`) | Can do |
|---|---|
| `admin` · Administration | Fleet, drivers, fuel and work day. Also plans and dispatches. Sees users but cannot change them. |
| `planeacion` · Planning | Creates operations, loads and edits waybills, optimizes. |
| `despacho` · Dispatch | Assigns drivers to routes, issues the assignment (folio A) and prints loading and unloading sheets. |
| `consulta` · Read-only | Views only. |
| `implementador` | Everything, including the tool. The only role that creates, changes or deactivates accounts. |

Create one account per person: the audit log records who did what.

### 5.2 Create each account

```powershell
.\implementador.exe --login administrador usuario --nuevo ana.lopez --nombre "Ana López" --rol admin --correo ana@yourcompany.com
.\implementador.exe --login administrador usuario --nuevo luis.perez --nombre "Luis Pérez" --rol planeacion
.\implementador.exe --login administrador usuario --nuevo patio --nombre "Jorge Ruiz" --rol despacho
```

Each command prints a temporary password. Hand it over in person; the Planner forces a change on first sign-in. To change role, name or e-mail: `cuenta --objetivo ana.lopez --rol planeacion`. To deactivate: `cuenta --objetivo ana.lopez --baja` (and `--alta` to reactivate); the account is not deleted, so its history is kept.

### 5.3 Forgotten password

- With e-mail configured: "¿Olvidó su contraseña?" on the sign-in screen sends a 6-digit code.
- Without e-mail: `.\implementador.exe --login administrador restablecer --objetivo ana.lopez`.

Five failed attempts lock the user for 15 minutes.

## 6. Fleet, drivers and images

### 6.1 Catalog

Prepare the CSV files with the templates in the `plantillas` folder of the tool (headers without accents; comma or semicolon separator). Check them first, then load them:

```powershell
.\implementador.exe catalogo --vehiculos C:\data\vehiculos.csv --operarios C:\data\operarios.csv --probar
.\implementador.exe --login administrador catalogo --vehiculos C:\data\vehiculos.csv --operarios C:\data\operarios.csv
```

| File | Columns (* required) |
|---|---|
| `vehiculos.csv` | nombre*, placa, marca, modelo, anio, largo_cm*, ancho_cm*, alto_cm* (cargo box interior), capacidad_pct, carga_kg*, km_por_litro*, puertas (trasera lateral_izq lateral_der), seguro_anual, amortizacion_mensual, mantenimiento_km, combustible (regular, premium or diesel) |
| `operarios.csv` | nombre*, celular, costo_jornada, emergencia, nss (11 digits), tipo_sangre (O+, A-, …) |

A driver's cost on each route is `costo_jornada ÷ 8` times the hours on the route. The `LEEME.md` file of the tool has prompts for asking an AI to convert your spreadsheets to these formats.

### 6.2 Images and 3D models (optional)

A folder with `unidades\<plate>.png` (or `.webp`) and `operarios\<phone>.jpg`:

```powershell
.\implementador.exe --login administrador imagenes C:\data\images
```

Each vehicle image can be accompanied by `<plate>.glb`, a 3D model that Fleet › Vehicles shows and lets you rotate. Requirements in [ESPECIFICACION_MODELO_3D.md](../ESPECIFICACION_MODELO_3D.md) and [ESPECIFICACION_IMAGENES.md](../ESPECIFICACION_IMAGENES.md) (Spanish). Driver photos only with their written consent.

### 6.3 In the Planner

- **Flota › Combustible (Fleet › Fuel):** price per liter of each type (or "Automático", which looks up the public CRE prices near the depot; Mexico only).
- **Flota › Jornada (Fleet › Work day):** departure, return, average speed and service minutes per stop. With delivery windows, travel time is estimated as distance ÷ average speed (the map has no traffic data).

## 7. Several computers (optional)

Only if other office PCs must use this Planner. The computer holding the data acts as the server and must be on.

```powershell
.\implementador.exe --login administrador red --activar --hosts 192.168.1.20
```

Use that computer's fixed IP (`ipconfig` → "IPv4 Address"). Restart Comercial Planner and, when Windows asks, allow access on private networks only. On the other PCs just open `http://192.168.1.20:8770/` and sign in.

> [!WARNING]
> Do not expose port 8770 to the internet. The connection is unencrypted HTTP meant for the internal network only. To turn network mode off: `red --desactivar` and restart the Planner.

## 8. First operation

1. **Guías › Nueva operación (Waybills › New operation):** choose the depot and import a CSV with the template downloadable there, or enter waybills by hand. Each waybill has coordinates, one or more packages (dimensions, weight, quantity, fragile, stackable, upright) and, optionally, a delivery window (`ventana_inicio`, `ventana_fin`) and service minutes.
2. **Optimización (Optimization):** choose vehicles, departure time and drivers, and click **Optimizar**. When you select vehicles, **Fleet use** sets whether all of them must go out or some may stay, and **Require unloading order** avoids moving boxes that belong to other stops. The route detail tells you if a vehicle can leave later and return at the same time. Waybills that cannot be delivered are reported with their reason and two options: add a vehicle or leave them for the next operation.
3. **Carga y despacho (Loading and dispatch):** assign a driver per route, issue the assignment (folio A), check the 3D loading plan and print the loading sheet (position of each box by section, lane and level) and the unloading sheet.
4. **Historial (History):** runs, documents, files and the audit log with its integrity check.

## 9. Check

```powershell
.\implementador.exe --login administrador estado
```

It shows users, prefix, e-mail, network mode, vehicles, drivers, depots, the map in use and whether the audit log is intact. Checklist:

- Every person signed in and changed the temporary password.
- Vehicles with interior dimensions and fuel; drivers with phone numbers.
- Depots inside the map box.
- Fuel and work day reviewed.
- A test operation optimized, with its loading sheet printed.
- Audit log "íntegra" (intact).

## 10. Troubleshooting

| Message or symptom | What to do |
|---|---|
| "No hay Planner en http://127.0.0.1:8770" | Open Comercial Planner and wait until its window says "Motor local listo" (local engine ready). |
| "No encuentro …lattimex.sqlite3" (on `inicial`) | The Planner was never opened with this Windows user. Open it once and retry. |
| "implementador.exe is not recognized…" | The `.\` is missing or the console is not in the tool's folder. |
| "Usuario o contraseña incorrectos" | Check capitalization and that you use the new password, not the temporary one. |
| Waybills in red in Optimization | They are outside the map: enlarge the extent (section 4.3). |

Need help implementing it in your company, connecting it to your ERP or training your team? Write to [contacto@lattimex.com](mailto:contacto@lattimex.com).
