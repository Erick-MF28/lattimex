# Translating the Planner

The Planner is written in Spanish. English comes from a catalog that maps each Spanish text to its English
version, applied in the browser by [`lattimex/planner_v2/i18n.js`](../../lattimex/planner_v2/i18n.js).
The views (`vista_*.js`) do not change for translation.

## How it works

- **Language.** On first use the Planner follows the browser language (Spanish if it starts with `es`,
  English otherwise). The **ES | EN** switch in the top bar and on the sign-in screen saves the choice in the
  browser (`localStorage`, key `ltx_lang`). `?lang=en` or `?lang=es` in the address does the same; the start
  window uses it once, with the Windows language.
- **What gets translated.** Text on screen, the `placeholder`, `title`, `aria-label` and `alt` attributes,
  the page title, `confirm`/`alert` boxes and the WhatsApp message. Dates and numbers use `en-US` or `es-MX`.
- **What does not.** Data people enter (names, addresses, notes, descriptions), anything inside an element
  with `data-sin-traducir`, and CSV column names: the import reads them as they are, so the help text shows
  them in Spanish on purpose.

## The catalog

[`lattimex/planner_v2/i18n_en.js`](../../lattimex/planner_v2/i18n_en.js) is one `I18N.add({...})` call with
`'Spanish text':'English text'` pairs. Repeated spaces do not matter. Two wildcards:

| Wildcard | Matches | Use it for |
|---|---|---|
| `{}` | any text (at least one character); it is translated in turn | names, folios, nested phrases: `'Hoja de carga · R-{}'` |
| `{n}` | a number only (with `$`, `%`, commas or dots) | counts, so user data is never touched: `'{n} entregas':'{} deliveries'` |

In the English side every wildcard is written `{}` and filled in order. If a text has no entry, the
translator also tries: its parts split by ` · `; a comma list (only if every item translates, so addresses
stay intact); a trailing `:` `*` or `…`; and a leading code such as `03`, `CFG` or `R-01`.

## Adding a text

1. Write the new text in Spanish in the view, as usual.
2. Add its pair to `i18n_en.js`. For text built with `${…}`, use `{}` or `{n}` where the values go. Prefer
   `{n}` whenever the value is a number.
3. Check it: run the Planner, switch to **EN** and open the screen. Anything still in Spanish is missing from
   the catalog.

Server messages that reach the browser (`error`, `mensaje`) and engine notices are in the same catalog: add
their Spanish text exactly as the server sends it.

## Vocabulary

| Spanish | English |
|---|---|
| guía | shipment |
| operación | operation |
| optimización · corrida | optimization · run |
| asignación | assignment |
| unidad | vehicle |
| operario | driver |
| jornada | shift |
| ventana de entrega | delivery window |
| acomodo | loading plan |
| tramo · carril · nivel | section · lane · level |
| hoja de carga · de descarga | loading sheet · unloading sheet |
| bitácora | audit log |
| CEDIS | distribution center (DC) |
| no entregable | undeliverable |

Folio classes (`OPE`, `OPT`, `A`, `HC`, `HD`, `G-…`) and the names of the cores (SENDA5, SENDA-TW, P3L, H4)
are not translated.
