// Teacher guide (/guia). Texts are written side by side so the languages cannot drift apart.
// Markup: {{key}} prints the interface label with that i18n key (a renamed button renames itself here too), {{=key}}
// inserts that interface text as a plain sentence and [text](/path) is a link. Blocks with `needs` only appear in installations whose interface has that label.
import { messages, type Locale } from './index'
import { l, type Text } from './guideUi'

const same = (text: string): Text => l(text, text, text)

export type Shot = 'crear' | 'encargo' | 'cambios' | 'descargar'
// Video tutorials on the EduTicTac PeerTube. There is no English recording: the Spanish one is offered instead.
export const VIDEO_HOST = 'https://videos.edutictac.es'
export const guideVideos = {
  empezar: { va: ['iwEu8kqySc4jhHmj4PCShJ', '2:55'], es: ['wTc2ijMAVukWFKVxyUeLRx', '2:45'] },
  ia: { va: ['hMu4YmptZJqsxZwNP3uWk7', '3:00'], es: ['1poSNjGBMbBq63EcjkXkQw', '2:37'] },
  revisar: { va: ['mMxa9VSPBHxLeVUy7Jhodu', '2:20'], es: ['bHYbj2XjgmbZof3dKpqaTh', '2:02'] },
  fichas: { va: ['4VJ5mPLjsM9GcTMLz92mNf', '2:38'], es: ['tURiVHuGUByB86mUrh5F7w', '2:24'] },
  aules: { va: ['2k8mZWdKNFgDBgQipbDPUb', '2:13'], es: ['eMwZ19qrMVk2KDcz214c7F', '1:50'] },
} as const
export type Video = keyof typeof guideVideos
type Block = { needs?: string } & (
  | { type: 'p' | 'tip' | 'warn'; text: Text }
  | { type: 'steps' | 'list'; items: (Text & { needs?: string })[] }
  | { type: 'table'; head: Text[]; rows: Text[][] }
  | { type: 'shot'; name: Shot; alt: Text }
  | { type: 'video'; name: Video }
  | { type: 'qa'; items: { q: Text; a: Text }[] })
type Section = { id: string; icon: string; needs?: string; title: Text; blocks: Block[] }

const sections: Section[] = [
  { id: 'empezar', icon: 'star', title: l('Tu primer material en cinco pasos', 'El teu primer material en cinc passos', 'Your first material in five steps'), blocks: [
    { type: 'video', name: 'empezar' },
    { type: 'steps', items: [
      l('Abre [{{projects}}](/projects) y pulsa {{newProject}}. Si es el primero, verás directamente las opciones.',
        'Obri [{{projects}}](/projects) i prem {{newProject}}. Si és el primer, veuràs directament les opcions.',
        'Open [{{projects}}](/projects) and press {{newProject}}. If it is your first one, you will see the options straight away.'),
      l('Elige qué quieres crear: un cuestionario, una ficha, una sopa de letras… Se abre el editor con una plantilla.',
        'Tria què vols crear: un qüestionari, una fitxa, una sopa de lletres… S’obri l’editor amb una plantilla.',
        'Choose what to create: a quiz, a worksheet, a word search… The editor opens with a template.'),
      l('En {{tabBrief}}, escribe el título, el idioma, el nivel y las instrucciones, y pulsa {{saveActivity}}.',
        'En {{tabBrief}}, escriu el títol, l’idioma, el nivell i les instruccions, i prem {{saveActivity}}.',
        'In {{tabBrief}}, fill in the title, language, level and instructions, then press {{saveActivity}}.'),
      l('Pulsa {{generateFirstVersion}} (en las fichas, {{generateWorksheet}}). {{=waitUnknown}}',
        'Prem {{generateFirstVersion}} (en les fitxes, {{generateWorksheet}}). {{=waitUnknown}}',
        'Press {{generateFirstVersion}} (for worksheets, {{generateWorksheet}}). {{=waitUnknown}}'),
      l('Revisa el resultado en {{viewer}} y llévatelo desde {{tabExport}}.',
        'Revisa el resultat en {{viewer}} i emporta-te’l des de {{tabExport}}.',
        'Check the result in {{viewer}} and take it with you from {{tabExport}}.'),
    ] },
    { type: 'shot', name: 'crear', alt: l('Pantalla «¿Qué quieres crear?» con las plantillas agrupadas por tipo.', 'Pantalla «Què vols crear?» amb les plantilles agrupades per tipus.', '“What do you want to create?” screen with templates grouped by type.') },
    { type: 'tip', text: l('¿Quieres probar sin gastar IA? Crea una ficha de cálculo: las operaciones y las soluciones las calcula EduCrea.',
      'Vols provar sense gastar IA? Crea una fitxa de càlcul: les operacions i les solucions les calcula EduCrea.',
      'Want to try it without using AI? Create a calculation worksheet: EduCrea works out the operations and answers itself.') },
  ] },
  { id: 'ia', icon: 'key', title: l('La cuenta y la IA', 'El compte i la IA', 'Your account and the AI'), blocks: [
    { type: 'video', name: 'ia' },
    { type: 'p', text: l('Puedes explorar sin cuenta, pero esos proyectos se guardan por un tiempo limitado en este navegador. Para conservarlos, entra con tu cuenta EduTicTac, que es gratuita.',
      'Pots explorar sense compte, però eixos projectes es guarden per un temps limitat en este navegador. Per a conservar-los, entra amb el teu compte EduTicTac, que és gratuït.',
      'You can explore without an account, but those projects are kept in this browser for a limited time. To keep them, sign in with your free EduTicTac account.') },
    { type: 'p', text: l('Para generar contenido hace falta una IA. Hay dos opciones:', 'Per a generar contingut cal una IA. Hi ha dos opcions:', 'Generating content needs an AI. There are two options:') },
    { type: 'list', items: [
      l('{{includedTitle}}: incluida para las cuentas admitidas en la beta. Tiene una cuota semanal que ves en el propio editor. Puedes [solicitar acceso](/beta).',
        '{{includedTitle}}: inclosa per als comptes admesos en la beta. Té una quota setmanal que veus en el mateix editor. Pots [sol·licitar accés](/beta).',
        '{{includedTitle}}: included for accounts admitted to the beta. It has a weekly quota shown in the editor. You can [request access](/beta).'),
      l('Tu propia clave de un proveedor de IA: varios tienen un nivel gratuito. En [{{myProviders}}](/ai/providers) tienes una guía de tres pasos para configurarla.',
        'La teua pròpia clau d’un proveïdor d’IA: uns quants tenen un nivell gratuït. En [{{myProviders}}](/ai/providers) tens una guia de tres passos per a configurar-la.',
        'Your own key from an AI provider: several have a free tier. [{{myProviders}}](/ai/providers) has a three-step guide to set it up.'),
    ] },
    { type: 'tip', text: l('En la parte superior del editor eliges qué IA se usa. Con {{aiAutomatic}}, si una está saturada, EduCrea prueba otra de las que tengas configuradas.',
      'En la part superior de l’editor tries quina IA s’usa. Amb {{aiAutomatic}}, si una està saturada, EduCrea en prova una altra de les que tingues configurades.',
      'Choose which AI is used at the top of the editor. With {{aiAutomatic}}, if one is busy EduCrea tries another one you have set up.') },
  ] },
  { id: 'tipos', icon: 'shapes', title: l('Qué tipo de material elegir', 'Quin tipus de material triar', 'Which type of material to choose'), blocks: [
    { type: 'table', head: [l('Quiero…', 'Vull…', 'I want to…'), l('Elige', 'Tria', 'Choose'), l('Te lo llevas en', 'Te l’emportes en', 'You take it as')], rows: [
      [l('Comprobar qué han aprendido', 'Comprovar què han aprés', 'Check what they have learned'),
        l('Cuestionario, verdadero o falso, completar huecos o batería de ejercicios', 'Qüestionari, vertader o fals, omplir buits o bateria d’exercicis', 'Quiz, true or false, fill in the gaps or exercise set'),
        l('SCORM con nota, ZIP o ficha en papel', 'SCORM amb nota, ZIP o fitxa en paper', 'SCORM with a mark, ZIP or paper worksheet')],
      [l('Repasar vocabulario', 'Repassar vocabulari', 'Practise vocabulary'),
        l('Tarjetas de repaso, emparejar, sopa de letras o crucigrama', 'Targetes de repàs, aparellar, sopa de lletres o mots encreuats', 'Revision cards, matching, word search or crossword'),
        l('SCORM, ZIP y, según el tipo, tarjetas para recortar o ficha', 'SCORM, ZIP i, segons el tipus, targetes per a retallar o fitxa', 'SCORM, ZIP and, depending on the type, cards to cut out or a worksheet')],
      [l('Ordenar o clasificar ideas', 'Ordenar o classificar idees', 'Order or classify ideas'),
        l('Ordenar una secuencia o clasificar', 'Ordenar una seqüència o classificar', 'Order a sequence or classify'),
        l('SCORM con nota, ZIP o ficha', 'SCORM amb nota, ZIP o fitxa', 'SCORM with a mark, ZIP or worksheet')],
      [l('Trabajar la comprensión', 'Treballar la comprensió', 'Work on comprehension'),
        l('Lectura por partes o escuchar y responder; en papel, {{readingWorksheet}}', 'Lectura per parts o escoltar i respondre; en paper, {{readingWorksheet}}', 'Reading in parts or listen and answer; on paper, {{readingWorksheet}}'),
        l('SCORM, ZIP o ficha', 'SCORM, ZIP o fitxa', 'SCORM, ZIP or worksheet')],
      [l('Repartir trabajo en papel', 'Repartir faena en paper', 'Hand out work on paper'),
        l('Ficha imprimible o ficha de cálculo', 'Fitxa imprimible o fitxa de càlcul', 'Printable worksheet or calculation worksheet'),
        l('PDF, Word o HTML', 'PDF, Word o HTML', 'PDF, Word or HTML')],
      [l('Explicar con apoyo visual', 'Explicar amb suport visual', 'Explain with visual support'), l('Infografía', 'Infografia', 'Infographic'),
        l('ZIP, o PNG desde el modo avanzado', 'ZIP, o PNG des del mode avançat', 'ZIP, or PNG from advanced mode')],
      [l('Planificar', 'Planificar', 'Plan'), l('Situación de aprendizaje', 'Situació d’aprenentatge', 'Learning situation'), l('PDF, Word o HTML', 'PDF, Word o HTML', 'PDF, Word or HTML')],
    ] },
  ] },
  { id: 'encargo', icon: 'pencil', title: l('Escribir un buen encargo', 'Escriure un bon encàrrec', 'Writing a good brief'), blocks: [
    { type: 'p', text: l('La IA solo sabe lo que tú le cuentas. En {{instructions}}, di qué deben aprender, cuántos elementos quieres, qué vocabulario entra y qué dificultad buscas.',
      'La IA només sap el que tu li contes. En {{instructions}}, digues què han d’aprendre, quants elements vols, quin vocabulari entra i quina dificultat busques.',
      'The AI only knows what you tell it. In {{instructions}}, say what students should learn, how many items you want, which vocabulary to include and how hard it should be.') },
    { type: 'list', items: [
      l('Poco útil: «Un cuestionario del agua».', 'Poc útil: «Un qüestionari de l’aigua».', 'Not very useful: “A quiz about water”.'),
      l('Mucho mejor: «Ocho preguntas sobre el ciclo del agua para 4.º de Primaria. Frases cortas. Incluye evaporación, condensación y precipitación. Tres opciones por pregunta y una explicación después de cada respuesta».',
        'Molt millor: «Huit preguntes sobre el cicle de l’aigua per a 4t de Primària. Frases curtes. Inclou evaporació, condensació i precipitació. Tres opcions per pregunta i una explicació després de cada resposta».',
        'Much better: “Eight questions about the water cycle for Year 4. Short sentences. Include evaporation, condensation and precipitation. Three options per question and an explanation after each answer.”'),
    ] },
    { type: 'shot', name: 'encargo', alt: l('Editor de una ficha: el encargo a la izquierda y la vista previa a la derecha.', 'Editor d’una fitxa: l’encàrrec a l’esquerra i la vista prèvia a la dreta.', 'Worksheet editor: the brief on the left and the preview on the right.') },
    { type: 'list', items: [
      l('{{startingMaterial}}: sube tus apuntes o el tema del libro y la IA trabajará a partir de ese documento.',
        '{{startingMaterial}}: puja els teus apunts o el tema del llibre i la IA treballarà a partir d’eixe document.',
        '{{startingMaterial}}: upload your notes or a textbook unit and the AI will work from that document.'),
      l('{{accessibility}}: texto grande, contraste alto y letra de la ficha impresa.', '{{accessibility}}: text gran, contrast alt i lletra de la fitxa impresa.', '{{accessibility}}: large text, high contrast and the font of the printed worksheet.'),
      l('{{promptBridgeTitle}}: si prefieres preparar el encargo con plantillas, ábrelo desde {{moreTools}} y tráelo aquí.',
        '{{promptBridgeTitle}}: si preferixes preparar l’encàrrec amb plantilles, obri’l des de {{moreTools}} i porta’l ací.',
        '{{promptBridgeTitle}}: if you would rather build the brief from templates, open it from {{moreTools}} and bring it here.'),
    ] },
  ] },
  { id: 'revisar', icon: 'refresh-cw', title: l('Revisar, cambiar y deshacer', 'Revisar, canviar i desfer', 'Review, change and undo'), blocks: [
    { type: 'video', name: 'revisar' },
    { type: 'p', text: l('La IA se equivoca. Antes de llevar nada al aula, haz tú la actividad entera y comprueba los datos, las soluciones y el nivel.',
      'La IA s’equivoca. Abans de portar res a l’aula, fes tu l’activitat sencera i comprova les dades, les solucions i el nivell.',
      'AI makes mistakes. Before taking anything to class, do the whole activity yourself and check the facts, the answers and the level.') },
    { type: 'steps', items: [
      l('Abre {{tabAssistant}} y pide el cambio con tus palabras: «cambia la pregunta 3 por una más fácil» o «añade dos ejemplos».',
        'Obri {{tabAssistant}} i demana el canvi amb les teues paraules: «canvia la pregunta 3 per una més fàcil» o «afig dos exemples».',
        'Open {{tabAssistant}} and ask in your own words: “replace question 3 with an easier one” or “add two examples”.'),
      l('El cambio se aplica solo. Con {{viewerDiff}}, encima de la vista previa, ves qué ha cambiado.',
        'El canvi s’aplica automàticament. Amb {{viewerDiff}}, damunt de la vista prèvia, veus què ha canviat.',
        'The change is applied automatically. {{viewerDiff}}, above the preview, shows what is different.'),
      l('¿No te convence? Pulsa {{restore}}. También puedes recuperar cualquier versión anterior en {{moreTools}} → {{history}}.',
        'No et convenç? Prem {{restore}}. També pots recuperar qualsevol versió anterior en {{moreTools}} → {{history}}.',
        'Not happy with it? Press {{restore}}. You can also recover any earlier version in {{moreTools}} → {{history}}.'),
    ] },
    { type: 'shot', name: 'cambios', alt: l('Pestaña para pedir cambios a la IA, con el cuadro donde se escribe la petición.', 'Pestanya per a demanar canvis a la IA, amb el quadre on s’escriu la petició.', 'Tab for asking the AI for changes, with the box where you write your request.') },
    { type: 'p', text: l('En una situación de aprendizaje, {{developSections}} amplía solo las secciones que marques, sin tocar las demás.',
      'En una situació d’aprenentatge, {{developSections}} amplia només les seccions que marques, sense tocar les altres.',
      'In a learning situation, {{developSections}} expands only the sections you tick and leaves the rest alone.') },
  ] },
  { id: 'proyectos', icon: 'folder', title: l('Encontrar y ordenar tus proyectos', 'Trobar i ordenar els teus projectes', 'Finding and organising your projects'), blocks: [
    { type: 'list', items: [
      l('En [{{projects}}](/projects) puedes buscar por nombre y filtrar por {{filterKind}}, {{filterDate}} y {{tags}}.',
        'En [{{projects}}](/projects) pots buscar per nom i filtrar per {{filterKind}}, {{filterDate}} i {{tags}}.',
        'In [{{projects}}](/projects) you can search by name and filter by {{filterKind}}, {{filterDate}} and {{tags}}.'),
      l('El lápiz de cada tarjeta, {{editProject}}, sirve para renombrar el proyecto y ponerle etiquetas, por ejemplo «4.º» o «Repaso».',
        'El llapis de cada targeta, {{editProject}}, servix per a canviar el nom del projecte i posar-li etiquetes, per exemple «4t» o «Repàs».',
        'The pencil on each card, {{editProject}}, renames the project and tags it, for example “Year 4” or “Revision”.'),
      l('{{duplicateProject}} crea una copia para otro grupo sin tocar el original.',
        '{{duplicateProject}} crea una còpia per a un altre grup sense tocar l’original.',
        '{{duplicateProject}} makes a copy for another class and leaves the original alone.'),
    ] },
  ] },
  { id: 'fichas', icon: 'file-text', title: l('Fichas para imprimir', 'Fitxes per a imprimir', 'Printable worksheets'), blocks: [
    { type: 'video', name: 'fichas' },
    { type: 'list', items: [
      l('{{exerciseTypes}} y {{exerciseCount}}: márcalos en el encargo o déjalo en manos de la IA.', '{{exerciseTypes}} i {{exerciseCount}}: marca’ls en l’encàrrec o deixa-ho en mans de la IA.', '{{exerciseTypes}} and {{exerciseCount}}: set them in the brief or leave it to the AI.'),
      l('{{answerKey}}: sale en una página aparte. {{studentPdf}} descarga la ficha sin las soluciones.', '{{answerKey}}: ix en una pàgina a part. {{studentPdf}} descarrega la fitxa sense les solucions.', '{{answerKey}}: printed on a separate page. {{studentPdf}} downloads the worksheet without the answers.'),
      l('{{multilevel}}: el mismo contenido con tres grados de dificultad, cada uno en su hoja.', '{{multilevel}}: el mateix contingut amb tres graus de dificultat, cada un en el seu full.', '{{multilevel}}: the same content at three levels of difficulty, each on its own sheet.'),
      l('{{versionsPdf}}: tres versiones con otro orden y un solucionario para cada una, ideales para un examen. Funcionan mejor con preguntas tipo test, verdadero o falso y huecos. No gasta IA.',
        '{{versionsPdf}}: tres versions amb un altre ordre i un solucionari per a cada una, ideals per a un examen. Funcionen millor amb preguntes tipus test, vertader o fals i buits. No gasta IA.',
        '{{versionsPdf}}: three versions in a different order, each with its answer key, ideal for a test. They work best with multiple choice, true or false and gaps. Uses no AI.'),
      l('{{readingWorksheet}}: la IA escribe un texto, o usa el que pegues, y preguntas literales, inferenciales y críticas. Si falta algún tipo de pregunta, te avisa antes de guardar la ficha.',
        '{{readingWorksheet}}: la IA escriu un text, o usa el que apegues, i preguntes literals, inferencials i crítiques. Si falta algun tipus de pregunta, t’avisa abans de guardar la fitxa.',
        '{{readingWorksheet}}: the AI writes a text, or uses the one you paste, and literal, inferential and critical questions. If a type of question is missing, it tells you before saving the worksheet.'),
      l('Ficha de cálculo: en {{calcFormat}} puedes elegir en columna, con espacio para operar. También hay sumas y restas con o sin llevadas, multiplicaciones por una o dos cifras y divisiones con resto.',
        'Fitxa de càlcul: en {{calcFormat}} pots triar en columna, amb espai per a operar. També hi ha sumes i restes amb portades o sense, multiplicacions per una o dos xifres i divisions amb residu.',
        'Calculation worksheet: under {{calcFormat}} you can choose column format, with room to work. There are also additions and subtractions with or without carrying, multiplications by one or two digits, and divisions with a remainder.'),
      l('{{printFont}}: normal, escolar ligada o para dislexia. Está en {{accessibility}}.', '{{printFont}}: normal, escolar lligada o per a dislèxia. Està en {{accessibility}}.', '{{printFont}}: normal, joined school handwriting or for dyslexia. Find it in {{accessibility}}.'),
    ] },
    { type: 'p', text: l('¿Ya tienes una actividad interactiva? En {{tabExport}}, {{convertFicha}} crea su versión en papel sin gastar IA, también de la sopa de letras y del crucigrama.',
      'Ja tens una activitat interactiva? En {{tabExport}}, {{convertFicha}} en crea la versió en paper sense gastar IA, també de la sopa de lletres i dels mots encreuats.',
      'Already have an interactive activity? In {{tabExport}}, {{convertFicha}} creates its paper version without using AI, word searches and crosswords included.') },
    { type: 'p', text: l('Las tarjetas de repaso también se descargan como {{cardsTitle}}, con anverso y reverso, listas para plastificar.',
      'Les targetes de repàs també es descarreguen com a {{cardsTitle}}, amb anvers i revers, a punt per a plastificar.',
      'Revision cards can also be downloaded as {{cardsTitle}}, with front and back, ready to laminate.') },
    { type: 'p', text: l('Con esas tarjetas, o con las parejas de una actividad de emparejar, {{gamesTitle}} prepara un memory, un dominó o cartones de bingo, todos distintos, para recortar. El memory necesita cuatro parejas; el dominó y el bingo, seis. Cuantas más haya, mejor.',
      'Amb eixes targetes, o amb les parelles d’una activitat d’aparellar, {{gamesTitle}} prepara un memory, un dòmino o cartons de bingo, tots diferents, per a retallar. El memory necessita quatre parelles; el dòmino i el bingo, sis. Com més n’hi haja, millor.',
      'With those cards, or with the pairs of a matching activity, {{gamesTitle}} prepares a memory game, dominoes or bingo cards, all different, to cut out. Memory needs four pairs; dominoes and bingo, six. The more, the better.') },
  ] },
  { id: 'imagenes', icon: 'image', title: l('Imágenes y sonidos', 'Imatges i sons', 'Images and sounds'), blocks: [
    { type: 'steps', items: [
      l('Genera primero el contenido y abre {{illustrateTitle}}, en {{tabBrief}}.', 'Genera primer el contingut i obri {{illustrateTitle}}, en {{tabBrief}}.', 'Generate the content first, then open {{illustrateTitle}} in {{tabBrief}}.'),
      l('Pulsa {{illustrateIdeas}}: la IA sugiere qué ilustrar y te ofrece pictogramas de ARASAAC.', 'Prem {{illustrateIdeas}}: la IA suggerix què il·lustrar i t’oferix pictogrames d’ARASAAC.', 'Press {{illustrateIdeas}}: the AI suggests what to illustrate and offers ARASAAC pictograms.'),
      l('Elige hasta cuatro por ilustración y pulsa {{illustratePlace}}.', 'Tria’n fins a quatre per il·lustració i prem {{illustratePlace}}.', 'Choose up to four per illustration and press {{illustratePlace}}.'),
    ] },
    { type: 'p', text: l('Para usar tus propias imágenes o audios, ve a {{moreTools}} → {{projectImages}} o {{projectAudio}}. Escribe siempre el texto alternativo o la transcripción: ayuda al alumnado que no puede ver u oír el material, y también a la IA.',
      'Per a usar les teues pròpies imatges o àudios, ves a {{moreTools}} → {{projectImages}} o {{projectAudio}}. Escriu sempre el text alternatiu o la transcripció: ajuda l’alumnat que no pot veure o sentir el material, i també la IA.',
      'To use your own images or audio, go to {{moreTools}} → {{projectImages}} or {{projectAudio}}. Always write the alternative text or transcript: it helps students who cannot see or hear the material, and the AI too.') },
    { type: 'p', needs: 'rebostTitle', text: l('En {{rebostTitle}} buscas a la vez en el catálogo de EduTicTac y en bancos libres de pictogramas, fotos, iconos y sonidos.',
      'En {{rebostTitle}} busques alhora en el catàleg d’EduTicTac i en bancs lliures de pictogrames, fotos, icones i sons.',
      '{{rebostTitle}} searches the EduTicTac catalogue and free banks of pictograms, photos, icons and sounds all at once.') },
    { type: 'warn', text: l('Generar una imagen con IA gasta mucha más cuota que un texto. Prueba antes con los pictogramas y los bancos libres. EduCrea añade los créditos, pero algunas licencias, como la de ARASAAC, no permiten el uso comercial.',
      'Generar una imatge amb IA gasta molta més quota que un text. Prova abans amb els pictogrames i els bancs lliures. EduCrea afig els crèdits, però algunes llicències, com la d’ARASAAC, no permeten l’ús comercial.',
      'Generating an image with AI uses far more quota than text. Try pictograms and free banks first. EduCrea adds the credits, but some licences, such as ARASAAC’s, do not allow commercial use.') },
  ] },
  { id: 'dua', icon: 'heart', title: l('Adaptar a tu grupo (DUA)', 'Adaptar al teu grup (DUA)', 'Adapting to your class (UDL)'), blocks: [
    { type: 'steps', items: [
      l('Abre {{moreTools}} → {{duaTitle}} y elige el material.', 'Obri {{moreTools}} → {{duaTitle}} i tria el material.', 'Open {{moreTools}} → {{duaTitle}} and choose the material.'),
      l('Describe las necesidades del grupo sin nombres: «hay alumnado que todavía no lee con fluidez».', 'Descriu les necessitats del grup sense noms: «hi ha alumnat que encara no llig amb fluïdesa».', 'Describe the needs of the group without names: “some students do not read fluently yet”.'),
      l('Pulsa {{duaAdapt}} y revisa las barreras detectadas y las medidas aplicadas. El objetivo de aprendizaje no cambia.', 'Prem {{duaAdapt}} i revisa les barreres detectades i les mesures aplicades. L’objectiu d’aprenentatge no canvia.', 'Press {{duaAdapt}} and review the barriers found and the measures applied. The learning goal does not change.'),
    ] },
    { type: 'tip', text: l('Duplica antes el proyecto desde {{moreTools}} → {{projectSettings}} y tendrás la versión original y la adaptada.', 'Duplica abans el projecte des de {{moreTools}} → {{projectSettings}} i tindràs la versió original i l’adaptada.', 'Duplicate the project first from {{moreTools}} → {{projectSettings}} and you will have both the original and the adapted version.') },
  ] },
  { id: 'fuentes', icon: 'library', title: l('Trabajar con el currículo u otros documentos', 'Treballar amb el currículum o altres documents', 'Working with the curriculum or other documents'), blocks: [
    { type: 'steps', items: [
      l('En {{moreTools}} → {{sources}}, sube un documento o pega el enlace de uno público.', 'En {{moreTools}} → {{sources}}, puja un document o apega l’enllaç d’un de públic.', 'In {{moreTools}} → {{sources}}, upload a document or paste the link to a public one.'),
      l('En {{tabAssistant}}, marca la fuente en {{onlySources}} y haz tu petición.', 'En {{tabAssistant}}, marca la font en {{onlySources}} i fes la teua petició.', 'In {{tabAssistant}}, tick the source under {{onlySources}} and make your request.'),
      l('Revisa las citas. EduCrea comprueba que el fragmento citado existe, pero eres tú quien decide si es adecuado.', 'Revisa les cites. EduCrea comprova que el fragment citat existix, però eres tu qui decidix si és adequat.', 'Check the citations. EduCrea verifies that the quoted passage exists, but you decide whether it is suitable.'),
    ] },
  ] },
  { id: 'aules', icon: 'graduation-cap', title: l('Descargar y llevar a Aules', 'Descarregar i portar a Aules', 'Downloading and taking it to Aules'), blocks: [
    { type: 'video', name: 'aules' },
    { type: 'shot', name: 'descargar', alt: l('Pestaña de descargas de una ficha, con los botones de PDF, PDF del alumnado, versiones, DOCX y HTML.', 'Pestanya de descàrregues d’una fitxa, amb els botons de PDF, PDF de l’alumnat, versions, DOCX i HTML.', 'Download tab of a worksheet, with the PDF, student PDF, versions, DOCX and HTML buttons.') },
    { type: 'p', text: l('Las fichas y las situaciones de aprendizaje están en {{classMaterials}}, dentro de {{tabExport}}. Para que una actividad interactiva se haga en Aules y guarde el resultado:',
      'Les fitxes i les situacions d’aprenentatge estan en {{classMaterials}}, dins de {{tabExport}}. Perquè una activitat interactiva es faça en Aules i guarde el resultat:',
      'Worksheets and learning situations are in {{classMaterials}}, inside {{tabExport}}. To run an interactive activity in Aules and record the result:') },
    { type: 'steps', items: [
      l('Pulsa {{scormDownload}}. No descomprimas el archivo.', 'Prem {{scormDownload}}. No descomprimisques el fitxer.', 'Press {{scormDownload}}. Do not unzip the file.'),
      same('{{=scormStep1}}'), same('{{=scormStep2}}'),
      same('{{=scormStep3}}'), same('{{=scormStep4}}'),
    ] },
    { type: 'p', text: l('{{exportZip}} descarga la actividad completa para usarla sin conexión: descomprime el archivo y abre «index.html».',
      '{{exportZip}} descarrega l’activitat completa per a usar-la sense connexió: descomprimix el fitxer i obri «index.html».',
      '{{exportZip}} downloads the whole activity for offline use: unzip it and open “index.html”.') },
  ] },
  { id: 'banco', icon: 'globe', needs: 'bancTitle', title: l('Compartir con un enlace o un QR', 'Compartir amb un enllaç o un QR', 'Sharing with a link or QR code'), blocks: [
    { type: 'steps', items: [
      l('En {{tabExport}}, busca {{bancTitle}}.', 'En {{tabExport}}, busca {{bancTitle}}.', 'In {{tabExport}}, find {{bancTitle}}.'),
      l('Completa los datos a mano o con {{bancAiFill}}. En {{bancAuthor}} puedes poner un seudónimo.', 'Completa les dades a mà o amb {{bancAiFill}}. En {{bancAuthor}} pots posar un pseudònim.', 'Fill in the details yourself or with {{bancAiFill}}. You can use a pseudonym in {{bancAuthor}}.'),
      l('Pulsa {{bancPublish}} y comparte el enlace o el código QR.', 'Prem {{bancPublish}} i compartix l’enllaç o el codi QR.', 'Press {{bancPublish}} and share the link or QR code.'),
    ] },
    { type: 'warn', text: l('Se publica al instante y cualquiera puede verlo y descargarlo, también el solucionario si lo tiene. No publiques así un examen. Puedes quitarlo con {{bancWithdraw}}.',
      'Es publica a l’instant i qualsevol pot veure-ho i descarregar-ho, també el solucionari si en té. No publiques així un examen. Pots llevar-ho amb {{bancWithdraw}}.',
      'It is published instantly and anyone can view and download it, including the answer key if there is one. Do not publish a test this way. You can remove it with {{bancWithdraw}}.') },
  ] },
  { id: 'datos', icon: 'lightbulb', title: l('Datos personales y buen uso', 'Dades personals i bon ús', 'Personal data and good practice'), blocks: [
    { type: 'list', items: [
      l('No escribas nombres, notas, diagnósticos ni otros datos del alumnado en los encargos, y no subas documentos que los contengan: el contenido se envía al proveedor de IA.',
        'No escrigues noms, notes, diagnòstics ni altres dades de l’alumnat en els encàrrecs, i no puges documents que en continguen: el contingut s’envia al proveïdor d’IA.',
        'Do not write names, marks, diagnoses or other student data in briefs, and do not upload documents that contain them: the content is sent to the AI provider.'),
      l('Sube solo documentos, imágenes y audios que tengas derecho a usar.', 'Puja només documents, imatges i àudios que tingues dret a usar.', 'Only upload documents, images and audio you have the right to use.'),
      l('Prueba la actividad en el móvil o la tableta si el alumnado la hará ahí: la vista previa permite cambiar de tamaño.', 'Prova l’activitat en el mòbil o la tauleta si l’alumnat la farà ahí: la vista prèvia permet canviar de mida.', 'Try the activity at phone or tablet size if students will use one: the preview lets you switch.'),
    ] },
  ] },
  { id: 'problemas', icon: 'circle-help', title: l('Si algo no funciona', 'Si alguna cosa no funciona', 'If something does not work'), blocks: [
    { type: 'qa', items: [
      { q: l('No puedo pulsar el botón de generar, o no aparece', 'No puc prémer el botó de generar, o no apareix', 'The generate button is missing or does nothing'),
        a: l('Guarda antes el encargo con {{saveActivity}}. Si te pide un proveedor, configura una IA en [{{myProviders}}](/ai/providers).', 'Guarda abans l’encàrrec amb {{saveActivity}}. Si et demana un proveïdor, configura una IA en [{{myProviders}}](/ai/providers).', 'Save the brief first with {{saveActivity}}. If it asks for a provider, set up an AI in [{{myProviders}}](/ai/providers).') },
      { q: l('La IA está saturada o he agotado la cuota', 'La IA està saturada o he esgotat la quota', 'The AI is busy or I have run out of quota'),
        a: l('Espera un poco o elige otra IA en la parte superior del editor. La fecha en que se renueva tu cuota aparece en el recuadro {{includedTitle}}.', 'Espera un poc o tria una altra IA en la part superior de l’editor. La data en què es renova la teua quota apareix en el requadre {{includedTitle}}.', 'Wait a little or choose another AI at the top of the editor. The date your quota renews is shown in the {{includedTitle}} box.') },
      { q: l('Dice que la propuesta necesita revisión', 'Diu que la proposta necessita revisió', 'It says the proposal needs review'),
        a: l('Falta algo o no encaja con la plantilla. Lee el aviso y pulsa {{regenerateFirstVersion}}. {{applyAnyway}} solo te conviene si vas a corregirlo tú.', 'Falta alguna cosa o no encaixa amb la plantilla. Llig l’avís i prem {{regenerateFirstVersion}}. {{applyAnyway}} només et convé si ho corregiràs tu.', 'Something is missing or does not fit the template. Read the notice and press {{regenerateFirstVersion}}. Use {{applyAnyway}} only if you will fix it yourself.') },
      { q: l('No me deja sacar las versiones A/B/C', 'No em deixa traure les versions A/B/C', 'I cannot get the A/B/C versions'),
        a: l('La ficha tiene pocas preguntas que cambiar de orden, ya es multinivel o el solucionario no coincide con las actividades. Añade ejercicios tipo test o de huecos y vuelve a probar.', 'La fitxa té poques preguntes que canviar d’ordre, ja és multinivell o el solucionari no coincidix amb les activitats. Afig exercicis tipus test o de buits i torna a provar.', 'The worksheet has too few questions to reorder, is already multilevel, or its answer key does not match the activities. Add multiple choice or gap exercises and try again.') },
      { q: l('He perdido un cambio', 'He perdut un canvi', 'I have lost a change'),
        a: l('Mira en {{moreTools}} → {{history}}: puedes recuperar las versiones guardadas de cada archivo. Un proyecto eliminado, en cambio, no se puede recuperar.', 'Mira en {{moreTools}} → {{history}}: pots recuperar les versions guardades de cada fitxer. Un projecte eliminat, en canvi, no es pot recuperar.', 'Look in {{moreTools}} → {{history}}: you can recover the saved versions of each file. A deleted project, however, cannot be recovered.') },
      { q: l('¿Para qué sirve el modo avanzado?', 'Per a què servix el mode avançat?', 'What is advanced mode for?'),
        a: l('Para editar directamente los archivos (HTML, CSS, JavaScript y Markdown) y exportar una infografía a PNG. Para el uso diario no lo necesitas.', 'Per a editar directament els fitxers (HTML, CSS, JavaScript i Markdown) i exportar una infografia a PNG. Per a l’ús diari no el necessites.', 'For editing files directly (HTML, CSS, JavaScript and Markdown) and exporting an infographic to PNG. You do not need it for everyday use.') },
    ] },
  ] },
]

const has = (key?: string) => !key || key in messages.es
export const guideSections = sections.filter(section => has(section.needs)).map(section => ({ ...section,
  blocks: section.blocks.filter(block => has(block.needs)) }))

// Catalan uses the Valencian screenshots.
export const shotUrl = (name: Shot, language: Locale) => `/guide-shots/${name}-${language === 'ca' ? 'va' : language}.webp`

// Nothing is requested from the video server until the teacher presses play.
export const videoFor = (name: Video, language: Locale) => {
  const [id, length] = guideVideos[name][language === 'va' || language === 'ca' ? 'va' : 'es']
  return { length, page: `${VIDEO_HOST}/w/${id}`, embed: `${VIDEO_HOST}/videos/embed/${id}?autoplay=1&p2p=0&warningTitle=0` }
}

export type Piece = { kind: 'text' | 'label'; text: string; to?: string }
/** Splits a guide text into plain text, interface labels and links. Nothing is ever inserted as HTML. */
export function guidePieces(source: string, language: Locale): Piece[] {
  const labels = messages[language] as Record<string, string>
  const plain = (value: string, to?: string): Piece[] => value.split(/(\{\{=?\w+\}\})/).filter(Boolean).map(part => {
    const [, plainText, key] = /^\{\{(=?)(\w+)\}\}$/.exec(part) ?? []
    return key ? { kind: plainText ? 'text' : 'label', text: labels[key] ?? key, to } : { kind: 'text', text: part, to }
  })
  return source.split(/(\[[^\]]+\]\(\/[^)]*\))/).filter(Boolean).flatMap(part => {
    const link = /^\[([^\]]+)\]\((\/[^)]*)\)$/.exec(part)
    return link ? plain(link[1]!, link[2]) : plain(part)
  })
}
