# Seguridad y privacidad

La Fase 1 almacena contraseñas con Argon2 y únicamente el hash SHA-256 del token de sesión. La cookie es HttpOnly, SameSite Strict y Secure en producción. Las mutaciones autenticadas comprueban un token CSRF, derivado del token de sesión con HMAC: es estable mientras dura la sesión, para poder trabajar con varias pestañas, y cambia al volver a entrar. Cada consulta o mutación de proyecto filtra por propietario. La API no habilita CORS. PostgreSQL no publica puertos. La cuenta nueva se puede crear sin invitación: cerrar o limitar el registro será necesario antes de un despliegue institucional abierto.

La API almacena claves personales de Gemini, OpenRouter, Groq, OpenAI y Anthropic cifradas con MultiFernet; la clave maestra permanece fuera de PostgreSQL y del repositorio. Nunca devuelve la clave al frontend. Reemplazarla anula las confirmaciones de gratuidad y revocarla borra la credencial. La rotación admite varias claves de descifrado, con la nueva en primer lugar; el recifrado operativo queda por automatizar. La API no debe recibir datos del alumnado. No introduzcas datos personales de menores en proyectos ni archivos. Las rutas y extensiones de archivos se validan y se limitan tamaño y cantidad; el contenido se guarda como texto, sin ejecutarse. Retención, borrado de conversaciones y evaluación de protección de datos siguen pendientes para despliegues institucionales. El docente elige los archivos enviados al proveedor de IA; debe evitar datos identificables del alumnado. La vista previa separada y su CSP son pendientes obligatorios antes de ejecutar actividades generadas en navegador.

La CSP del origen del editor restringe scripts y conexiones al mismo origen. Monaco necesita estilos insertados dinámicamente, por lo que se permiten estilos inline en este origen. Esta excepción no se heredará por la futura vista previa, que tendrá origen y CSP propios.

### Visitantes sin cuenta

Cada navegador sin sesión abre un espacio de visitante. Puede tener como máximo `EDUCREA_GUEST_MAX_PROJECTS` proyectos a la vez (20 por defecto; 0 quita el límite). La cookie es su única llave: cuando caduca (7 días), nadie puede volver a abrir esos proyectos. Para borrar los abandonados:

```sh
docker compose --env-file ../.env exec api python -m educrea_api.services.guest_workspace --grace-days 30
```

Sin `--apply` solo cuenta. Con `--apply` borra, sin vuelta atrás, los visitantes cuya sesión caducó hace más de esos días y no han cambiado ningún proyecto desde entonces, con sus archivos, imágenes y audios, además de las sesiones caducadas de cualquier cuenta. No está programado: el plazo lo decide quien administra la instalación. Haz antes una copia de la base de datos. `/api/auth/guest` no limita peticiones; si hace falta, hazlo en el proxy, con margen para un centro entero detrás de una misma IP.

El login y el registro aún no tienen límites de intentos; deben añadirse antes de abrir el registro público de una instalación institucional. Las copias de seguridad de PostgreSQL deben cifrarse, probarse mediante restauración y almacenarse fuera del VPS. La política concreta de retención depende del centro y debe decidirse antes del despliegue institucional.

Las futuras aplicaciones de conversión y renderizado se ejecutarán en trabajadores aislados sin credenciales, acceso directo a PostgreSQL ni red por defecto. El backend comprobará permisos y parámetros antes de enviarles un trabajo; el modelo solo podrá pedir operaciones del catálogo autorizado. Se aplicarán límites de recursos y se tratarán sus salidas como contenido no confiable hasta validarlas.


## Descargas del servidor

Las fuentes por URL y las imágenes de los bancos solo se descargan de direcciones públicas. Cada redirección se vuelve a comprobar y la conexión va a la misma dirección IP que se ha validado, de modo que un DNS que cambie de respuesta no puede desviarla a la red interna.

Cada descarga de una URL dura como máximo un minuto en total y solo se hacen cuatro a la vez. Mientras se espera a otro servidor, la petición no retiene ninguna conexión de la base de datos. La conversión de documentos aportados (Pandoc, Poppler y Tesseract) tiene límite de memoria y de tamaño de archivo, y solo se hacen dos a la vez: un archivo pequeño puede ocupar gigabytes al abrirse. Las exportaciones (Pandoc para DOCX y PDF, Chromium para PNG y PDF) tienen los mismos límites; en Chromium, el de memoria se aplica a cada uno de sus procesos.

## Cookies y almacenamiento del navegador

La página canónica de la comunidad (`https://edutictac.es/galetes.html`) documenta el inventario
completo y está enlazada desde el pie. No se muestra banner de consentimiento porque todo el
almacenamiento es técnico o una preferencia elegida por la persona usuaria (art. 22.2 LSSI y guía
de cookies de la AEPD):

- `educrea_session` (HttpOnly, Secure, SameSite Strict, 7 días): sesión y CSRF.
- `educrea_oidc_flow` (HttpOnly, Secure, SameSite Lax, 10 minutos, `/api/auth/oidc`): estado del SSO.
- `edutictac_id`, `edutictac_teacher` y `edutictac_oidc` (Commons, `.edutictac.es`): sesión central
  del chip de cuenta; `edutictac_teacher` caduca a las 8 horas y el resto a los 180 días.
- `edutictac_language` (Commons, `.edutictac.es`, 1 año): idioma elegido.
- `localStorage`: `educrea.locale` y `educrea.aiChoice*` (preferencias).
- `sessionStorage`: `eduprompt.handoff`, `eduprompt.handoff.params` y `educrea.accountConnectAttempt` (traspaso y estado temporal).

No hay analítica, publicidad, perfilado ni medición de terceros. La CSP solo permite
dos orígenes externos: `commons.edutictac.es` y, únicamente para incrustar en la guía sus vídeos tutoriales,
`videos.edutictac.es` (PeerTube de EduTicTac). El reproductor no se carga hasta que se pulsa «Ver el vídeo», va en un
`iframe` con `sandbox`, sin P2P y sin enviar la página de procedencia. Si se añade cualquier finalidad no exenta, hará falta
consentimiento previo, granular y revocable, y la página canónica deberá actualizarse.
