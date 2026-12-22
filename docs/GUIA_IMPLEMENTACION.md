# Guía de implementación · Comercial Planner 2.1.0

**Actualización a 2.1.0.** Si viene de la 2.0.12 o anterior, vuelva a preparar el mapa: en la ventana de Comercial Planner pulse **Mapa…** y después **Preparar mapa**. Así las rutas respetan los sentidos de circulación. Los mapas anteriores siguen abriendo, pero sus rutas quedan pendientes de revisión.

📄 [Descargar esta guía en PDF](../paper/guia_implementacion.pdf) · [English](en/IMPLEMENTATION_GUIDE.md)

Esta guía lleva a un equipo con Windows desde cero hasta la primera operación optimizada: instalar el Planner, crear las cuentas, dar de alta los centros de distribución, preparar el mapa, cargar la flota y los operarios, y, si hace falta, abrirlo a otras computadoras de la oficina. La puede seguir el propio usuario o la persona que haga la implementación en una empresa.

Todo se ejecuta en su computadora. Los datos se guardan en `%LOCALAPPDATA%\ComercialPlanner` y no se envían a ningún servidor.

## 0. Qué necesita

| Archivo | Para qué | Dónde está |
|---|---|---|
| `ComercialPlanner-2.1.0-setup.exe` | Instala el Planner, el servidor local y el motor | [Releases](https://github.com/Erick-MF28/lattimex/releases) |
| `implementador-2.1.0-windows.zip` | Herramienta de configuración: cuentas, CEDIS, mapa, catálogo, imágenes, correo y red | [Releases](https://github.com/Erick-MF28/lattimex/releases) |
| Sus CSV de unidades y operarios | Catálogo de la flota | Plantillas en la carpeta `plantillas` de la herramienta |

Requisitos: Windows 10 u 11 de 64 bits y un navegador actual (Edge, Chrome o Firefox). Para descargar el mapa de su ciudad se necesita internet una sola vez.

Si prefiere compilar desde el código, vea [Empaquetado para Windows](../packaging/windows/README.md): `packaging\windows\build_comercial.ps1` genera el mismo instalador y la herramienta.

## 1. Instalar el Planner

1. Inicie sesión en Windows con la cuenta de quien usará el Planner. La instalación es por usuario de Windows.
2. Compruebe la descarga: en PowerShell, `Get-FileHash .\ComercialPlanner-2.1.0-setup.exe` debe dar la huella SHA-256 publicada en la página de la versión. Si no coincide, no lo instale.
3. Ejecute `ComercialPlanner-2.1.0-setup.exe`. El instalador no tiene firma digital; si Windows muestra «Windows protegió su PC», pulse **Más información → Ejecutar de todas formas**.
4. Abra **Comercial Planner** desde el menú Inicio. Se abre una ventana pequeña que arranca el motor local.
5. **Mapa:** elija su ciudad o ajuste el rectángulo y pulse **Preparar mapa**. Tarda unos minutos y se hace una sola vez. Las calles vienen de OpenStreetMap.
6. El navegador se abre en `http://127.0.0.1:8770/` y dice «Este equipo todavía no está configurado». Es lo esperado: todavía no hay cuentas.

**Para actualizar** desde una versión anterior, cierre Comercial Planner y ejecute el instalador nuevo con la misma cuenta de Windows. Sus operaciones se conservan.

## 2. Abrir la herramienta de configuración

1. Descomprima `implementador-2.1.0-windows.zip` en una carpeta, por ejemplo `C:\implementador` o una memoria USB.
2. En el Explorador, abra esa carpeta, haga clic en la barra de dirección, escriba `powershell` y pulse Enter.
3. Pruebe `.\implementador.exe --help`. Debe listar los comandos. En PowerShell siempre se antepone `.\`.

Cuando la herramienta pide una contraseña, lo que escribe no aparece en pantalla. Escríbala y pulse Enter.

## 3. Crear la primera cuenta

El Planner debe haberse abierto al menos una vez (paso 1). Este es el único comando que no necesita sesión: escribe directo en la base del equipo.

```powershell
.\implementador.exe inicial --usuario administrador --nombre "Su nombre" --correo usted@suempresa.mx
```

1. La herramienta muestra una contraseña temporal. No la guarde en un archivo del equipo.
2. En el navegador recargue (F5) y entre con `administrador` y esa contraseña.
3. El Planner pide una contraseña nueva: al menos 10 caracteres, con letras y números o signos.

Esta cuenta tiene el rol **implementador**: es la única que administra cuentas. Si el comando dice «Ya hay un implementador activo», el equipo ya estaba configurado. Si perdió la contraseña, `inicial --usuario administrador2 --nombre "Su nombre" --forzar` crea otra cuenta de implementador; después dé de baja la anterior con `--login administrador2 cuenta --objetivo administrador --baja`.

## 4. Datos del equipo

A partir de aquí el Planner debe estar abierto y cada comando lleva `--login administrador`. La herramienta pide su contraseña en cada comando, y cada cambio queda en la bitácora a su nombre.

### 4.1 Plaza de los folios de guía

Las guías se numeran `G-PLAZA-DDMMAA-NNNNN`. La plaza por omisión es `QRO`. Cámbiela antes de cargar guías si opera en otra ciudad (letras o números, hasta 6):

```powershell
.\implementador.exe --login administrador plaza MTY
```

### 4.2 Centros de distribución (CEDIS)

Cada centro desde donde salen las rutas se da de alta una vez. Al crear una operación se elige de una lista.

```powershell
.\implementador.exe --login administrador cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899 --direccion "Av. Ejemplo 100, Querétaro"
.\implementador.exe --login administrador cedis
```

Coordenadas en grados decimales (en Google Maps: clic derecho sobre el punto y copiar las coordenadas). Varios a la vez: `cedis --csv cedis.csv` con las columnas `nombre,direccion,latitud,longitud`. Para corregir: `cedis --cambiar "CEDI Centro" --lat ... --lng ...`. Para quitarlo de la lista: `cedis --baja "CEDI Centro"` (las operaciones anteriores conservan sus datos).

### 4.3 Rango del mapa

Las guías y los CEDIS deben quedar dentro del mapa descargado; fuera de él no hay calles para calcular distancias. En Optimización el área aparece como un recuadro punteado y las guías de fuera se marcan en rojo.

```powershell
.\implementador.exe --login administrador mapa                                  # mapa en uso y su rectángulo
.\implementador.exe --login administrador mapa --ampliar-km 5                   # 5 km más por lado
.\implementador.exe --login administrador mapa --bbox 20.50,-100.52,20.76,-100.28 --nombre queretaro
```

`--bbox` va como sur, oeste, norte, este. Necesita internet y tarda unos minutos. Al terminar, cierre y vuelva a abrir Comercial Planner. También se puede hacer sin consola: botón **Mapa…** de la ventana de Comercial Planner.

### 4.4 Correo para recuperar contraseñas (opcional)

Sin correo, las contraseñas olvidadas se restablecen con la herramienta (sección 5.3). Con una cuenta de correo para avisos:

```powershell
.\implementador.exe --login administrador smtp --host smtp.suempresa.mx --puerto 587 --cuenta avisos@suempresa.mx
```

Pide dos contraseñas: la suya del Planner y la de la cuenta de correo. En Gmail o Microsoft 365 se necesita una «contraseña de aplicación».

## 5. Cuentas de las personas

### 5.1 Roles

| Rol (`--rol`) | Qué puede hacer |
|---|---|
| `admin` · Administración | Flota, operarios, combustibles y jornada. También planea y despacha. Ve los usuarios, pero no los cambia. |
| `planeacion` · Planeación | Crea operaciones, carga y edita guías, optimiza. |
| `despacho` · Despacho | Asigna operarios a las rutas, emite el folio A e imprime las hojas de carga y descarga. |
| `consulta` · Consulta | Sólo ve. |
| `implementador` | Todo, incluida la herramienta. Es el único que crea, cambia o da de baja cuentas. |

Cree una cuenta por persona: la bitácora registra quién hizo cada cosa.

### 5.2 Crear cada cuenta

```powershell
.\implementador.exe --login administrador usuario --nuevo ana.lopez --nombre "Ana López" --rol admin --correo ana@suempresa.mx
.\implementador.exe --login administrador usuario --nuevo luis.perez --nombre "Luis Pérez" --rol planeacion
.\implementador.exe --login administrador usuario --nuevo patio --nombre "Jorge Ruiz" --rol despacho
```

Cada comando imprime una contraseña temporal. Entréguela en persona; el Planner obliga a cambiarla al entrar. Para cambiar rol, nombre o correo: `cuenta --objetivo ana.lopez --rol planeacion`. Para dar de baja: `cuenta --objetivo ana.lopez --baja` (y `--alta` para reactivar); la cuenta no se borra, para conservar su historial.

### 5.3 Contraseña olvidada

- Con correo configurado: en la pantalla de acceso, «¿Olvidó su contraseña?» envía un código de 6 dígitos.
- Sin correo: `.\implementador.exe --login administrador restablecer --objetivo ana.lopez`.

Cinco intentos fallidos bloquean al usuario 15 minutos.

## 6. Flota, operarios e imágenes

### 6.1 Catálogo

Prepare los CSV con las plantillas de la carpeta `plantillas` de la herramienta (encabezados sin acentos; separador coma o punto y coma). Primero revíselos y después cárguelos:

```powershell
.\implementador.exe catalogo --vehiculos C:\datos\vehiculos.csv --operarios C:\datos\operarios.csv --probar
.\implementador.exe --login administrador catalogo --vehiculos C:\datos\vehiculos.csv --operarios C:\datos\operarios.csv
```

| Archivo | Columnas (* obligatoria) |
|---|---|
| `vehiculos.csv` | nombre*, placa, marca, modelo, anio, largo_cm*, ancho_cm*, alto_cm* (interior de la caja), capacidad_pct, carga_kg*, km_por_litro*, puertas (trasera lateral_izq lateral_der), seguro_anual, amortizacion_mensual, mantenimiento_km, combustible (regular, premium o diesel) |
| `operarios.csv` | nombre*, celular, costo_jornada, emergencia, nss (11 dígitos), tipo_sangre (O+, A-, …) |

El costo del operario en cada ruta es `costo_jornada ÷ 8` por las horas en ruta. El archivo `LEEME.md` de la herramienta trae instrucciones para pedirle a una IA que convierta sus hojas a estos formatos.

### 6.2 Imágenes y modelos 3D (opcional)

Una carpeta con `unidades\<placa>.png` (o `.webp`) y `operarios\<celular>.jpg`:

```powershell
.\implementador.exe --login administrador imagenes C:\datos\imagenes
```

Junto a cada imagen de unidad puede ir `<placa>.glb`, un modelo 3D que Flota › Unidades muestra girable. Requisitos en [ESPECIFICACION_MODELO_3D.md](ESPECIFICACION_MODELO_3D.md) y [ESPECIFICACION_IMAGENES.md](ESPECIFICACION_IMAGENES.md). Las fotos de operarios, sólo con su autorización por escrito.

### 6.3 En el Planner

- **Flota › Combustible:** precio por litro de cada tipo (o «Automático», que consulta los precios públicos de la CRE cerca del CEDIS).
- **Flota › Jornada:** salida, regreso, velocidad promedio y minutos de servicio por parada. Con ventanas de entrega, el tiempo de viaje se estima como distancia ÷ velocidad promedio (el mapa no tiene datos de tráfico).

## 7. Varias computadoras (opcional)

Sólo si otras PC de la oficina deben usar este Planner. El equipo con los datos hace de servidor y debe estar encendido.

```powershell
.\implementador.exe --login administrador red --activar --hosts 192.168.1.20
```

Use la IP fija de ese equipo (en PowerShell, `ipconfig` → «Dirección IPv4»). Reinicie Comercial Planner y, cuando Windows lo pregunte, permita el acceso sólo en redes privadas. En las otras PC basta abrir `http://192.168.1.20:8770/` y entrar con su cuenta.

> [!WARNING]
> No abra el puerto 8770 hacia internet. La conexión es HTTP sin cifrar y está pensada sólo para la red interna. Para apagar el modo red: `red --desactivar` y reiniciar el Planner.

## 8. Primera operación

1. **Guías › Nueva operación:** elija el CEDIS e importe un CSV con la plantilla que se descarga ahí, o capture las guías a mano. Cada guía lleva coordenadas, uno o varios paquetes (medidas, peso, cantidad, frágil, apilable, vertical) y, si quiere, una ventana de entrega (`ventana_inicio`, `ventana_fin`) y minutos de servicio.
2. **Optimización:** elija unidades, hora de salida y operarios, y pulse **Optimizar**. En la selección de unidades, **Uso de flota** indica si deben salir todas las elegidas o si puede sobrar alguna, y **Exigir orden de descarga** evita mover cajas de otras entregas. El detalle de cada ruta avisa si la unidad puede salir más tarde y volver a la misma hora. Las guías que no se pueden entregar se informan con su motivo y dos opciones: agregar una unidad o dejarlas para la siguiente operación.
3. **Carga y despacho:** asigne un operario por ruta, emita la asignación (folio A), revise el acomodo 3D e imprima la hoja de carga (posición de cada caja por tramo, carril y nivel) y la hoja de descarga.
4. **Historial:** corridas, documentos, archivos y la bitácora con su comprobación de integridad.

## 9. Comprobar

```powershell
.\implementador.exe --login administrador estado
```

Muestra usuarios, plaza, correo, modo red, unidades, operarios, CEDIS, el mapa en uso y si la bitácora está íntegra. Lista de revisión:

- Cada persona entró y cambió su contraseña temporal.
- Unidades con medidas interiores y combustible; operarios con celular.
- CEDIS dentro del recuadro del mapa.
- Combustible y jornada revisados.
- Una operación de prueba optimizada y con su hoja de carga impresa.
- Bitácora «íntegra».

## 10. Si algo falla

| Mensaje o síntoma | Qué hacer |
|---|---|
| «No hay Planner en http://127.0.0.1:8770» | Abra Comercial Planner y espere a que su ventana diga «Motor local listo». |
| «No encuentro …lattimex.sqlite3» (en `inicial`) | El Planner nunca se abrió con este usuario de Windows. Ábralo una vez y repita. |
| «implementador.exe no se reconoce…» | Faltó el `.\` o la consola no está en la carpeta de la herramienta. |
| «Usuario o contraseña incorrectos» | Revise mayúsculas y que use la contraseña nueva, no la temporal. |
| Guías en rojo en Optimización | Están fuera del mapa: amplíe el rango (sección 4.3). |

¿Necesita ayuda para implementarlo en su empresa, conectarlo con su ERP o capacitar a su equipo? Escriba a [contacto@lattimex.com](mailto:contacto@lattimex.com).
