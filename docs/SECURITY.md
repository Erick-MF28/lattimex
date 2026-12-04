# Seguridad del servidor local

*[English version](en/SECURITY.md)*

El servidor local guarda datos de la operación (direcciones, teléfonos, costos, contactos de emergencia).
Estas son sus defensas:

| Amenaza | Defensa |
|---|---|
| Acceso sin cuenta | Toda ruta de datos exige una sesión de usuario. Las contraseñas se guardan con scrypt y sal por usuario; nunca en texto. Las sesiones duran 12 horas y viajan en una cookie `HttpOnly; SameSite=Strict`. |
| Adivinar contraseñas | Cinco intentos fallidos bloquean al usuario 15 minutos. Los códigos de recuperación por correo caducan a los 15 minutos. |
| Permisos de más | Roles de implementador, administración, planeación, despacho y consulta; el servidor revisa el rol en cada ruta. Sólo el implementador crea o cambia cuentas. |
| Otra computadora de la red intenta conectarse | Por omisión sólo escucha en `127.0.0.1`. El modo red (`red --activar --hosts <IP>`) lo abre a la red local y sólo acepta la cabecera `Host` de las IP registradas. |
| Un sitio web cualquiera intenta leer o escribir datos | Sólo se aceptan peticiones del propio origen del Planner (`http://127.0.0.1:<puerto>` o las IP del modo red). El preflight CORS de otros orígenes recibe 403. |
| Reencuadre de DNS (*DNS rebinding*) | La cabecera `Host` debe ser `127.0.0.1:<puerto>`, `localhost:<puerto>` o una IP del modo red. |
| Petición sin preflight (CSRF) | Toda ruta de datos exige además la cabecera `X-LATTIMEX-Runtime-Token`, que cambia en cada arranque. |
| Cambios sin rastro | Cada alta, cambio, baja, inicio de sesión y documento queda en la bitácora con usuario y hora, encadenado con huellas SHA-256. Los documentos con folio no se modifican. `implementador estado` verifica la cadena. |
| Mapa manipulado (el grafo se carga con `pickle`) | Antes de cargarlo se compara su SHA-256 con el registrado al construirlo (`maps/<nombre>.json`). Construya los mapas usted mismo; no cargue `.gpickle` de terceros. |
| Archivos del Planner | Se sirven sólo desde `lattimex/planner_v2/`, sin salir de esa carpeta, con `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Referrer-Policy: same-origin`. |
| Solicitudes enormes | Cuerpo máximo de 5 MB (22 MB para imágenes y modelos 3D), 1000 puntos y 300 s de cómputo por corrida. |

## Conexiones hacia internet

| Destino | Cuándo | Qué se envía |
|---|---|---|
| `server.arcgisonline.com` (Esri) | Al ver el mapa, si hay internet | Sólo las coordenadas de las teselas visibles. |
| Overpass / OpenStreetMap | Al preparar o ampliar el mapa | El rectángulo del mapa. |
| `publicacionexterna.azurewebsites.net` (CRE) | Combustible en automático, cada 12 h como máximo | Nada: sólo descarga dos archivos públicos (se rechazan documentos con DTD y archivos de más de 40 MB). |
| Su servidor SMTP | Recuperación de contraseña, si se configuró | El código al correo del usuario. |

## Modo red

El modo red usa HTTP sin cifrar y está pensado sólo para la red interna de la oficina. No exponga el puerto a
internet ni lo abra en redes públicas o de invitados. Para apagarlo: `red --desactivar` y reinicie el Planner.

Reporte de vulnerabilidades: contacto@lattimex.com.
