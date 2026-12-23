# Lista de proyectos

`/projects` tiene dos pestañas: «Mis proyectos» y «Nuevo proyecto» (`/projects?nuevo=1`). Sin proyectos se abre la segunda.

- **Filtros:** texto (nombre, descripción y etiquetas, sin distinguir tildes), tipo de material, etiquetas (deben cumplirse todas) y fecha de creación o modificación. Se aplican en el navegador (`apps/web/src/services/projectFilter.ts`) y se conservan al volver de un proyecto.
- **Etiquetas:** hasta 10 por proyecto, de 30 caracteres. Se guardan con `PATCH /api/projects/{id}` y no cambian la fecha de modificación. Al duplicar un proyecto se copian.
- **Nombre:** el del proyecto y el de su encargo (`activity.json`) son el mismo. `services/project_info.py` los mantiene iguales en los dos sentidos: al guardar el encargo, aplicar una propuesta de la IA, restaurar una versión o renombrar el proyecto. Las copias conservan «(copia)» hasta que se les cambia el nombre.

Requiere la migración reversible `0023_project_tags`: añade la columna `tags` y corrige los proyectos cuyo nombre se cambió en el encargo sin llegar a la lista. Los que se renombraron por separado no se tocan.
