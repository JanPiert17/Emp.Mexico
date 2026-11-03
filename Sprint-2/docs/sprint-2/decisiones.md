# Sprint 2: decisiones del equipo

Sprint 2, del 19 de octubre al 1 de noviembre de 2026. Historias: HU-04 Catálogos, HU-05 Registro de ticket, HU-06 Consulta de tickets.

Cada decisión indica si es un **hecho** (lo dice el brief o la historia), una **interpretación** del equipo o un asunto **por validar** con la empresa.

## Catálogos (HU-04)

| Decisión | Tipo |
|---|---|
| Hay tres catálogos: **áreas**, **categorías de equipo** y **equipos**. Son los mínimos para registrar un ticket. | Interpretación |
| Un equipo tiene: código único, nombre, categoría y área (obligatorios); marca, modelo, número de serie, ubicación y notas (opcionales). | Interpretación |
| El código de inventario se guarda en mayúsculas y sin espacios (`imp3d 01` → `IMP3D01`). Así no hay duplicados por escritura. La empresa todavía no tiene etiquetas, así que el código lo define el administrador. | Hecho / interpretación |
| Los nombres de áreas y categorías son únicos sin importar mayúsculas. Lo garantiza un índice único en `lower(name)`. | Interpretación |
| **Nada se elimina.** Áreas, categorías y equipos se desactivan; no existe una ruta de borrado. | Interpretación (criterio 3) |
| Un valor inactivo ya no aparece al crear registros nuevos, pero los equipos y tickets que lo usaban lo conservan y lo muestran con la marca «(inactivo)». | Interpretación |
| Al editar un equipo se permite conservar un área o categoría que ya está inactiva, pero no elegir otra que también lo esté. | Interpretación |
| Solo el administrador modifica catálogos. Solicitantes y responsables consultan únicamente los equipos activos. | Interpretación |
| Periodicidad preventiva (criterio 4): «cada N días, semanas o meses», con 1 ≤ N ≤ 365 y una fecha de inicio. Los dos campos se llenan juntos o se dejan vacíos; lo exige también una restricción en la base. | Interpretación |
| El cálculo de mantenimientos próximos y vencidos queda para el sprint de prevención; en este sprint solo se configura. | Interpretación |
| Para la demostración se usan equipos ficticios basados en el brief. El inventario XLSX depurado se importará cuando la empresa lo entregue. | Hecho / por validar |

## Registro de ticket (HU-05)

| Decisión | Tipo |
|---|---|
| Cualquier usuario activo (los tres roles) puede registrar tickets. | Interpretación |
| **Obligatorios:** equipo activo, tipo (correctivo o preventivo), resumen (5 a 120 caracteres), descripción (15 a 4000 caracteres), estado del equipo y prioridad. | Interpretación |
| **Quién detecta el problema:** obligatorio y de texto libre. Se llena con el nombre de quien registra, pero puede ser otra persona aunque no tenga cuenta. | Interpretación |
| **Cuándo se detectó:** opcional y no puede ser una fecha futura. | Interpretación |
| El estado del equipo (fuera de servicio, operación limitada u opera normalmente) responde a las excepciones del brief y servirá después para medir el tiempo fuera de servicio. | Interpretación |
| Prioridades: baja, media, alta y crítica. Cada una explica en pantalla cuándo usarla. | Interpretación / por validar |
| El solicitante es siempre quien inicia sesión y todo ticket nace «Abierto». El servidor ignora estos datos aunque alguien los envíe en el formulario. | Interpretación |
| Se guarda una copia del área del equipo al registrar el ticket, para que el historial no cambie si después el equipo se mueve de área. | Interpretación |
| **Folio:** `MT-<año>-<consecutivo de 5 dígitos>` (por ejemplo, `MT-2026-00012`). El consecutivo es el identificador de la base, así que dos registros simultáneos no pueden repetirlo. | Interpretación |
| Cada ticket guarda un historial de eventos al que solo se le agregan registros. En este sprint registra la creación; en el siguiente, los cambios de estado. | Interpretación |

### Evidencias

| Decisión | Tipo |
|---|---|
| Tipos permitidos: JPG, PNG, WEBP y PDF. | Interpretación / por validar |
| Máximo 10 MB por archivo. | Hecho (brief) |
| Máximo 5 archivos por registro. | Interpretación |
| El tipo se comprueba por el contenido del archivo (sus primeros bytes), no solo por la extensión, para que no se suba un archivo renombrado. | Interpretación |
| Los archivos se guardan con un nombre aleatorio en `instance/evidencias`, fuera de la carpeta pública. Solo se descargan por una ruta que revisa si la persona puede ver el ticket; la respuesta lleva `Cache-Control: private, no-store`. | Hecho (brief: los adjuntos pueden ser confidenciales) |
| Si un archivo no es válido, no se guarda nada: ni el ticket ni los demás archivos. | Interpretación |
| En Docker, las evidencias se guardan en el volumen `mantenimiento_evidencias`. | Interpretación |

## Consulta de tickets (HU-06)

| Decisión | Tipo |
|---|---|
| **Visibilidad:** el administrador ve todos los tickets; los demás ven aquellos en los que son solicitante o responsable. | Interpretación (decidida en el Sprint 1) |
| Un ticket que la persona no puede ver responde «no encontrado» (404) y no «prohibido», para no confirmar que el folio existe. | Interpretación |
| La búsqueda por folio acepta el folio completo, en mayúsculas o minúsculas, o solo el número (`12` → `MT-2026-00012`). Está siempre visible en la barra superior. | Interpretación |
| Filtros combinables: texto, equipo, solicitante, responsable (incluye «sin asignar»), área, prioridad, estado y tipo. | Hecho (criterio 3) + interpretación |
| Las opciones de cada filtro se sacan solo de los tickets visibles para quien consulta, para no revelar nombres ni equipos ajenos. | Interpretación |
| Listado paginado de 20 en 20, del más reciente al más antiguo. | Interpretación |
| La asignación formal de responsable llega en el Sprint 3. Los datos de demostración simulan dos asignaciones para probar la visibilidad del responsable. | Interpretación |

## Interfaz

- Usamos una interfaz de trabajo sobria: navegación lateral, tablas densas y formularios divididos en secciones. La interfaz está en español y usa la hora de México.
- La tipografía es IBM Plex Sans y los íconos son Lucide; ambos se guardan en el proyecto con sus licencias (OFL e ISC), así que funcionan sin Internet en el servidor de la empresa.
- Los colores son **provisionales**: la empresa todavía no entrega su logotipo ni sus colores institucionales (por validar). Están centralizados en variables CSS para cambiarlos en un solo lugar.
- Las animaciones son cortas y respetan la preferencia del sistema de reducir movimiento.

## Preguntas para la empresa (mecanismo común)

1. ¿Qué tipos de archivo de evidencia necesitan además de fotos y PDF (por ejemplo, video corto)?
2. ¿Están de acuerdo con las cuatro prioridades y con su descripción?
3. ¿El inventario XLSX trae un código por equipo o hay que generarlo?
4. ¿Las áreas propuestas (Integración, Diseño, Sistemas, Desarrollo y Taller) corresponden a su organización?
5. ¿Cuándo entregarán el logotipo y los colores institucionales?
