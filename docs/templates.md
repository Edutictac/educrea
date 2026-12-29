# Plantillas guiadas (Fase 7)

EduCrea ofrece varias plantillas, en castellano, catalán, valenciano e inglés, que se eligen al crear un proyecto («¿Qué quieres crear?»). Además se puede crear una situación de aprendizaje o un proyecto en blanco.

| Plantilla | Tipo | Archivos | Qué rellena la IA |
|---|---|---|---|
| Sopa de letras | interactiva | motor + `datos.js` | `words` con vocabulario y pistas; el motor coloca todas las palabras |
| Crucigrama | interactiva | motor + `datos.js` | `words` con respuestas y pistas; el motor calcula los cruces |
| Escuchar y responder | interactiva | motor + `datos.js` + audio local | `audio`, `transcript` y `questions` a partir del texto revisado |
| Verdadero o falso | interactiva | motor + `datos.js` | `statements` con afirmación, booleano y explicación obligatoria |
| Completar huecos | interactiva | motor + `datos.js` | `items` con frase, respuestas válidas y explicación; banco o escritura libre |
| Batería de ejercicios | interactiva | motor + `datos.js` | `blocks` de opción múltiple, verdadero/falso y completar huecos en una sola actividad |
| Cuestionario | interactiva | motor + `datos.js` | `questions` (opción única, explicación) |
| Emparejar | interactiva | motor + `datos.js` | `pairs` (desplegables, sin arrastrar) |
| Ordenar una secuencia | interactiva | motor + `datos.js` | `items` en el orden correcto |
| Tarjetas de repaso | interactiva | motor + `datos.js` | `cards` (anverso y reverso) |
| Clasificar | interactiva | motor + `datos.js` | `groups` e `items` |
| Lectura por partes | interactiva | motor + `datos.js` | `sections` con «Saber más» y preguntas |
| Infografía | HTML/SVG | `infografia.html` | el HTML, conservando su estructura |
| Ficha imprimible | Markdown | `ficha.md` | las cuatro secciones y, si se pide, el solucionario (página aparte para el docente). Con la opción «Comprensión lectora», un texto y preguntas literales, inferenciales y críticas |
| Ficha de cálculo | Markdown | `ficha.md` | nada en la versión base: operaciones (en línea o en columna) y soluciones las genera `services/calc.py`; la IA solo añade problemas de enunciado (opcional) y no puede tocar lo generado |

## Diseño

- **Motor fijo + datos.** Cada plantilla interactiva tiene un motor revisado (`index.html`, `style.css`, `comun.js`, `script.js`, en `apps/api/educrea_api/data/templates/`) y un archivo de datos `datos.js` con la forma `window.EDUCREA_DATA = {...};`. La IA solo rellena `datos.js`: la salida es pequeña, no puede romper la accesibilidad del motor y se comprueba con un esquema.
- **Validación.** `services/templates.py` define un esquema por plantilla: longitudes, índices de respuesta que existen, `right` distintos, grupos existentes, imágenes solo de `imagenes/` y con texto alternativo. Una propuesta que toca el motor o cuyos datos no pasan el esquema **nunca se aplica sola**: queda pendiente y el docente ve la lista de problemas.
- **Accesibilidad.** Los motores construyen la página con `textContent` y nodos DOM, sin HTML en cadenas. Funcionan con teclado y lector de pantalla: no hay arrastrar y soltar (se usan desplegables y botones Subir/Bajar), el foco es visible, los resultados se anuncian en regiones `aria-live`, las tarjetas usan `aria-pressed` y la lectura por partes, `<details>`. Las opciones del encargo «texto grande» y «alto contraste» se aplican con las clases `grande` y `contraste`. Se respeta `prefers-reduced-motion` y hay estilos de impresión.
- **Cambios del encargo.** Al guardar un cambio de idioma, texto grande, alto contraste o etapa de Infantil, la API actualiza los controles de `datos.js` y la etiqueta de idioma de la página de plantilla en la misma operación. También lo hace al restaurar una versión del encargo. Se conservan los ejercicios y su redacción original y, si no cambia el idioma, los textos de botones que haya personalizado el docente. Abrir proyectos anteriores no modifica sus archivos; al guardar su encargo, la actividad pasa a seguirlo. «Deshacer» sigue disponible aunque se hayan cambiado estas opciones después de aplicar la propuesta. Las propuestas de IA para `datos.js` reciben los controles del encargo antes de validarse (o los del encargo que traiga la propia propuesta). La lectura en voz alta requiere una voz local del idioma elegido.
- **Dónde están las reglas del encargo.** En la API, `services/project_info.py` lee `activity.json` y `services/brief.py` decide qué opciones guarda un proyecto nuevo (`BRIEF_FIELDS` y `new_brief`) y cuándo se aplican a la actividad. La función `controls` de `services/templates.py` elige cuáles llegan a `datos.js`, y las instrucciones para la IA están en `services/templates.py` y `services/ai/engine.py`. En la web, `services/brief.ts` reúne el tipo, los valores por defecto, la lectura y lo que se guarda desde el formulario del modo docente; el campo se dibuja en `TeacherWorkspace.vue`. Al añadir una opción, revisa todos esos sitios y añade su prueba en `tests/test_brief_rules.py` y `TeacherWorkspace.test.ts`.
- **Vista previa.** La lista de archivos marca con `is_sample` los ejemplos de plantilla. El visor consulta la marca de `datos.js` para la actividad y la del documento seleccionado para la ficha. Las operaciones de cálculo y las fichas convertidas se ven desde la primera versión.
- **Impresión desde el navegador.** Se imprime el contenido completo: todas las partes de la lectura con «Saber más» abierto, el anverso y el reverso de las tarjetas, las respuestas entre las que elegir en «Emparejar» y los tableros ajustados al ancho del papel. `tests/test_student_output.py` lo comprueba, junto con la nota SCORM, el teclado y los avisos al lector de pantalla.
- **Idiomas.** Los textos de la interfaz de la actividad (`labels`) y los ejemplos iniciales van en castellano, catalán, valenciano o inglés según el encargo. `lang` es `es`, `ca` (catalán), `ca-ES-valencia` (valenciano) o `en`.
- **Sin red.** Sin CDN, fuentes ni recursos externos: la actividad funciona en la vista previa aislada y descomprimida desde el ZIP. Las imágenes de la biblioteca se incrustan también cuando se citan en `datos.js` (`"image": "imagenes/…"`).
- **Limitación conocida.** La exportación PNG elimina los scripts, así que solo es útil para la infografía y no para las plantillas interactivas.

## Flujo guiado

1. «Mis proyectos» → elegir plantilla → título, idioma, nivel, de qué trata, material de partida opcional (PDF, DOCX…) y accesibilidad → «Crear y abrir».
2. El proyecto se abre en modo docente con el encargo guardado y los archivos de la plantilla; «Generar la primera versión con IA» rellena el contenido.
3. Revisión en la vista previa (actividades) o en «Materiales de aula» (ficha y situación). Los cambios posteriores, desde el asistente o en modo avanzado.

En la página del proyecto, las herramientas secundarias (fuentes, imágenes, DUA, historial y, en modo avanzado, capacidades) van dentro de «Más herramientas», plegado en modo docente.

API: `GET /api/templates` y `POST /api/projects/{id}/template` (`{template, brief}`, solo en proyectos vacíos).

## Exportación SCORM para Aules/Moodle

`GET /api/projects/{id}/export.scorm.zip` genera un paquete **SCORM 1.2** con la misma actividad sin conexión del ZIP, más `scorm.js` (puente con la API del LMS) e `imsmanifest.xml`, que declara todos los archivos. No incluye el encargo (`activity.json`) ni los documentos Markdown del proyecto (por ejemplo, `ficha.md` con su solucionario), porque en la plataforma los podría abrir el alumnado; solo viaja un `.md` si la propia actividad lo nombra. El ZIP sí lo lleva todo: es la copia de quien enseña.

- Los motores avisan del resultado con `EDU.report(aciertos, total)` (cuestionario, emparejar, ordenar, clasificar, completar huecos, verdadero o falso, escuchar y responder, sopa de letras, crucigrama y batería de ejercicios) y `EDU.complete()` (tarjetas, al girarlas todas; lectura, al llegar al final). Fuera de un LMS no hacen nada.
- `scorm.js` busca la API en las ventanas padre, inicia el intento (`incomplete`), envía la **mejor puntuación del intento** sobre 100, también si el alumnado sale y vuelve a entrar (`cmi.core.score.raw`, con `lesson_status = completed`) y cierra el intento al salir.
- Las actividades HTML sin plantilla con puntuación se marcan como completadas al abrirse.
- En Aules: «Añade una actividad o un recurso» › «Paquete SCORM» › subir el ZIP › en «Calificación», «Calificación más alta». La interfaz incluye estos pasos.
- «Tarjetas» y «Lectura» se completan al terminarlas, no al abrirlas (salvo si el proyecto conserva un motor anterior al aviso).
- Los proyectos de plantilla creados antes del 2026-11-06 deben pulsar «Actualizar la plantilla» para que el motor envíe la nota.
- Pendiente: probarlo en un curso real de Aules (se ha probado con una API SCORM simulada en un navegador real).

## Completar huecos (2026-11-07)

Al crear el proyecto se elige «Elegir del banco de palabras» o «Escribir la respuesta».
La elección se guarda en el encargo como `gap_mode` (`bank` o `text`) y en `datos.js` como `mode`.
La IA genera de 1 a 30 frases (`items`), cada una con un único marcador `___`, una lista
`answers` de respuestas válidas (1–10), explicación opcional `feedback` e imagen opcional con texto alternativo.
La primera respuesta de cada frase forma el banco común, sin duplicados y desordenado; cada desplegable
permite reutilizar palabras, de modo que varias frases pueden compartir solución.

En escritura libre se admiten todas las alternativas declaradas. La corrección normaliza Unicode,
ignora mayúsculas y espacios sobrantes, iguala el apóstrofo recto y el tipográfico, y conserva tildes, `ñ` y puntuación para ejercicios de ortografía.
«Comprobar» muestra aciertos, errores, respuestas vacías y explicaciones, y comunica la puntuación al SCORM.
«Volver a empezar» limpia las respuestas y devuelve el foco al primer hueco. Los controles tienen
etiquetas con la frase completa, resultados asociados y navegación nativa con teclado.

## Verdadero o falso (2026-11-07)

La plantilla `verdadero_falso` contiene de 1 a 30 `statements`: `text` (afirmación),
`answer` (booleano JSON `true`/`false`) y `feedback` (explicación obligatoria). Admite
imagen local con texto alternativo. Se rechazan respuestas como `"false"`, `0` o `1`
para que el motor y el validador interpreten siempre igual la solución.
La guía de IA pide mezclar afirmaciones verdaderas y falsas y evitar ambigüedades y dobles negaciones.

Cada afirmación tiene un grupo de botones de opción nativos con leyenda y resultado asociado.
«Comprobar» distingue respuestas correctas, incorrectas y vacías, muestra la explicación y comunica
la puntuación al SCORM. «Volver a empezar» limpia selección y resultados y lleva el foco a la primera opción.
Las etiquetas y ejemplos están disponibles en castellano, catalán y valenciano.

## Batería de ejercicios (2026-11-08)

La plantilla `bateria` agrupa en una sola página de 1 a 3 bloques sin repetir tipo:
`choice` (opción múltiple), `true_false` (verdadero o falso) y `gap` (completar huecos).
Cada bloque reutiliza el esquema de su plantilla: `questions`, `statements` o `items`, con
imágenes locales y texto alternativo. El docente elige los tipos al crear el proyecto (los tres
por defecto); la elección queda en `mix` dentro del encargo y la IA solo rellena los bloques
elegidos. La guía pide 8-12 ítems en total, 2-4 por bloque; el esquema admite de 3 a 30 y una
sola corrección con reintento y nota SCORM. El bloque de huecos conserva `mode` (`bank` o `text`).

## Escuchar y responder (2026-11-07)

La plantilla `escucha` usa un audio de la biblioteca del proyecto y preguntas de opción única.
Tras crear el proyecto, el panel «Audios del proyecto» aparece en el encargo (y también está en
«Más herramientas»). Se sube un MP3, WAV u Ogg Vorbis/Opus, con título, transcripción revisada
(o descripción musical de lo que realmente se escucha) y crédito/licencia. El docente confirma
que tiene permiso y que el audio no contiene datos personales del alumnado. Hasta 10 archivos,
10 MB por archivo y 50 MB por proyecto; el tipo se comprueba por cabecera, no por extensión.
No se recodifica ni se ejecuta ningún decodificador en el servidor.

La biblioteca se guarda en `project_audios` (migración reversible `0019_project_audios`), con
propiedad y CSRF en sus operaciones. Se copia al duplicar el proyecto y se elimina con él.
Las rutas relativas `audios/<nombre>` viajan en ZIP y SCORM, con `audios/CREDITOS.txt` y entradas
en el manifiesto. La vista previa incorpora los archivos como `data:audio/...`; la CSP permite
`media-src data:` y mantiene bloqueadas las peticiones de red. No se incrusta audio en PDF/DOCX.

La IA recibe `available_audio` con ruta, título, transcripción/descripción y crédito, nunca los
bytes. No hay reconocimiento automático del audio ni generación de voz. La primera generación
sin audio devuelve un aviso para subirlo. La propuesta debe elegir una ruta existente y copiar
su transcripción exacta; un recurso inventado o una transcripción alterada queda pendiente de
revisión. Las preguntas deben basarse solo en el texto del docente. El texto debe describir
con precisión todo lo necesario para contestarlas, especialmente en ejercicios musicales.

`datos.js` contiene `audio`, `transcript` y `questions` (el mismo esquema del cuestionario).
El reproductor usa controles nativos sin reproducción automática; se puede escuchar varias veces.
La transcripción está en un desplegable accesible. Las preguntas tienen corrección, explicación,
reintento y puntuación SCORM. Al modificar la biblioteca, hay que regenerar o revisar la actividad
para actualizar sus preguntas y la copia de la transcripción. La reproducción depende de los
códecs admitidos por el navegador; el alumnado conserva la alternativa textual.

## Sopa de letras y crucigrama (2026-11-07)

Las plantillas `sopa_letras` y `crucigrama` usan `words`: de 2 a 12 objetos con `word`
(palabra o expresión breve) y `clue` (pista/definición, obligatoria). La IA propone vocabulario,
no posiciones. El motor fijo monta el tablero en el navegador, sin red ni bibliotecas externas.
Los dos motores comparten `pasatiempos.js`, que se concatena dentro de `script.js` al crear o
actualizar la plantilla; los proyectos conservan los cinco archivos habituales.

Se admiten entre 2 y 14 letras por respuesta al omitir tildes, espacios, guiones, apóstrofos
y puntos. Se conservan `Ñ` y `Ç`; `l·l` ocupa dos casillas. Se rechazan duplicados tras esta
normalización y símbolos ajenos al alfabeto admitido. Las palabras y pistas visibles conservan
la escritura original. El tablero, la ayuda y los ejemplos están en castellano, catalán, valenciano e inglés.
Las casillas libres de la sopa se rellenan con el alfabeto del idioma (`Ñ` en castellano, `Ç` en catalán y valenciano)
y con cualquier otra letra que lleven las palabras, para que ninguna se delate por ser la única.

- **Sopa de letras:** horizontal, vertical y diagonal en ambos sentidos. Se seleccionan la primera
y la última letra con dos pulsaciones, sin arrastrar. Las flechas mueven el foco; Intro/Espacio
seleccionan y Escape cancela el inicio. Solo una casilla entra en el recorrido con Tab. Hay un
formulario equivalente de coordenadas inicio/final (fila y columna), con límites y pasos enteros.
La lista incluye vocabulario y pistas; cada hallazgo se marca con texto y subrayado. Se acepta
cualquier aparición recta de la palabra, aunque no sea la colocación inicial del motor. Encontrar
la misma palabra otra vez no suma. Si la colocación aleatoria no encuentra sitio, se rehace el
tablero con una fila por palabra: nunca se pierde vocabulario.
- **Crucigrama:** prueba distintas palabras iniciales, prioriza las largas y busca cruces compatibles, evitando letras
contradictorias, solapamientos paralelos y contactos que unan respuestas sin una casilla vacía.
Cada respuesta se escribe en un campo con su pista, número, orientación y longitud. El tablero
numerado muestra las letras introducidas; un `?` señala contradicciones en un cruce. Los campos
etiquetados proporcionan la alternativa al tablero visual, que no se repite al lector de pantalla.
Si no hay un cruce válido, se crea un grupo separado y se muestra un aviso; todas las palabras
siguen disponibles. La guía pide vocabulario que comparta letras para favorecer los cruces.

Ambas actividades anuncian el resultado, permiten reintentar, funcionan sin conexión y envían
la puntuación al SCORM. El puente conserva la mejor puntuación del intento. Los tableros mantienen
casillas legibles con desplazamiento en pantallas pequeñas y estilos de impresión. La impresión
se realiza desde el HTML abierto en el navegador; no se genera un PDF de la actividad interactiva.
No hay dependencias nuevas ni migraciones. Pendiente desplegar y validar con profesorado/Aules real.

## Comprensión lectora (2026-12-25)

Es una **opción de «Ficha imprimible»** (`reading: true` en el encargo), no una plantilla nueva: así aprovecha sin cambios el
solucionario, la ficha multinivel, el número de ejercicios, las versiones A/B/C, las letras y las exportaciones, y no aparece un
tipo de proyecto que otras partes tendrían que conocer. Para que se encuentre a la primera, «¿Qué quieres crear?» tiene en el
grupo de lectura la tarjeta «Comprensión lectora», que crea la ficha con la opción ya marcada. En el encargo sustituye a los
tipos de ejercicio; por defecto son 6 preguntas, y como mínimo 3.

La sección de actividades empieza con el texto (título `###` y párrafos) y sigue con las preguntas numeradas, que llevan el tipo
en la consigna: `1. **Literal · ¿…?**`, `Inferencial` y `Crítica` (`Literal`, `Inferential` y `Critical` en inglés). La IA escribe un
texto original o copia sin cambios el que el docente pega en las instrucciones o sube como fuente. En una ficha multinivel, cada
nivel lleva su versión del texto.

La comprobación de la propuesta avisa, y no la aplica sola, si falta el texto o alguno de los tres tipos de pregunta, en cada
nivel si los hay. Solo mira la etiqueta: que una pregunta «inferencial» lo sea de verdad lo tiene que revisar el docente.

## Juegos de papel: memory, dominó y bingo (2026-12-25)

`GET /api/projects/{id}/export.game.pdf|html?game=memory|domino|bingo&seed=1&cards=24` (apartado «Juegos de papel» en Descargar), con
las parejas de «Emparejar» o de «Tarjetas de repaso» (anverso y reverso). `services/paper_games.py` los calcula al descargar, sin
IA y sin guardar nada; reutiliza las tarjetas de `services/cards_print.py`. La misma lista, juego y mezcla (`seed`) dan siempre el
mismo resultado. La última página es para el docente: reglas y soluciones.

- **Memory:** dos tarjetas por pareja, barajadas. Mínimo, 4 parejas. En «Emparejar» sustituye a las antiguas «Tarjetas para
  recortar» (`export.cards`), que quedan solo para «Tarjetas de repaso», con anverso y reverso.
- **Dominó:** cada ficha lleva la respuesta de una pareja y la pista de la siguiente; todas forman una cadena cerrada. Mínimo, 6
  parejas. Si una respuesta se repite en varias parejas, la cadena puede cerrarse antes de tiempo y la hoja del docente lo avisa.
- **Bingo:** de 2 a 40 cartones con respuestas, sin dos cartones con el mismo conjunto. El tamaño depende de las respuestas
  distintas: 3 × 3 desde 11, 2 × 3 desde 8 y 2 × 2 desde 6 (o menor si no salen bastantes cartones diferentes). La hoja del docente
  trae las pistas en orden de lectura.

Las parejas repetidas cuentan una vez. Si hay pocas, si se piden demasiados cartones o si un texto no cabe (120 caracteres en
memory, 90 en dominó y 60 en las respuestas del bingo), se responde 422 con la explicación. Admite imágenes (en memory y dominó),
texto grande, alto contraste y las letras ligada y para dislexia. No hay DOCX, igual que en las tarjetas para recortar.

## Crucigrama en papel (2026-12-25)

«Convertir en ficha» admite también el crucigrama. `services/puzzles.py` calcula la misma cuadrícula que `pasatiempos.js` (una
prueba compara los dos); solo cambia si la de pantalla no cabe a lo ancho del A4 con casillas de 8,5 mm: entonces elige otra o la
gira. La ficha lleva la cuadrícula numerada vacía y las pistas (horizontales y verticales); el solucionario, las respuestas y la
cuadrícula resuelta. Si alguna palabra no se cruza con las demás, se avisa en la propia ficha.

En `ficha.md` la cuadrícula es una tabla normal: `■` marca las casillas que no se usan. La maqueta (PDF, HTML y vista previa) y el
filtro de DOCX dibujan solo las casillas con letra. En PDF, si la cuadrícula es estrecha, las
pistas van a su lado; si no, debajo en dos columnas. Las casillas se reducen hasta 6,5 mm para que quepa todo en una página. Cuando
no cabe, la cuadrícula se queda en la primera y el bloque de pistas pasa entero a la siguiente. En DOCX los números de las casillas son pequeños, pero editables.
En pantallas estrechas las casillas se encogen hasta caber y las pistas van debajo; el papel no cambia.

## Operaciones en columna, llevadas y resto (2026-12-25)

La ficha de cálculo admite cuatro opciones más en el encargo, todas opcionales. Sin ellas, la misma semilla da exactamente la
misma ficha que antes (lo comprueba una prueba con una huella de 400 fichas).

| Campo | Valores | Qué hace |
|---|---|---|
| `calc_format` | `line` (por defecto), `column` | Escribe sumas, restas, multiplicaciones y divisiones en columna, con espacio para operar. Las combinadas siguen en línea |
| `calc_carry` | `any` (por defecto), `with`, `without` | Sumas y restas con y sin llevadas, siempre con llevadas o sin ninguna. «Siempre» pide al menos una que pase a una columna con cifras: 947 + 428 sirve, 33 + 75 = 108 no. Con números de una cifra no hay otra columna, así que valen 7 + 8 y 13 − 7. «Sin llevadas» no admite ninguna, tampoco la última |
| `calc_remainder` | `false` (por defecto), `true` | Divisiones con resto (nunca 0); el solucionario da cociente y resto |
| `calc_multiplier` | `1` (por defecto), `2` | Cifras del número por el que se multiplica. Con 2 (34 × 27) no acaba en 0 y, en columna, hay sitio para los dos productos parciales y su suma. Con números de una cifra no cambia nada |

En `ficha.md` la tabla de operaciones es la de siempre (`a) 345 + 278 = ___`) con flechas (`↓`) en la cabecera. La maqueta
reconoce esa cabecera y dibuja cada operación en columna, con cifras alineadas aunque la ficha use la letra ligada o
OpenDyslexic. Así siguen funcionando las versiones A/B/C y la comprobación de que la IA no toca las operaciones. Una casilla
que el docente reescribe de otra forma se imprime tal cual. La división usa la caja española en los cuatro idiomas.

**En DOCX** cada operación ocupa varias filas de una tabla sin bordes, con las cifras alineadas a la derecha: se lee y se puede
editar, pero la división se separa con una barra (`1447 | 3`) en vez de la caja, y el espacio para operar es menor que en PDF. Además, el procesador de textos puede partir una operación entre dos páginas: para
imprimir, mejor el PDF.

## Versiones A/B/C de una ficha

`GET /api/projects/{id}/files/{file_id}/export.versions.pdf|html?count=2|3&answers=true|false` (botón «Versiones A/B/C» en «Materiales de aula»). `services/versions.py` las calcula al descargar, sin IA y sin guardar nada: la A es la ficha tal como está y las demás cambian el orden de las actividades, de las opciones de tipo test, de las afirmaciones de verdadero o falso, de las frases con huecos y de las operaciones de cálculo. La misma ficha da siempre las mismas versiones. El documento lleva primero las hojas del alumnado y al final un solucionario por versión.

Un solucionario equivocado es peor que una ficha menos barajada: si la respuesta de una actividad no se puede reescribir con seguridad (dos respuestas correctas, «todas las anteriores», referencias a otra opción), esa actividad no cambia por dentro. Si las actividades dependen unas de otras, conservan su orden. Se rechazan (422) las fichas multinivel, las que tienen un solucionario que no coincide con las actividades y las que no dan para el número de versiones pedido.

## Calidad por etapa

`services/stages.py` reúne lo que cada etapa necesita de un material: Infantil, Primaria, ESO, Bachillerato, FP y Escuela
de Idiomas. Se añade a todas las peticiones de un encargo (primera versión, cambios por chat, DUA y secciones de una
situación de aprendizaje), junto con el curso, el área y unas reglas comunes: resolver cada ejercicio antes de escribirlo,
opciones incorrectas basadas en errores típicos, explicaciones que enseñan y sin LaTeX. Si el docente pide otra cosa, manda
el docente.

- **Idiomas:** la lengua que se aprende se busca en el curso y la materia (en la Escuela de Idiomas, también en el título y
  las instrucciones). Textos y ejercicios van en esa lengua; la consigna, en el idioma del encargo solo en niveles iniciales.
- **Infantil:** «Emparejar» y «Clasificar» muestran botones grandes en vez de desplegables, y la consigna se puede escuchar
  si el dispositivo tiene instalada una voz del idioma (no se envía texto a ningún servicio).
- **Explicaciones:** «Emparejar», «Clasificar» y «Ordenar» admiten `feedback` opcional en cada elemento. Se enseña después de
  contestar; en «Ordenar», solo al acertar toda la secuencia, porque puede contener la fecha.
- **Datos ilegibles:** `repair_strings` cierra las comillas que el modelo deja abiertas al final de una línea, y solo si así el
  archivo se puede leer. Una sección de situación que llega ilegible se pide otra vez antes de detener el documento.
- **Posición de la respuesta correcta:** si más de la mitad cae en el mismo lugar, `balance_answers` la reparte.
- **Currículo:** sin fuentes, una situación de aprendizaje no cita códigos ni decretos y avisa de que hay que contrastarla.
  Para citar el currículo oficial, súbelo como fuente.

### Segunda lectura

Con la IA incluida, cada material nuevo (plantilla, ficha o situación de aprendizaje completa) se relee antes de guardarse
(`services/ai/proofread.py`). La IA resuelve los ejercicios y devuelve sustituciones exactas, no una reescritura; EduCrea
aplica solo las que aparecen una vez y las descarta todas si el archivo de datos dejara de ser válido. El resumen de la
propuesta dice cuántas correcciones hubo. Si la revisión falla, se guarda la primera versión y esa llamada no gasta créditos.
Una respuesta que no se puede guardar (rutas no válidas o repetidas, demasiados archivos) se rechaza antes de cobrarla, y si
la segunda lectura se corta, el borrador queda como propuesta pendiente en el asistente. Lo mismo pasa si se cancela una
situación de aprendizaje: las secciones ya escritas, que ya han gastado créditos, se guardan como propuesta pendiente.
Las dos llamadas cuentan como una petición en los límites por persona, pero cada una consume sus créditos.
Al cancelar, la web busca esa propuesta, la abre en el asistente sin recargar y avisa de que volver a generar gasta otra vez.

Antes de redactar por secciones, EduCrea comprueba si hay espacio para crear `situacion.md`. Si el proyecto ya tiene
30 archivos y falta ese documento, la petición se rechaza sin reservar créditos ni llamar a la IA. Si el documento ya
existe, se puede actualizar incluso con los 30 archivos.

En una comparación sobre los mismos 20 materiales, los errores señalados por el revisor automático bajaron de 22 a 12. No
los elimina: el docente debe revisar el material antes de usarlo. No se releen las páginas HTML libres, los cambios por chat
ni la adaptación DUA.

### Batería de calidad

`scripts/quality/run.py ETIQUETA [casos]` genera los encargos ficticios de `cases.json` contra una instalación **local** y
`judge.py ETIQUETA` los puntúa con un modelo. Consume cuota. Son 53 casos: los que empiezan por `n-`, `h-` y `s-` se añadieron
después para comprobar que las reglas no solo servían para los primeros 20. Si ajustas algo, prueba también con casos nuevos. La nota sirve para comparar versiones, no para certificar un
material: varía entre ejecuciones y no ve problemas de uso. Hay que leer también los resultados.

## Guía para docentes (`/guia`)

Página pública enlazada desde el menú, la portada y «Mis proyectos». Los textos están en `apps/web/src/i18n/guide.ts`, con los idiomas uno al lado del otro; los nombres de botones se escriben como `{{clave}}` y salen de los textos de la interfaz, así que no se desfasan. Los bloques con `needs` solo aparecen si la instalación tiene esa función. Cada apartado tiene enlace propio (por ejemplo, `/guia#aules`).

Al cambiar la interfaz, regenera las capturas con `scripts/guide/screenshots.py` contra una instalación local con base de datos desechable. Al añadir una función para docentes, añádela también a la guía.
