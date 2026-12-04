# Especificación del modelo 3D de una unidad · Comercial Planner 2.0.5

El modelo 3D lo hace el implementador con la herramienta que prefiera: Blender, SketchUp, un generador con IA a partir de fotos,
o un modelo comprado y ajustado. El Planner sólo lo **carga y lo muestra**: en Flota › Unidades, pestaña «Modelo 3D», se gira con
el mouse y se acerca con la rueda. No lo modifica ni lo usa para calcular; el acomodo sigue usando las medidas interiores de la
caja del catálogo.

## 1. Formato del archivo

| Requisito | Valor | Por qué |
|---|---|---|
| Tipo | **GLB** = glTF 2.0 binario (`.glb`) | Estándar abierto; un solo archivo con geometría, materiales y texturas. Lo exportan Blender, SketchUp (con extensión), 3ds Max, Maya y la mayoría de los generadores con IA. |
| Nombre | La placa de la unidad: `QWJ-525-Y.glb` (o su nombre: `Troka-01.glb`) | Así lo encuentra `implementador imagenes`. |
| Peso | Hasta **15 MB** (recomendado menos de 8 MB) | Carga rápida en equipos sencillos. |
| Autocontenido | Texturas y datos **dentro** del .glb | Un `.gltf` con `.bin` y `.png` aparte se rechaza. |
| Sin compresión que pida internet | **Sin** Draco (`KHR_draco_mesh_compression`), Meshopt (`EXT_meshopt_compression`) ni texturas KTX2/Basis (`KHR_texture_basisu`) | El Planner funciona sin internet y esos decodificadores se descargarían. Se rechazan. |
| Triángulos | Hasta **150,000** recomendado; máximo 500,000 | Arriba de 150,000 se avisa; arriba de 500,000 se rechaza. |
| Texturas | PNG o JPG; 2048 × 2048 px máximo cada una | Más grandes no se ven mejor en el visor y pesan más. |
| Formatos no aceptados | `.obj`, `.fbx`, `.stl`, `.dae`, `.3ds`, `.blend`, `.skp`, `.usdz` | Expórtelos a GLB con su herramienta o con Blender (Archivo › Exportar › glTF 2.0, formato «glTF Binary (.glb)»). |

## 2. Escala, orientación y origen

| Requisito | Valor | Qué pasa si no se cumple |
|---|---|---|
| Unidades | **Metros**, a tamaño real (una pickup mide ≈ 5.3 m de largo) | Si mide más de 40 unidades, se avisa «parece estar en centímetros»; si mide menos de 1 m, «escala reducida». |
| Eje vertical | **+Y hacia arriba** (convención glTF; Blender lo convierte solo al exportar con «+Y Up») | Si es más alto que largo, se avisa «puede estar acostado». |
| Frente | La unidad **mira hacia +Z**: la defensa delantera queda en +Z; el costado derecho (copiloto), en −X | Si el largo queda sobre X, se avisa: el visor la mostraría de costado. |
| Origen | En el piso (**Y = 0** bajo las llantas), centrado a lo ancho | Si las llantas no tocan Y = 0, se avisa. |
| Escena | Una sola escena; sin cámaras, luces ni animaciones (se ignoran) | — |
| Caja de carga (opcional) | Propiedades de la escena `caja_piso_m` (altura del piso de carga sobre Y = 0) y `caja_atras_m` (de la parte más trasera del modelo al fondo de la caja), en metros. En Blender: Propiedades de escena › Propiedades personalizadas; se exportan solas. También se acepta `asset.extras.caja_carga = {"piso_m": 0.85, "atras_m": 0.05}` | Sin ellas, las cotas de la caja se dibujan en la parte trasera, centradas a lo ancho y con el piso al 44 % de la altura total del modelo. |

## 3. Apariencia

- Materiales PBR estándar de glTF (metallic-roughness): color, metal, rugosidad y, si se quiere, mapas de normales.
- La misma marca, modelo, color, rines y rotulación de la unidad real.
- **Placas ilegibles o sin caracteres.** No incluya personas, el patio del cliente ni el fondo.
- Interiores de cabina innecesarios: bastan ventanas oscuras o polarizadas. Ahorran triángulos.
- La caja de carga con sus medidas reales. El visor no dibuja la caja interior; para comprobar el acomodo se usa Carga.

## 4. Cómo se carga

- **En lote:** en la carpeta de imágenes, `unidades/QWJ-525-Y.glb` junto a `QWJ-525-Y.webp`, y
  `implementador --login USUARIO imagenes CARPETA`. Informa los triángulos, las medidas en metros y los avisos.
- **Una por una:** Flota › Unidades › «Cargar modelo 3D». Los roles Implementador y Administración pueden hacerlo.
- Se guarda en `%LOCALAPPDATA%\ComercialPlanner\data\modelos3d\` y la carga queda en la bitácora.
- «Quitar modelo 3D» lo retira. La unidad vuelve a mostrar sólo su imagen.

## 5. Revisión rápida antes de cargar

1. Ábralo en Blender (Archivo › Importar › glTF 2.0) o en el visor de su herramienta.
2. Revise que esté a escala real y que la unidad esté de pie y mirando al frente.
3. Revise el peso del archivo y el conteo de triángulos.
4. Revise que no lleve compresión Draco ni Meshopt. En Blender, al exportar: Compresión desactivada.
5. Si al cargarlo aparecen avisos, corríjalos en el modelo y vuelva a cargarlo. Los avisos no impiden verlo.

## Visor

Al abrir la unidad, el visor encuadra el modelo de cerca en vista ¾ y lo gira solo (se detiene al arrastrar y retoma a los 2.5 s;
el botón «Girar» lo apaga). Sobre el modelo dibuja la caja de carga con las medidas interiores del catálogo (largo, ancho y alto);
el botón «Cotas» la oculta. Si la caja dibujada no coincide con la del modelo, revise las medidas del catálogo o agregue al GLB las
propiedades de la caja de carga (§2).

`<model-viewer>` 3.5.0 (Apache-2.0, con three.js 0.163, MIT), incluido en el Planner en `vendor/model-viewer/`. Se carga sólo
cuando se abre una unidad con modelo y funciona sin internet.
