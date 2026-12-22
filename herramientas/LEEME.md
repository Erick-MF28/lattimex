# Herramientas del implementador · Comercial Planner 2.1.0

**Actualización a 2.1.0.** Si viene de la 2.0.12 o anterior, vuelva a preparar el mapa desde el extracto OSM para aplicar sentidos de circulación. Los mapas anteriores siguen abriendo y las rutas quedan pendientes de revisión.

El instalador sólo trae el Planner. Todo lo que configura el equipo (cuentas, plaza, CEDIS, mapa, correo, red, catálogo,
imágenes) se hace con `implementador.exe` (en los Releases de GitHub) o con `python herramientas/implementador.py` desde
el repositorio. Guía paso a paso: `guia_implementacion.pdf`, en esta misma carpeta o en [paper/](../paper/guia_implementacion.pdf) del repositorio.

## 0. Orden de una instalación

1. Instale `ComercialPlanner-2.1.0-setup.exe` y ábralo una vez (crea la carpeta de datos). La pantalla dice «Este equipo todavía no está configurado».
2. `implementador inicial --usuario SU_USUARIO --nombre "Su nombre" [--correo ...]` → imprime una contraseña temporal. Entre al Planner con ella y cámbiela.
3. Con el Planner abierto (todo lo siguiente entra con su sesión y queda en la bitácora a su nombre):

```
implementador --login SU_USUARIO plaza QRO
implementador --login SU_USUARIO cedis --nuevo "CEDI Centro" --lat 20.5888 --lng -100.3899 --direccion "Av. Ejemplo 100"
implementador --login SU_USUARIO mapa                                     # mapa en uso y su rectángulo (sur, oeste, norte, este)
implementador --login SU_USUARIO mapa --ampliar-km 5                      # o --bbox S,O,N,E [--nombre ...]; luego reinicie el Planner
implementador --login SU_USUARIO usuario --nuevo ana.lopez --nombre "Ana López" --rol admin --correo ana@cliente.mx
implementador --login SU_USUARIO catalogo --vehiculos flota.csv --operarios operarios.csv --probar   # sólo valida
implementador --login SU_USUARIO catalogo --vehiculos flota.csv --operarios operarios.csv
implementador --login SU_USUARIO imagenes CARPETA_IMAGENES
implementador --login SU_USUARIO smtp --host smtp.cliente.mx --puerto 587 --cuenta avisos@cliente.mx    # opcional
implementador --login SU_USUARIO red --activar --hosts 192.168.1.20                                      # sólo si varias PC lo consultan
implementador --login SU_USUARIO estado
```

Cada usuario nuevo recibe una contraseña temporal que debe cambiar al entrar. `restablecer --objetivo USUARIO` da una nueva;
`cuenta --objetivo USUARIO [--rol ...] [--nombre ...] [--correo ...] [--baja | --alta]` cambia o da de baja una cuenta. Las cuentas
**sólo** se administran desde aquí: en el Planner, Flota › Usuarios únicamente muestra los usuarios activos.
La contraseña se pide en pantalla; para lotes puede ir en la variable `LTX_CLAVE` (nunca en un archivo).

**Roles:** Implementador (todo, incluida esta herramienta y las cuentas) · Administración (flota, operarios, combustibles y
jornada; ve los usuarios) · Planeación (guías y optimización) · Despacho (asignación de operarios y hojas) · Consulta (sólo ve).

## 1. Dos escenarios de uso

- **Una sola computadora:** el Planner sólo escucha en esa máquina (127.0.0.1). Aun así pide usuario y contraseña, y la bitácora
  registra quién hizo cada cosa.
- **Varias computadoras consultan:** en el equipo que guarda los datos, `red --activar --hosts <IP o nombre de ese equipo>` y reinicie
  el Planner. Las otras PC abren `http://<IP>:8770/` en el navegador y entran con su usuario. Use una IP fija o una reservación en el
  router del cliente y abra el puerto 8770 sólo en la red local (firewall de Windows, perfil privado). No exponga el puerto a internet:
  la conexión es HTTP sin cifrar, pensada para la red interna de la empresa.

## 2. Catálogo: unidades y operarios (`catalogo`)

Plantillas en `plantillas/`. Encabezados sin acentos; separador coma o punto y coma. Cada alta genera su folio CFG.

| Archivo | Columnas (* obligatoria) |
|---|---|
| vehiculos.csv | nombre*, placa, marca, modelo, anio, largo_cm*, ancho_cm*, alto_cm* (interior de la caja), capacidad_pct (100), carga_kg*, km_por_litro*, puertas (trasera, lateral_izq, lateral_der), seguro_anual, amortizacion_mensual, mantenimiento_km, combustible (regular, premium o diesel; vacío = regular) |
| operarios.csv | nombre*, celular, costo_jornada, emergencia, nss (11 dígitos), tipo_sangre (O+, O-, A+, A-, B+, B-, AB+, AB-) |

El costo del operario en cada ruta es `costo_jornada ÷ 8` por las horas en ruta.

## 2.1 CEDIS (`cedis`)

Cada centro de distribución se da de alta una vez: al crear una operación se elige de una lista. Uno por uno con `--nuevo`, o varios
con `--csv cedis.csv` (columnas `nombre,direccion,latitud,longitud`; si el nombre ya existe se actualiza). `--cambiar NOMBRE` corrige
y `--baja NOMBRE` lo quita de la lista (las operaciones anteriores conservan sus datos). Sin CEDIS dados de alta, la operación pide
el centro a mano como antes.

## 2.2 Mapa (`mapa`)

Las guías y los CEDIS deben quedar dentro del rectángulo del mapa descargado (en Optimización se ve punteado y las guías de fuera
salen en rojo; no se puede optimizar con ellas). `mapa --ampliar-km K` descarga el mismo rectángulo con K km más por lado;
`mapa --bbox S,O,N,E --nombre X` descarga otro. Necesita internet y tarda minutos; al terminar, reinicie Comercial Planner. Lo mismo
se hace sin consola desde la ventana de Comercial Planner: botón **Mapa…** → rango → **Preparar mapa**.

## 3. Imágenes y modelos 3D (`imagenes`)

Ver `docs/ESPECIFICACION_IMAGENES.md`. Resumen: una carpeta con `unidades/<placa o nombre>.png` y `operarios/<celular o nombre>.jpg`.

## 4. Guías: la plantilla del Planner

Las guías se cargan en Guías › Nueva operación (o Importar CSV) con la plantilla que se descarga ahí, o se agregan a mano
(cada alta, cambio o baja a mano deja un folio ED). Columnas: referencia (del cliente, opcional y **libre: se puede repetir**,
p. ej. «Ferretería Panchita» cada semana), destinatario, telefono, direccion, latitud*, longitud*, descripcion,
dimensiones_cm* (40x30x20) o largo_cm/ancho_cm/alto_cm, peso_kg* (por paquete), cantidad (1 a 500), fragil, apilable,
vertical, **ventana_inicio y ventana_fin** (HH:MM, ambas o ninguna) y servicio_min. Lo único que no se repite es el folio
G-PLAZA-DDMMAA-NNNNN, que pone el sistema.

**Varios paquetes en una guía:** cada paquete lleva sus medidas, peso, cantidad y restricciones. En el CSV, las filas siguientes
a una guía que dejan en blanco referencia, destinatario, dirección y coordenadas son más paquetes de esa guía. Sin latitud y
longitud la primera fila se rechaza: la geocodificación es un módulo de implementación aparte.

## 5. Prompts para preparar los archivos con una IA

Úselos con la hoja del cliente pegada o adjunta. Revise siempre el resultado con `--probar` antes de cargar.

**Flota**
> Convierte esta tabla de vehículos a un CSV con exactamente estas columnas: nombre,placa,marca,modelo,anio,largo_cm,ancho_cm,alto_cm,capacidad_pct,carga_kg,km_por_litro,puertas,seguro_anual,amortizacion_mensual,mantenimiento_km,combustible. Las medidas son del interior de la caja de carga, en centímetros (si vienen en metros, multiplica por 100). carga_kg es la carga útil, no el peso bruto. puertas lista trasera y, si existen, lateral_izq y/o lateral_der separadas por espacio. combustible es regular, premium o diesel. Si un dato no viene, deja la celda vacía; no inventes valores. Al final, lista las filas con datos faltantes.

**Operarios**
> Convierte esta lista de choferes a un CSV con las columnas nombre,celular,costo_jornada,emergencia,nss,tipo_sangre. Celular y emergencia a 10 dígitos sin espacios ni lada internacional. costo_jornada en pesos por día; si viene por semana, divide entre los días laborables que indique la tabla y dime qué supuesto usaste. nss con 11 dígitos. tipo_sangre como O+, A-, etc. No inventes datos: deja vacío lo que no venga.

**Guías**
> Convierte estos pedidos a un CSV con las columnas referencia,destinatario,telefono,direccion,latitud,longitud,descripcion,dimensiones_cm,peso_kg,cantidad,fragil,apilable,vertical,ventana_inicio,ventana_fin,servicio_min. referencia es el número de pedido o el nombre del cliente (se puede repetir). Un pedido con varios tipos de paquete va en varias filas: la primera con todos los datos y las siguientes sólo con descripcion, dimensiones_cm, peso_kg (por paquete), cantidad y restricciones (deja vacías las demás columnas). dimensiones_cm como LARGOxANCHOxALTO en centímetros. fragil/apilable/vertical con si o no. Las ventanas en formato HH:MM de 24 horas; si el pedido dice «por la mañana» usa 09:00–13:00 y «por la tarde» 14:00–18:00, y márcalas en una lista aparte para confirmarlas con el cliente. No inventes coordenadas: deja latitud y longitud vacías si no vienen.

**Imagen y modelo 3D de una unidad**
`PROMPT_IMAGEN_UNIDAD.md` trae dos encargos listos: la imagen `PLACA.webp` y el modelo 3D `PLACA.glb`. El modelo lo hace usted con
la herramienta que prefiera; el Planner sólo lo carga y lo muestra girable en Flota › Unidades. Requisitos del archivo en
`ESPECIFICACION_MODELO_3D.md`: GLB (glTF 2.0 binario), en metros, Y arriba, frente hacia +Z, sin Draco/Meshopt/KTX2, hasta 15 MB.
