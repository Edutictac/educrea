// Translate known server messages at the display boundary; keep unknown diagnostics intact.
import { catalanise, locale, t } from './index'

const english: Record<string, string> = {
  'El Banco de recursos no está disponible ahora. Inténtalo más tarde': 'The Resource Bank is not available right now. Try again later',
  'El Banco de recursos no está configurado': 'The Resource Bank is not set up',
  'Este recurso ya no está en el Banco de recursos': 'This resource is no longer in the Resource Bank',
  'Este recurso no se puede adaptar en EduCrea': 'This resource cannot be adapted in EduCrea',
  'IA EduCrea no está disponible ahora. Puedes utilizar tu propia API.': 'EduCrea AI is unavailable right now. You can use your own API.',
  'No tienes cuota mensual suficiente para esta generación de IA EduCrea. La cuota se renueva el 1 del próximo mes. Puedes seguir utilizando tu propia API.': 'You do not have enough monthly EduCrea AI quota for this generation. Your quota renews on the first day of next month. You can continue using your own API.',
  'No tienes cuota semanal suficiente para esta generación de IA EduCrea. La cuota se renueva el lunes. Puedes seguir utilizando tu propia API.': 'You do not have enough weekly EduCrea AI quota. Your quota renews on Monday. You can continue using your own API.',
  'IA EduCrea ha alcanzado su límite diario de la beta. Inténtalo mañana o utiliza tu propia API.': 'EduCrea AI has reached its daily beta limit. Try tomorrow or use your own API.',
  'Ya tienes una generación de IA EduCrea en curso.': 'You already have an EduCrea AI generation in progress.',
  'Has alcanzado el límite temporal de IA EduCrea. Inténtalo más tarde.': 'You have reached the EduCrea AI rate limit. Try again later.',
  'IA EduCrea no ha podido completar la generación. Inténtalo más tarde.': 'EduCrea AI could not complete the generation. Try again later.',
  'El filtro de contenido ha rechazado este encargo. Reformúlalo y vuelve a intentarlo, o utiliza tu propia API.': 'The content filter rejected this request. Rephrase it and try again, or use your own API.',
  'El contenido supera el límite por petición de IA EduCrea.': 'The content exceeds the EduCrea AI limit per request.',
  'El contexto supera el límite de IA EduCrea.': 'The context exceeds the EduCrea AI limit.',
  'Sesión no válida': 'Invalid session', 'Sesión requerida': 'Sign in to continue',
  'Credenciales no válidas': 'Invalid credentials', 'Origen no permitido': 'Origin not allowed',
  'Correo ya registrado': 'Email already registered', 'Proyecto no encontrado': 'Project not found',
  'Archivo no encontrado': 'File not found', 'Propuesta no encontrada': 'Proposal not found',
  'Ruta de archivo no permitida': 'File path not allowed', 'Archivo demasiado grande': 'File is too large',
  'Límite de archivos alcanzado': 'File limit reached', 'El archivo ya existe': 'The file already exists',
  'El archivo ha cambiado. Recarga antes de guardar': 'The file has changed. Reload before saving',
  'El archivo ha cambiado. Recarga antes de eliminar': 'The file has changed. Reload before deleting',
  'El título no puede estar vacío': 'The title cannot be empty',
  'Selección de archivos no válida': 'Invalid file selection', 'Selección de fuentes no válida': 'Invalid source selection',
  'Modelo no autorizado en modo gratuito': 'Model not authorised in free mode',
  'Confirma la gratuidad del modelo para esta sesión': 'Confirm that the model is free for this session',
  'Confirma la gratuidad del modelo para tu cuenta antes de generar': 'Confirm that the model is free for your account before generating',
  'Configura un proveedor gratuito y confirma un modelo antes de generar': 'Set up a free provider and confirm a model before generating',
  'No hay modelos verificados como gratuitos para este proveedor': 'No models have been verified as free for this provider',
  'Añade un audio con transcripción o descripción antes de generar la actividad': 'Add an audio file with a transcript or description before generating the activity',
  'La propuesta repite un archivo': 'The proposal contains a duplicate file',
  'La propuesta modifica un archivo no seleccionado': 'The proposal modifies a file that was not selected',
  'La propuesta supera el límite de archivos': 'The proposal exceeds the file limit',
  'La propuesta ya no está pendiente': 'The proposal is no longer pending',
  'El proyecto cambió desde la propuesta': 'The project has changed since the proposal was created',
  'La propuesta no puede restaurarse': 'The proposal cannot be restored',
  'El proyecto cambió desde la aplicación': 'The project has changed since the proposal was applied',
  'Solo se admiten imágenes PNG o JPEG': 'Only PNG or JPEG images are supported',
  'La imagen supera los 2 MB': 'The image exceeds 2 MB', 'El audio supera los 10 MB': 'The audio exceeds 10 MB',
  'El vídeo supera los 30 MB': 'The video exceeds 30 MB', 'Audio no encontrado': 'Audio not found',
  'Imagen no encontrada': 'Image not found', 'Vídeo no encontrado': 'Video not found',
  'El archivo está vacío': 'The file is empty', 'El vídeo está vacío': 'The video is empty',
  'El registro local está desactivado: usa el inicio de sesión único': 'Local sign-up is disabled: use single sign-on',
  'El acceso local está desactivado: usa el inicio de sesión único': 'Local sign-in is disabled: use single sign-on',
  'Elige una IA gratuita en el selector': 'Choose a free AI model in the selector',
  'Elige IA EduCrea para el modo incluido': 'Choose EduCrea AI for included mode',
  'Tu cuenta ya tiene acceso a IA EduCrea': 'Your account already has access to EduCrea AI',
}

// Valencian: the messages docents meet most (IA EduCrea, images, illustrations); others stay as sent.
const valencian: Record<string, string> = {
  'Credenciales no válidas': 'Credencials no vàlides', 'Correo ya registrado': 'Este correu ja està registrat',
  'El acceso local está desactivado: usa el inicio de sesión único': 'L’accés local està desactivat: usa l’inici de sessió únic',
  'El registro local está desactivado: usa el inicio de sesión único': 'El registre local està desactivat: usa l’inici de sessió únic',
  'El Banco de recursos no está disponible ahora. Inténtalo más tarde': 'El Banc de recursos no està disponible ara. Torna-ho a provar més tard',
  'El Banco de recursos no está configurado': 'El Banc de recursos no està configurat',
  'Este recurso ya no está en el Banco de recursos': 'Este recurs ja no està en el Banc de recursos',
  'Este recurso no se puede adaptar en EduCrea': 'Este recurs no es pot adaptar en EduCrea',
  'IA EduCrea no está disponible ahora. Puedes utilizar tu propia API.': 'IA EduCrea no està disponible ara. Pots utilitzar la teua pròpia API.',
  'No tienes cuota mensual suficiente para esta generación de IA EduCrea. La cuota se renueva el 1 del próximo mes. Puedes seguir utilizando tu propia API.': 'No tens prou quota mensual per a esta generació d’IA EduCrea. La quota es renova l’1 del mes que ve. Pots continuar utilitzant la teua pròpia API.',
  'No tienes cuota semanal suficiente para esta generación de IA EduCrea. La cuota se renueva el lunes. Puedes seguir utilizando tu propia API.': 'No tens prou quota setmanal per a esta generació d’IA EduCrea. La quota es renova dilluns. Pots continuar utilitzant la teua pròpia API.',
  'IA EduCrea ha alcanzado su límite diario de la beta. Inténtalo mañana o utiliza tu propia API.': 'IA EduCrea ha arribat al seu límit diari de la beta. Torna-ho a provar demà o utilitza la teua pròpia API.',
  'Ya tienes una generación de IA EduCrea en curso.': 'Ja tens una generació d’IA EduCrea en curs.',
  'Has alcanzado el límite temporal de IA EduCrea. Inténtalo más tarde.': 'Has arribat al límit temporal d’IA EduCrea. Torna-ho a provar més tard.',
  'IA EduCrea no ha podido completar la generación. Inténtalo más tarde.': 'IA EduCrea no ha pogut completar la generació. Torna-ho a provar més tard.',
  'El filtro de contenido ha rechazado este encargo. Reformúlalo y vuelve a intentarlo, o utiliza tu propia API.': 'El filtre de contingut ha rebutjat este encàrrec. Reformula’l i torna-ho a provar, o utilitza la teua pròpia API.',
  'El contenido supera el límite por petición de IA EduCrea.': 'El contingut supera el límit per petició d’IA EduCrea.',
  'El contexto supera el límite de IA EduCrea.': 'El context supera el límit d’IA EduCrea.',
  'La propuesta supera el límite de archivos': 'La proposta supera el límit de fitxers',
  'Configura un proveedor gratuito y confirma un modelo antes de generar': 'Configura un proveïdor gratuït i confirma un model abans de generar',
  'Configura una IA gratuita para que pueda describir las ilustraciones': 'Configura una IA gratuïta perquè puga descriure les il·lustracions',
  'Ninguna IA gratuita ha podido describir las ilustraciones ahora. Vuelve a intentarlo en unos minutos.': 'Cap IA gratuïta ha pogut descriure les il·lustracions ara. Torna-ho a provar d’ací a uns minuts.',
  'La IA no ha propuesto ninguna ilustración válida. Vuelve a intentarlo.': 'La IA no ha proposat cap il·lustració vàlida. Torna-ho a provar.',
  'El proyecto no tiene encargo (activity.json)': 'El projecte no té encàrrec (activity.json)',
  'Este tipo de recurso no admite ilustraciones': 'Este tipus de recurs no admet il·lustracions',
  'Alguna imagen no está en la biblioteca del proyecto': 'Alguna imatge no està en la biblioteca del projecte',
  'Configura tu clave de Gemini antes de generar imágenes': 'Configura la teua clau de Gemini abans de generar imatges',
  'Confirma la estimación actual antes de generar la imagen': 'Confirma l’estimació actual abans de generar la imatge',
  'Confirma que tienes derecho a generar la imagen y que no incluye datos personales': 'Confirma que tens dret a generar la imatge i que no inclou dades personals',
  'El proveedor devolvió una imagen no válida': 'El proveïdor ha tornat una imatge no vàlida',
  'Has alcanzado el límite diario de imágenes generadas': 'Has arribat al límit diari d’imatges generades',
  'IA EduCrea no puede generar imágenes ahora. Inténtalo más tarde.': 'IA EduCrea no pot generar imatges ara. Torna-ho a provar més tard.',
  'La imagen generada supera el tamaño máximo de la biblioteca': 'La imatge generada supera la mida màxima de la biblioteca',
  'Modelo de imagen no habilitado': 'Model d’imatge no habilitat',
  'Has usado todas las imágenes de IA EduCrea de esta semana. Se renuevan el lunes. Puedes usar tu propia clave de Gemini.': 'Has gastat totes les imatges d’IA EduCrea d’esta setmana. Es renoven dilluns. Pots usar la teua pròpia clau de Gemini.',
  'No te quedan créditos de IA EduCrea suficientes para generar una imagen. Usa un pictograma o una imagen de los bancos libres, que no gastan créditos.': 'No et queden crèdits d’IA EduCrea suficients per a generar una imatge. Usa un pictograma o una imatge dels bancs lliures, que no gasten crèdits.',
  'ARASAAC ha devuelto una imagen no válida': 'ARASAAC ha tornat una imatge no vàlida',
  'IA EduCrea ha alcanzado hoy su límite de imágenes de la beta. Inténtalo mañana o usa tu propia clave de Gemini.': 'IA EduCrea ha arribat hui al seu límit d’imatges de la beta. Torna-ho a provar demà o usa la teua pròpia clau de Gemini.',
  'Presupuesto mensual insuficiente': 'Pressupost mensual insuficient',
  'Sesión no válida': 'Sessió no vàlida',
}

const PROJECT_LIMIT = /^Sin cuenta puedes tener hasta (\d+) proyectos\./
// Messages with figures: pattern, Valencian and English.
const WITH_VALUES: [RegExp, string, string][] = [
  [/^Para este juego hacen falta al menos (\d+) parejas distintas y hay (\d+)\. Añade más parejas\.$/,
    'Per a este joc fan falta almenys $1 parelles diferents i n’hi ha $2. Afig més parelles.',
    'This game needs at least $1 different pairs and there are $2. Add more pairs.'],
  [/^Con (\d+) respuestas distintas solo salen (\d+) cartones diferentes\. Pide menos cartones o añade parejas\.$/,
    'Amb $1 respostes diferents només ixen $2 cartons diferents. Demana menys cartons o afig parelles.',
    'With $1 different answers there are only $2 different cards. Ask for fewer cards or add pairs.'],
  [/^Hay un texto demasiado largo para este juego \(máximo (\d+) caracteres\): («.*»)$/s,
    'Hi ha un text massa llarg per a este joc (màxim $1 caràcters): $2',
    'One text is too long for this game (maximum $1 characters): $2'],
  [/^cambia el idioma del encargo, pero los ejercicios siguen en el idioma anterior$/,
    'canvia l’idioma de l’encàrrec, però els exercicis continuen en l’idioma anterior',
    'it changes the language of the brief, but the exercises are still in the previous language'],
  // Notes of a learning situation that was not finished.
  [/^la redacción se ha detenido: se ha cancelado o se ha cortado la conexión$/,
    'la redacció s’ha aturat: s’ha cancel·lat o s’ha tallat la connexió', 'the writing stopped: it was cancelled or the connection was cut'],
  [/^no se han podido redactar: (.+) \(se conserva el texto anterior\)$/s,
    'no s’han pogut redactar: $1 (es conserva el text anterior)', 'these could not be written: $1 (the previous text is kept)'],
  [/^no se han podido redactar los anexos: (.+)$/, 'no s’han pogut redactar els annexos: $1', 'these annexes could not be written: $1'],
  [/^respuesta cortada en: (.+) \(revisa su final\)$/s,
    'resposta tallada en: $1 (revisa’n el final)', 'answer cut in: $1 (check how it ends)'],
]
export function apiMessage(detail: unknown): string {
  if (typeof detail !== 'string' || !detail) return t('error')
  const filled = locale.value === 'es' ? undefined : WITH_VALUES.find(([pattern]) => pattern.test(detail))
  if (filled) {
    const text = locale.value === 'en' ? filled[2] : locale.value === 'ca' ? catalanise(filled[1]) : filled[1]
    return detail.replace(filled[0], text)
  }
  if (locale.value === 'ca' || locale.value === 'va') {
    const projects = PROJECT_LIMIT.exec(detail)
    if (projects) return `Sense compte pots tindre fins a ${projects[1]} projectes. Entra amb el teu compte o elimina’n algun per a crear-ne més.`.replace('tindre', locale.value === 'ca' ? 'tenir' : 'tindre')
    return Object.hasOwn(valencian, detail) ? valencian[detail] : detail
  }
  if (locale.value !== 'en') return detail
  const projects = PROJECT_LIMIT.exec(detail)
  if (projects) return `Without an account you can have up to ${projects[1]} projects. Sign in or delete one to create more.`
  if (Object.hasOwn(english, detail)) return english[detail]
  const key = /^Configura tu clave de (.+) antes de generar$/.exec(detail)
  if (key) return `Set up your ${key[1]} key before generating`
  return detail
}

export const apiError = (detail: unknown) => new Error(apiMessage(detail))
