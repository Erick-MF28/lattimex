# Especificación de imágenes · Comercial Planner 2.0

Comercial Planner ya no dibuja las unidades ni las caricaturas de los operarios. El implementador carga una imagen de
cada unidad (generada con IA a partir de fotos del cliente) y una foto de cada operario. Sin foto, el operario se
muestra con sus iniciales; sin imagen, la unidad muestra un recuadro vacío.

## Imagen de unidad

| Atributo | Valor |
|---|---|
| Formato | PNG o WebP con fondo transparente (recomendado); JPG aceptado |
| Tamaño | 1600 × 1000 px recomendado, mínimo 800 × 500, relación 16:10 |
| Peso | hasta 5 MB |
| Encuadre | vista 3/4 frontal derecha, unidad completa y centrada, ~5 % de margen |
| Contenido | la misma marca, modelo, color y rotulación de la unidad real; sin personas, sin placas legibles ni fondo del patio del cliente |

Para encargarla, use el texto de `herramientas/PROMPT_IMAGEN_UNIDAD.md`. El **modelo 3D** de la unidad (`ABC-123-A.glb`, girable en Flota)
tiene su propia especificación: `ESPECIFICACION_MODELO_3D.md`.

## Foto de operario

| Atributo | Valor |
|---|---|
| Formato | JPG, PNG o WebP |
| Tamaño | cuadrada, 600 × 600 px recomendado, mínimo 300 × 300 |
| Peso | hasta 3 MB |
| Encuadre | rostro y hombros centrados, fondo liso |
| Consentimiento | sólo con autorización escrita del operario (aviso de privacidad del cliente). Es un dato personal. |

## Carga

- **Una por una:** Flota › Unidades › «Cargar imagen» y Flota › Operarios › Editar › «Cargar foto» (roles Implementador y Administración).
- **En lote:** `implementador --login USUARIO imagenes CARPETA`, con esta estructura:

```
CARPETA/
  unidades/   ABC-123-A.png      ← placa de la unidad (o su nombre: «Van 01.png»)
  operarios/  4421234567.jpg     ← celular del operario (o su nombre: «Juan Pérez.jpg»)
```

  Para buscar la coincidencia se ignoran mayúsculas, acentos, espacios, guiones y guiones bajos. Lo que no coincide se informa y no se carga.

## Validación y almacenamiento

- El servidor revisa el contenido (firma PNG, JPEG o WebP), no la extensión; cualquier otro archivo se rechaza.
- Se guarda en `%LOCALAPPDATA%\ComercialPlanner\data\imagenes\` como `unidad_<id>_<huella>.<ext>` u `operario_<id>_<huella>.<ext>`, y la carga queda en la bitácora.
- Sólo se sirve a sesiones iniciadas del Planner.
