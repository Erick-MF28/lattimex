# Imagen y modelo 3D de una unidad · encargos

Cada unidad puede llevar dos archivos con la placa como nombre, en la carpeta `unidades\` que carga `implementador imagenes`:

| Archivo | Qué es | Especificación |
|---|---|---|
| `QWJ-525-Y.webp` | Imagen fija: miniatura y pestaña «Imagen» en Flota | `ESPECIFICACION_IMAGENES.md` |
| `QWJ-525-Y.glb` | Modelo 3D girable: pestaña «Modelo 3D» en Flota | `ESPECIFICACION_MODELO_3D.md` |

La herramienta con que se hagan (IA, Blender, un modelador) la elige el implementador. Abajo van dos textos listos para encargarlos;
sustituya los campos `{…}` con los datos de Flota › Unidades y adjunte de 3 a 6 fotos de la unidad: frente, ambos costados y parte trasera.

---

## 1. Imagen (WebP)

> Con las fotos adjuntas, genera una ilustración realista de **esta** unidad: {Nissan Frontier} {2024}, {pickup doble cabina con caja de carga
> de 200 × 100 × 200 cm (largo × ancho × alto, interior)}. Misma marca, generación, color, rines, accesorios y rotulación que en las fotos.
> Vista 3/4 frontal derecha (se ven el frente y el costado del copiloto), cámara a la altura de los faros, sin gran angular.
> Fondo transparente, sin personas, sin edificios ni patio, sin sombras fuera de la unidad. Placas ilegibles (sin caracteres);
> no inventes logotipos ni textos que no estén en las fotos. 1600 × 1000 px, unidad completa y centrada con ≈5 % de margen,
> formato WebP (o PNG con transparencia).

## 2. Modelo 3D (GLB)

> Necesito un modelo 3D de **esta** unidad para un visor web: {Nissan Frontier} {2024}, {pickup doble cabina con caja de carga
> de 200 × 100 × 200 cm interior}. Medidas exteriores reales: largo {526} cm, ancho {185} cm (sin espejos), alto {300} cm,
> distancia entre ejes {315} cm. Usa las fotos adjuntas para el color, los rines, los accesorios y la rotulación.
>
> Entrega **un solo archivo `.glb` (glTF 2.0 binario)** que cumpla:
> - escala real en **metros**, **Y hacia arriba**, el frente mirando hacia **+Z** (el costado derecho hacia −X), origen en el piso bajo
>   las llantas (Y = 0) y centrado a lo ancho;
> - texturas PNG o JPG **incluidas** en el .glb (nada en archivos aparte), de 2048 px máximo;
> - **sin compresión Draco ni Meshopt y sin texturas KTX2/Basis**;
> - hasta 150,000 triángulos y menos de 15 MB;
> - materiales PBR (metallic-roughness); sin cámaras, luces ni animaciones; una sola escena;
> - placas ilegibles; sin personas ni entorno; interior de cabina no necesario (ventanas oscuras);
> - en las propiedades de la escena, `caja_piso_m` (altura del piso de la caja de carga sobre el suelo) y `caja_atras_m`
>   (de la parte más trasera del modelo al fondo de la caja), en metros.

---

## Revisión antes de cargar

- **Imagen:** es esa unidad, la placa no se lee, el fondo es transparente (ábrala sobre un color) y mide 1600 × 1000 px.
- **Modelo:** ábralo en Blender o en su herramienta. Revise que esté a escala real, de pie, mirando al frente y que pese menos de 15 MB.
- Al cargar, el Planner informa los triángulos y las medidas en metros, y avisa si parece estar en centímetros, acostado o de lado.
  Corrija el modelo y vuelva a cargarlo si hace falta.
