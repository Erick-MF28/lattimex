# Usar el Planner

*[English version](en/PLANNER.md)*

Desde la versión 2.0, el Planner viene en este repositorio (`lattimex/planner_v2/`) y lo entrega el mismo
servidor local. No hace falta abrir ninguna página externa.

- **Con el instalador de Windows:** abra **Comercial Planner** desde el menú Inicio; el navegador se abre en
  `http://127.0.0.1:8770/`. Paso a paso en la [guía de implementación](../paper/guia_implementacion.pdf).
- **Desde el código:** `python -m lattimex serve` y abra `http://127.0.0.1:8765/`. Cree la primera cuenta con
  `python herramientas/implementador.py inicial --usuario administrador --nombre "Su nombre" --datos data`.

Todas las vistas piden usuario y contraseña. Las cuentas y sus roles se crean con la herramienta de
configuración ([`herramientas/LEEME.md`](../herramientas/LEEME.md)).

## Dónde se guardan sus datos

| Instalación | Carpeta de datos |
|---|---|
| Instalador de Windows | `%LOCALAPPDATA%\ComercialPlanner\data` |
| Desde el código | `data/` dentro del repositorio, u otra con `--data` o `LATTIMEX_HOME` |

| Archivo | Contenido |
|---|---|
| `lattimex.sqlite3` | Cuentas, flota, operarios, CEDIS, operaciones, guías, corridas, documentos con folio y bitácora. |
| `resultados/` | Resultado completo de cada corrida (JSON). |
| `maps/` | Mapas viales construidos con `python -m lattimex map` o con **Preparar mapa**. |

Respalde esa carpeta para respaldar toda la operación. `python -m lattimex serve --data D:\operaciones\cliente_a`
usa otra carpeta (se crea si no existe; copie ahí `maps/` o construya el mapa con `--data`).

## Precio del combustible

El costo de cada ruta usa el precio por litro que se elige en **Flota → Combustible**:

- **Automático (CRE).** El servidor descarga la lista pública de precios vigentes de la Comisión Reguladora
  de Energía y usa la mediana de las estaciones a 25 km del CEDIS de la operación (si hay menos de cinco, la
  mediana nacional). Se actualiza cada 12 horas o con *Actualizar ahora*. Sólo en México.
- **Manual.** Escribe el precio que paga su empresa; no se hace ninguna consulta.

Cada corrida guarda el precio con el que se calculó, así que los resultados anteriores no cambian.

## Otro puerto y otras computadoras

```bash
python -m lattimex serve --port 9000
```

Para usarlo desde otras computadoras de la oficina, active el modo red con la herramienta de configuración
(`red --activar --hosts <IP fija>`). Detalles y advertencias en la [guía de implementación](GUIA_IMPLEMENTACION.md#7-varias-computadoras-opcional)
y en [SECURITY.md](SECURITY.md).

## Navegadores

Chrome, Edge y Firefox de escritorio. Safari no se ha probado.

## Qué datos viajan

Entre el navegador y el servidor local viaja todo (flota, guías, resultados), sin salir de la computadora o de
la red de la oficina. Con internet, el navegador pide las teselas del fondo del mapa a `server.arcgisonline.com`
(Esri) y el servidor descarga, sólo si usted lo pide, las calles de OpenStreetMap, los precios públicos de la
CRE o envía correos de recuperación por su servidor SMTP. Guías, rutas, costos y direcciones no se envían a
ningún servicio.
