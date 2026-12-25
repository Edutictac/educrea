# Lista de proyectos

`/projects` tiene tres pestañas: «Mis proyectos», «Nuevo proyecto» (`/projects?nuevo=1`) e «Inspírate» (`/projects?inspira=1`). Sin proyectos se abre la segunda.

- **Filtros:** texto (nombre, descripción y etiquetas, sin distinguir tildes), tipo de material, etiquetas (deben cumplirse todas) y fecha de creación o modificación. Se aplican en el navegador (`apps/web/src/services/projectFilter.ts`) y se conservan al volver de un proyecto.
- **Etiquetas:** hasta 10 por proyecto, de 30 caracteres. Se guardan con `PATCH /api/projects/{id}` y no cambian la fecha de modificación. Al duplicar un proyecto se copian.
- **Nombre:** el del proyecto y el de su encargo (`activity.json`) son el mismo. `services/project_info.py` los mantiene iguales en los dos sentidos: al guardar el encargo, aplicar una propuesta de la IA, restaurar una versión o renombrar el proyecto. Las copias conservan «(copia)» hasta que se les cambia el nombre.

Requiere la migración reversible `0023_project_tags`: añade la columna `tags` y corrige los proyectos cuyo nombre se cambió en el encargo sin llegar a la lista. Los que se renombraron por separado no se tocan.

## «Inspírate»: materiales públicos y versiones propias

La tercera pestaña de «Mis proyectos» (`/projects?inspira=1`) muestra lo publicado con EduCrea en el Banco de recursos, que sigue siendo el único catálogo: aquí no se publica ni se guarda nada, solo una caché de 10 minutos (`services/inspire.py`). El servidor hace de intermediario, así que el navegador no contacta con el Banco hasta que se pulsa «Ver».

«Haz tu versión» crea un proyecto editable a partir de la página publicada, también con recursos antiguos:

- **Actividades interactivas:** se leen los datos de la página, se validan con el esquema de la plantilla y se montan sobre el motor actual.
- **Fichas:** el HTML se vuelve a convertir en `ficha.md`, con tablas, niveles, imágenes y solucionario. Las de cálculo quedan como ficha normal, porque la página no lleva los ajustes de las operaciones.
- **Autoría:** la descripción del proyecto y el propio material citan título, autoría, licencia y enlace del original. Las imágenes conservan su crédito si la página lo incluye; si no, citan el recurso.
- **No se adaptan** los recursos sin licencia Creative Commons reconocible, los que no admiten obras derivadas (ND) ni las actividades de escucha.

Si se escribe qué cambiar, el texto queda preparado en el asistente; no se gasta IA hasta que se pulsa el botón. `EDUCREA_BANC_URL` cambia el Banco; vacía, desactiva la función.
