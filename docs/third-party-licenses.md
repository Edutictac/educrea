# Licencias de terceros

## Lucide (iconos) — auditoría del 2026-11-03

**Veredicto: apto para uso, con condiciones de atribución.** Se auditó `lucide-static` 1.67.0 (npm, `license: ISC`),
verificando que el `LICENSE` del paquete coincide con el del repositorio oficial y que los 2296 SVG llevan el
encabezado `@license lucide-static … ISC`.

- **Licencia:** ISC (permisiva), con una lista de 115 iconos derivados de Feather que, además, están bajo MIT
  (Cole Bemis). Ambas exigen conservar el aviso de copyright y de permiso en las copias. No hay copyleft ni cláusulas
  de red o patentes.
- **Compatibilidad con AGPL-3.0:** ISC y MIT son permisivas y compatibles con la AGPL-3.0 (la FSF las lista como
  compatibles con la GPL). Los iconos conservan su licencia propia dentro del proyecto; no se relicencian.
- **Forma de uso decidida:** se copian SVG sueltos y sin modificar a `third_party/lucide/icons/` (sin añadir la
  librería `lucide` como dependencia ni cargar nada desde una CDN). `third_party/lucide/LICENSE` es copia literal.
  `manifest.json` indica la licencia de cada icono; hoy 52 iconos (28 añadidos el 2026-11-06 para la interfaz de la aplicación, del mismo paquete y versión, copiados sin modificar y evitando los iconos renombrados desde Feather), 16 de ellos derivados de Feather
  (`music`, `check`, `clock`, `circle-help`; este último por ser el renombrado de `help-circle`).
- **Obligaciones al exportar (decisión del 2026-11-03):** el aviso viaja con el **código fuente**, no con la imagen.
  - Al insertar un icono (o crear una infografía con la plantilla) se añade en el `<head>` un comentario HTML con el
    crédito «Iconos: Lucide (ISC; MIT los derivados de Feather), https://lucide.dev» (una sola vez por archivo).
  - El ZIP del proyecto incluye `LICENSES/lucide-LICENSE.txt` (copia literal del `LICENSE`) cuando algún archivo
    menciona Lucide. La copia empaquetada en la API (`apps/api/educrea_api/data/`) está protegida por un test que
    exige que coincida con `third_party/lucide/LICENSE`.
  - **Los PNG no llevan crédito visible.** Un PNG es una captura de una página; los textos de ISC/MIT hablan de
    «copias del software» y no se pronuncian sobre capturas, así que se interpreta que basta con el aviso en el HTML
    fuente y en el ZIP, que son los que contienen los SVG. Esta interpretación es una decisión de producto, no una
    certeza jurídica; si se distribuyeran los SVG por separado, el aviso debe acompañarlos.
- **Marca:** el nombre y logotipo de Lucide no se usan como marca del producto; solo se acredita al origen.
- **Revisión periódica:** al actualizar la versión, repetir la comparación de `LICENSE`, la lista de iconos de Feather
  y la prueba `third_party.test.ts` (comprueba manifiesto, cabeceras ISC y coherencia de la lista de Feather).

Esta auditoría es técnica, no asesoramiento jurídico; para un servicio comercial (fase 9) conviene una revisión legal.

## ARASAAC (pictogramas) — 2026-11-13

**Uso:** banco de imágenes libres integrado por API en el panel de imágenes del proyecto. No se copian SVG ni se
cargan recursos desde una CDN: la API de EduCrea busca y descarga el PNG en el servidor, lo valida por firma y tamaño
y lo guarda en la biblioteca del proyecto.

- **Autoría y procedencia:** Sergio Palao para ARASAAC (Portal Aragonés de la Comunicación Aumentativa y Alternativa,
  Gobierno de Aragón), https://arasaac.org.
- **Licencia:** CC BY-NC-SA 4.0. Exige atribución, no permite uso comercial y obliga a compartir las adaptaciones
  bajo la misma licencia.
- **Atribución que se guarda:** cada imagen importada lleva en su crédito «Sergio Palao / ARASAAC / CC BY-NC-SA 4.0»
  y el enlace al pictograma de origen. La interfaz muestra la licencia y el enlace antes de importar.
- **Límite de uso:** el servicio de pago de EduCrea no debe reutilizar estos pictogramas en materiales vendidos sin
  revisar la cláusula NC. Para uso docente sin ánimo de lucro encaja; si se comercializa, hay que filtrar el banco o
  sustituirlo.

## Openverse (imágenes) — 2026-11-13

**Uso:** banco agregado de imágenes con licencias Creative Commons, consultado por API desde el servidor. El
navegador nunca contacta con Openverse; la API de EduCrea descarga y valida la imagen (PNG/JPEG, 2 MB) antes de
guardarla en la biblioteca del proyecto.

- **Licencias admitidas:** CC0 1.0, CC BY y CC BY-SA. Se descartan las licencias NC (no comercial) y ND (sin
  obras derivadas). La consulta usa `license_type=commercial` y se vuelve a filtrar por código de licencia.
- **Atribución:** se guarda el texto de atribución que devuelve Openverse (autor, licencia y enlace) y la URL del
  recurso original. Las exportaciones HTML/DOCX/PDF incluyen el bloque de créditos y el ZIP añade
  `imagenes/CREDITOS.txt`.
- **Limitaciones:** Openverse es un agregador; cada imagen conserva la licencia de su fuente. Las licencias BY-SA
  exigen compartir igual las adaptaciones. Revisar los términos y límites de la API antes de un uso intensivo.
- **Sin clave:** el uso básico es anónimo y tiene límites de peticiones. Si se necesita más capacidad, valorar una
  clave de Openverse y guardarla en `pass`.

## Wikimedia Commons (imágenes) — 2026-11-13

**Uso:** banco consultado por la API MediaWiki desde el servidor. Solo se aceptan archivos PNG/JPEG de la namespace
`File:`; la API devuelve autoría, licencia y URL de la página del archivo. Se descartan licencias NC/ND y se guarda la
atribución en el crédito de la imagen.

- **Licencias:** las de Wikimedia Commons (CC0, CC BY, CC BY-SA, dominio público y otras licencias libres). Cada
  archivo conserva la suya; las BY-SA exigen compartir igual las adaptaciones.
- **Atribución:** se muestra el autor, la licencia y el enlace a la página del archivo. Las exportaciones incluyen el
  bloque de créditos y el ZIP añade `imagenes/CREDITOS.txt`.
- **Límites:** las imágenes originales pueden ser muy grandes; si superan 2 MB se usa la miniatura.

## Mulberry Symbols (pictogramas) — 2026-12-23

**Uso:** colección Mulberry, de Steve Lee, consultada por la API pública de Global Symbols (sin clave). Solo se aceptan
símbolos de esa colección; el SVG se sanea y se convierte a PNG en el servidor con CairoSVG (LGPL-3.0, dependencia de Python;
`libcairo2` en la imagen), porque la biblioteca del proyecto no admite SVG.

- **Licencia:** CC BY-SA 4.0. Permite uso comercial, exige atribución y compartir igual las adaptaciones.
- **Búsqueda:** en castellano e inglés. No está etiquetada en valenciano: se prueba la palabra en castellano y después su
  término inglés (`vendor/edutictac_banks/data/icon_terms.txt`).

## iNaturalist (fotografías de seres vivos) — 2026-12-23

**Uso:** API pública de iNaturalist (sin clave). Se busca por el nombre común o científico y solo se muestran fotos con licencia
CC0, CC BY o CC BY-SA; cada foto lleva la suya. Las fotos sin licencia, NC o ND se descartan.

- **Atribución:** autoría, licencia y enlace a la observación, en el crédito de la imagen.
- **Privacidad:** se excluyen las observaciones de personas y no se guardan el lugar ni la fecha.
- **Límites:** la identificación la hace la comunidad y puede contener errores; conviene que el docente la revise.

## The Met (imágenes) — 2026-11-13

**Uso:** Collection API del Metropolitan Museum of Art. Solo se muestran obras con `isPublicDomain=true` y
`primaryImage` disponible. La búsqueda usa el endpoint paginado `v1.1` (el `v1` se retiró el 2026-10-01).

- **Licencia:** CC0 1.0 para las imágenes en dominio público. No exige atribución, pero se conserva la autoría, la
  fecha y el enlace a la ficha de la obra.
- **Límites:** si `primaryImage` supera 2 MB se usa `primaryImageSmall`. La búsqueda está en inglés.

## Tipos de letra para fichas impresas — 2026-12-23

**Uso:** se incrustan sin modificar (archivos originales en `apps/api/educrea_api/data/fonts`, con su licencia al lado) como
`data:` en la ficha HTML, su PDF y las tarjetas cuando el docente elige esa letra. No se descargan en tiempo de ejecución.

- **Playwrite ES** (letra escolar ligada, TypeTogether / The Playwrite Project Authors, repositorio google/fonts):
  SIL Open Font License 1.1. Permite uso comercial e incrustación; sin nombre reservado.
- **OpenDyslexic** Regular y Bold (Abbie Gonzalez): SIL Open Font License 1.1 con el nombre reservado «OpenDyslexic»:
  no se recorta, convierte ni modifica; solo se incrustan los archivos originales.
- La OFL es compatible con la AGPL del proyecto para distribuir las fuentes junto al código.

## Pie común de EduTicTac Commons

La hoja `apps/web/src/styles/edutictac-footer.css` es copia sin modificar del pie canónico
publicado en `https://commons.edutictac.es/assets/edutictac-footer.css`, reutilizado entre
las aplicaciones del ecosistema EduTicTac bajo AGPL-3.0. Se conserva su cabecera de procedencia.
El componente Vue adapta únicamente nombre, versión, enlaces e idioma; sus variables usan
la paleta de EduCrea. No añade paquetes ni cargas desde CDN.

El pie enlaza copias locales del texto AGPL del proyecto y del aviso ISC/MIT de Lucide,
conservadas sin modificar en `apps/web/public/licenses/`. Al actualizar las licencias,
actualizar también esas copias.
