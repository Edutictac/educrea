# Mejoras pendientes (lista de trabajo)

Lista acordada con el usuario el 2026-11-06 para ir implementando poco a poco. Marca cada punto al terminarlo, con la fecha y el commit. Lo que tiene impacto exterior (publicar para el alumnado, desplegar) necesita confirmación expresa antes de empezar.

## 1. Pequeñas (hechas el 2026-11-06)

- [x] El visor muestra «Pendiente de generar» en lugar del ejemplo de la plantilla («Sol», «Luna») mientras no se ha generado la primera versión.
- [x] El diff del visor en proyectos de plantilla compara `datos.js` (donde cambia el contenido) además de `index.html`.
- [x] Si el docente elige una IA concreta en el selector y está saturada, no se cambia sola: se le pregunta. El cambio automático queda para «IA automática».
- [x] Primera versión y adaptación DUA por streaming, con los mismos pasos reales y el mismo rescate de documentos que el asistente.
- [x] Duplicar un proyecto (para reutilizarlo con otro grupo o curso).

## 2. Exportación SCORM para Aules/Moodle (hecha el 2026-11-06; falta probarla en un curso real de Aules)

- [x] Paquete SCORM 1.2 de las plantillas interactivas: la puntuación de cuestionario, emparejar, ordenar y clasificar va al libro de calificaciones de Aules. Tarjetas y lectura informan de «completado».

## 3. Grandes, por orden de impacto

- [x] (2026-11-07; pendiente de commit) **Control de acceso a la beta y lista de espera:** permiso por cuenta, concesión/revocación desde el servidor, validación antes de consumir y formulario para solicitar participación sin obtener acceso automáticamente. Las cuentas nuevas de EduTicTac tampoco reciben invitación por defecto. BYOK y registro abiertos; cuota institucional e historial conservados. Pendientes la activación y las pruebas reales del piloto. Ver [roadmap.md](roadmap.md#beta-de-ia-educrea-por-invitación).
- [x] (2026-11-07) **Generación de imágenes BYOK con Gemini Nano Banana:** solo 1K, modelo más barato (Nano Banana 2 Lite), estimación y confirmación de coste, presupuesto mensual, clave temporal para invitados y previsualización antes de guardar en la biblioteca. Ver [image-models.md](image-models.md).
- [x] (2026-11-07) **Generación de vídeo BYOK con Gemini Omni Flash (prototipo):** clips de 4–6 s, 360p/720p, estimación por segundo, presupuesto, clave temporal para invitados, previsualización y biblioteca de vídeos. Pendiente incrustar en actividades/exportaciones. Ver [video-models.md](video-models.md).
- [ ] **Enlace o QR para el alumnado** (publicación en un origen separado, sin cuentas ni datos personales, con caducidad y despublicación). *Requiere autorización: es publicación.*
- [x] (2026-11-06) **Documentos largos sección a sección:** la situación de aprendizaje se genera y amplía por secciones (una llamada por sección, progreso «Sección 4 de 9», reintento solo de la sección que falla, «desarrolla solo la evaluación»).
- [x] (2026-12-25) **Batería de pruebas con IA real y calidad por etapa:** 53 encargos de Infantil a Bachillerato, FP y Escuela de Idiomas (`scripts/quality/`), con puntuación automática y lectura de una muestra por el asistente (falta la validación de docentes). Resultado: criterios propios por etapa y curso, textos en la lengua que se aprende, respuestas correctas repartidas, botones grandes en Infantil, reparación de JSON con fórmulas, límite de salida de 32000 y una segunda lectura que corrige errores antes de enseñar el material. Ver [templates.md](templates.md#calidad-por-etapa).
- [x] (2026-11-10) **Dominio `crea.edutictac.es`:** sustituye a `educrea.edutictac.es`, que ahora redirige con 301; vhost y certificado nuevos, Client ID y retorno de Authentik actualizados.
- [x] (2026-11-07) **Despliegue en `educrea.edutictac.es`:** VPS de producción, `/srv/educrea`, nginx del host y TLS con certbot; Dockerfile con Pandoc, TeX, poppler, Tesseract, Chromium y bubblewrap; SSO de Authentik (`educrea`); migración `0018`; health, portada y login comprobados.

## 4. Nuevas funciones

- [x] (2026-12-23) **Ficha imprimible corregida:** las tablas y los párrafos escritos bajo una actividad quedan dentro de su recuadro, el título sale del encargo, los huecos son cortos dentro de una frase, cada paso o línea de una actividad se mantiene en la suya, las líneas de guiones de la IA son renglones de respuesta y las casillas «[ ]» no se repiten, «Recuerda» se reparte entre páginas y los créditos siguen el idioma de la ficha.
- [x] (2026-12-23) **Mulberry e iNaturalist:** dos bancos libres más, sin clave. Las palabras con varios sentidos («terra») eligen el pictograma que coincide en valenciano y en castellano.
- [x] (2026-12-23) **Ilustrar este recurso, con pictogramas primero:** la IA propone ideas, EduCrea busca pictogramas de ARASAAC y permite combinarlos en tiras; generar una imagen con IA vuelve como última opción y gasta 5 créditos.
- [x] (2026-11-13) **Wikimedia Commons y The Met integrados:** tercer y cuarto bancos además de ARASAAC y Openverse; búsqueda por API en el servidor, filtro a licencias adecuadas, importación con atribución y selector de proveedor. The Met usa la búsqueda paginada `v1.1` y solo dominio público.
- [x] (2026-11-13) **Openverse integrado:** segundo banco de imágenes en el panel y en las sugerencias del encargo, con búsqueda por idioma, filtro a CC0/BY/BY-SA, importación con atribución visible y selector de proveedor. Pixabay queda pospuesto para más adelante.
- [x] (2026-11-13) **Imágenes en el encargo con sugerencias deterministas:** bloque plegable antes de generar con sugerencias de ARASAAC a partir del título, área, reto e instrucciones (sin coste de IA), búsqueda manual, biblioteca del proyecto, texto alternativo editable y contador. Nada se importa hasta que el docente lo acepta. Las situaciones por secciones reciben `available_images`.
- [x] (2026-11-13) **Generación de imagen y vídeo retirada de esta iteración:** desaparecen de la interfaz el generador de imágenes, las ilustraciones en lote, la herramienta de vídeo, las cuotas de medios y los límites de administración; las rutas de generación dejan de registrarse en la API. Se conservan servicios, proveedores, tablas y pruebas (marcadas como omitidas) para reactivarla más adelante. La nota del 10 % desaparece de la portada.
- [x] (2026-11-13) **Bancos de imágenes libres por API (ARASAAC):** búsqueda en castellano, valenciano/catalán e inglés, descarga en el servidor, importación a la biblioteca del proyecto con texto alternativo y atribución (Sergio Palao / ARASAAC / CC BY-NC-SA 4.0). Sin nuevos orígenes en la CSP y sin claves.
- [x] (2026-11-08) **Català i valencià separats:** `ca` i `va` se eligen y detectan por separado, con `lang="ca"`/`lang="ca-ES-valencia"`, plantillas, etiquetas y preferencia compartida de EduTicTac. Implementación local; pendiente de despliegue.
- [x] (2026-11-07) **Completar huecos:** banco de palabras o escritura libre, respuestas alternativas, explicaciones y puntuación SCORM; castellano y valenciano. Implementación local; pendiente de despliegue.
- [x] (2026-11-07) **Verdadero o falso:** afirmaciones con explicación obligatoria, reintento y puntuación SCORM; castellano y valenciano. Implementación local; pendiente de despliegue.
- [x] (2026-11-07) **Escuchar y responder:** biblioteca de audios MP3/WAV/Ogg, transcripción o descripción musical revisada, preguntas de comprensión, alternativa textual y puntuación SCORM. Implementación local; requiere migración `0019_project_audios` y despliegue.
- [x] (2026-11-07) **Sopa de letras y crucigrama:** vocabulario y pistas, colocación automática de todas las palabras, selección por letras/coordenadas o respuesta junto a la pista, ayudas accesibles, reintento y puntuación SCORM. Castellano, valenciano e inglés. Implementación local; sin migración nueva, pendiente de despliegue.
- [x] (2026-11-08; pendiente de commit y despliegue) **Batería de ejercicios:** una sola actividad con bloques de opción múltiple, verdadero/falso y completar huecos; el docente elige los tipos al crear, la IA rellena el conjunto y hay una única corrección y nota SCORM. Incluye el selector de plantillas agrupado por categorías (ejercicios rápidos, juegos, lectura y audio, documentos). Sin migración.
- [x] (2026-11-07; pendiente de commit y despliegue) **Puente con EduTicTac Prompt:** enlace «EduTicTac Prompt» en Más herramientas y botón «Usar en EduCrea» en la PWA. El encargo llega a `/projects?nuevo=1&desde=eduprompt` y se pega en Instrucciones con un clic; los campos de encargo admiten hasta 20.000 caracteres. Pensado para documentos (ficha, situación, proyecto libre).
- [x] (2026-11-08; implementación local) **Puente Prompt → EduCrea más preciso:** el enlace directo envía también el idioma y el nivel del formulario (`idioma`, `nivel`) y la landing los prerrellena. Las correspondencias se amplían (situación, infografía, cuestionario para opción múltiple/GIFT/QTI/H5P y batería para HTML-game) y, si una plantilla de Prompt no tiene equivalente directo, ya no cae en «ficha imprimible»: se propone un proyecto en blanco con el encargo y se invita a elegir otro tipo.
- [ ] Corrección de trabajos del alumnado con rúbrica (fase nueva; decidir antes la protección de datos: anonimizar, proveedores sin entrenamiento, la nota final siempre del docente).
- [ ] Biblioteca compartida entre docentes (nivel 2 de Commons): publicar una plantilla rellenada para que otros la dupliquen.

- [x] (2026-11-09; implementación local, pendiente de commit y despliegue) **Entrada directa al editor:** elegir un tipo de material abre su borrador sin el formulario intermedio de «Crear y abrir». Los datos se completan en el editor y la IA solo se inicia al solicitarla allí, con «Siguiente paso» debajo de «Guardar actividad». Se conserva el encargo del puente con Prompt y se bloquean clics repetidos durante la creación.

- [x] (2026-11-09) **Opciones del encargo plegadas:** «Material de partida» se abre bajo demanda, como «Ilustrar este recurso»; ambos paneles se sitúan justo debajo de las instrucciones del formulario docente. Las preferencias de accesibilidad también se muestran plegadas y los tres apartados llevan la indicación «opcional».

- [x] (2026-11-09) **Cuotas de medios visibles y vídeos configurables:** contador de imágenes semanales incluidas y vídeos diarios BYOK en el panel de consumo, actualización al generar y límites diarios de vídeo editables por persona e instalación en la administración. Requiere `0022_video_limits`.

## Otras notas de la revisión

- [x] (2026-12-26) **Accesibilidad de la interfaz docente:** teclado, foco, avisos y ampliación. Al añadir código: `services/keepFocus.ts` si una acción desactiva o quita el botón pulsado; los `role="status"` están siempre en la página y solo cambia su texto; cada página nueva necesita nombre en `services/pageTitle.ts`. Falta probarla con lectores de pantalla reales.
- La exportación PNG elimina los scripts: solo sirve para la infografía, no para las plantillas interactivas.

- [x] (2026-11-07; pendiente de commit) **Zona de administración de la beta:** rol por cuenta, admisión/revocación y envío SMTP de invitaciones con aceptación por correo SSO verificado. Configuración de remitente/SMTP necesaria para envíos reales; ver [beta-admin.md](beta-admin.md).
