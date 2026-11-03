# Sprint 2: trazabilidad

Esta tabla relaciona cada criterio de aceptación con el código que lo implementa y con la prueba automática que lo demuestra. Las pruebas se ejecutan con `python -m pytest` contra PostgreSQL. Hay 107 pruebas en total: 42 del Sprint 1 y 65 de este sprint.

## HU-04 Catálogos

| Criterio | Código | Prueba (`tests/test_hu04_catalogos.py`) |
|---|---|---|
| 1. Una persona autorizada consulta y localiza equipos activos | `equipment/services.py::search_query`, `equipment/routes.py::list_equipment` | `test_busqueda_por_texto_y_filtros_combinados`, `test_filtro_de_preventivo`, `test_quien_no_administra_solo_ve_equipos_activos`, `test_administrador_puede_ver_inactivos`, `test_sin_sesion_no_consulta_equipos` |
| 2. El administrador mantiene los catálogos | `catalogs/services.py`, `catalogs/routes.py`, `equipment/services.py::create_equipment / update_equipment` | `test_administrador_registra_equipo_y_normaliza_el_codigo`, `test_administrador_actualiza_equipo`, `test_codigo_de_equipo_duplicado_se_rechaza`, `test_administrador_crea_y_edita_area`, `test_nombre_de_area_duplicado_sin_importar_mayusculas`, `test_catalogo_inexistente_responde_404` |
| 2 (refinado). Solo el administrador modifica | `@permission_required(Permission.MANAGE_CATALOGS)` | `test_sin_permiso_no_modifica_catalogos` (con solicitante y con responsable) |
| 3. Un valor inactivo conserva su referencia histórica | `set_active` (no hay borrado), `_check_catalog` | `test_desactivar_equipo_lo_oculta_al_registrar_tickets`, `test_desactivar_area_conserva_equipos_y_permite_editar`, `test_catalogos_y_equipos_no_se_eliminan` |
| 4. Se configura la periodicidad preventiva | `Equipment.preventive_*`, restricción `ck_equipment_preventive_valid` | `test_preventivo_incompleto_se_rechaza`, `test_preventivo_completo_se_guarda` |

## HU-05 Registro de ticket

| Criterio | Código | Prueba (`tests/test_hu05_registro_ticket.py`) |
|---|---|---|
| 1. Una persona autorizada registra un ticket para un equipo activo | `tickets/services.py::create_ticket`, `tickets/routes.py::create` | `test_usuario_autenticado_registra_ticket` (con los 3 roles), `test_formulario_puede_preseleccionar_equipo`, `test_equipo_inactivo_no_admite_tickets`, `test_sin_sesion_no_registra` |
| 2. Se valida la información obligatoria antes de guardar | `tickets/forms.py::TicketForm`, `create_ticket` | `test_datos_obligatorios_invalidos_no_registran` (8 casos), `test_fecha_de_deteccion_futura_se_rechaza` |
| 3. Folio único asociado a la solicitud | `tickets/services.py::build_folio` | `test_cada_ticket_recibe_un_folio_unico`, `test_el_folio_se_muestra_al_registrar` |
| 4. Se identifica quién solicita, quién detectó, el equipo, la situación, la prioridad y cuándo se registró | Modelo `Ticket` (`requester_id`, `detected_by`, `equipment_id`, `area_id`, `created_at`) | `test_el_solicitante_es_quien_registra_aunque_se_envie_otro`, `test_ticket_guarda_el_area_del_equipo`, `test_detalle_muestra_datos_y_historial` (HU-06) |
| 5. Evidencia permitida sin superar el límite | `tickets/evidence.py` | `test_registra_ticket_con_evidencias`, `test_tipo_no_permitido_se_rechaza`, `test_archivo_renombrado_se_detecta_por_su_contenido`, `test_archivo_mayor_a_10_mb_se_rechaza_sin_guardar_nada`, `test_mas_de_cinco_archivos_se_rechaza` |
| Refinado (brief). La descarga respeta los permisos | `tickets/routes.py::download_evidence` | `test_evidencia_solo_la_descargan_participantes`, `test_evidencia_de_otro_ticket_no_se_descarga_por_url`, `test_pdf_se_descarga_como_adjunto`, `test_carpeta_de_evidencias_no_es_publica` |

## HU-06 Consulta de tickets

| Criterio | Código | Prueba (`tests/test_hu06_consulta_tickets.py`) |
|---|---|---|
| 1. Cada usuario ve solo los tickets permitidos | `tickets/access.py::visible_tickets_query`, `get_visible_ticket_or_404` | `test_solicitante_ve_solo_sus_tickets`, `test_responsable_ve_los_que_tiene_asignados`, `test_administrador_ve_todos`, `test_ticket_ajeno_responde_404_aunque_se_conozca_el_folio`, `test_filtros_no_revelan_personas_ajenas`, `test_historial_del_equipo_respeta_permisos` |
| 2. Un ticket autorizado se localiza por su folio | `tickets/routes.py::search`, `access.py::normalize_folio` | `test_busca_por_folio_completo_o_solo_numero`, `test_busqueda_de_folio_ajeno_no_lo_revela`, `test_folio_en_minusculas_abre_el_detalle` |
| 3. Filtros por equipo, solicitante, responsable, área, prioridad y estado | `tickets/services.py::apply_filters` | `test_filtra_por_prioridad`, `test_filtra_por_equipo_y_tipo_a_la_vez`, `test_filtra_por_area`, `test_filtra_por_responsable_y_sin_asignar`, `test_filtra_por_solicitante_y_estado`, `test_busqueda_por_texto`, `test_filtros_invalidos_se_ignoran`, `test_listado_paginado` |
| 4. El detalle es coherente con el ticket | `templates/tickets/detail.html` | `test_detalle_muestra_datos_y_historial`, `test_ticket_conserva_el_area_aunque_el_equipo_cambie` |

## Migración

`migrations/versions/fc077a30124c_catalogos_equipos_y_tickets.py` crea las tablas `areas`, `equipment_categories`, `equipment`, `tickets`, `ticket_attachments` y `ticket_events`.

## Pruebas manuales (Sprint Review)

| # | Paso | Resultado esperado |
|---|---|---|
| 1 | Entrar como `soli.demo`, abrir Equipos y buscar «creality» | Aparece solo IMP3D-01 |
| 2 | Abrir IMP3D-01 y pulsar «Reportar falla» | El formulario abre con el equipo ya elegido |
| 3 | Enviar el formulario vacío | Se marcan los campos obligatorios y no se guarda nada |
| 4 | Adjuntar una foto y un PDF y registrar | Aparecen el folio `MT-2026-…`, las evidencias y el historial |
| 5 | Intentar adjuntar un archivo `.exe` o uno de más de 10 MB | Se rechaza con un mensaje claro |
| 6 | Como `soli.demo`, abrir `/tickets/MT-2026-00001` | Página «no encontrado» (ese ticket es de otra persona) |
| 7 | Como `resp.demo`, abrir Tickets | Ve solo los tickets que tiene asignados |
| 8 | Como `admin.demo`, filtrar por prioridad «Alta» y responsable «Sin asignar» | Se aplican los dos filtros a la vez |
| 9 | Como `admin.demo`, desactivar el área «Taller» | Sus equipos la siguen mostrando y ya no se ofrece para equipos nuevos |
| 10 | Escribir `2` en la búsqueda de folio de la barra superior | Abre MT-2026-00002 |
