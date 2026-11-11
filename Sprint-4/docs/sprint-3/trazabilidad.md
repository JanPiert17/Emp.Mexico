# Sprint 3: trazabilidad

Esta tabla relaciona cada criterio de aceptación con el código que lo implementa y con la prueba automática que lo demuestra. Las pruebas se ejecutan con `python -m pytest` contra PostgreSQL. Hay 178 pruebas en total: 42 del Sprint 1, 65 del Sprint 2 y 71 de este sprint.

Las reglas del sprint están en `app/tickets/workflow.py`, las rutas en `app/tickets/routes.py` y la pantalla en `app/templates/tickets/detail.html`.

## HU-07 Clasificación y asignación

| Criterio | Código | Prueba (`tests/test_hu07_asignacion.py`) |
|---|---|---|
| 1. Clasificar y asignar a un responsable activo | `workflow.assign`, `workflow.classify`, `assignable_users` | `test_administrador_asigna_y_el_ticket_pasa_a_asignado`, `test_solo_se_asigna_a_responsables_activos`, `test_administrador_puede_asignarse_a_si_mismo`, `test_administrador_clasifica_tipo_y_prioridad`, `test_clasificar_sin_cambios_se_rechaza`, `test_sin_permiso_no_asigna_ni_clasifica`, `test_ticket_cerrado_no_se_asigna` |
| 2. El responsable actual se identifica al consultar | Tarjeta «Responsable» del detalle, columna del listado | `test_detalle_muestra_al_responsable_actual`, `test_listado_muestra_responsable_y_sin_asignar` |
| 3. La reasignación requiere motivo | `workflow.assign` (`_require_reason`) | `test_reasignar_sin_motivo_se_rechaza`, `test_reasignar_con_motivo_cambia_el_responsable`, `test_reasignar_a_la_misma_persona_se_rechaza`, `test_reasignar_en_atencion_conserva_el_estado` |
| 4. Los cambios permanecen en el historial | `TicketEvent` (`from_value`, `to_value`, `reason`, `assignee_id`) | `test_historial_conserva_cada_asignacion_con_su_motivo`, `test_responsable_anterior_conserva_consulta_pero_no_actua`, `test_formulario_desactualizado_no_sobrescribe` |

## HU-08 Estados del ticket

| Criterio | Código | Prueba (`tests/test_hu08_estados.py`) |
|---|---|---|
| 1. Flujo de registro, asignación, atención, espera, resolución y cierre | `workflow.TRANSITIONS`, `change_status` | `test_recorrido_normal_hasta_el_cierre`, `test_recorrido_con_espera`, `test_reabrir_un_ticket_resuelto`, `test_botones_solo_muestran_transiciones_validas` |
| 2. Una transición no permitida se rechaza sin modificar el ticket | `find_transition`, `roles_in_ticket`, `_rejected` (rollback) | `test_transicion_no_permitida_no_cambia_nada` (4 casos), `test_estado_final_no_admite_cambios`, `test_actor_sin_permiso_para_la_transicion` (3 casos), `test_quien_no_participa_no_ve_ni_cambia`, `test_formulario_desactualizado_se_rechaza` |
| 3. Esperas y situaciones excepcionales requieren motivo | `Transition.needs_reason`, `WaitReason` | `test_motivo_obligatorio` (3 casos), `test_espera_requiere_indicar_que_se_espera`, `test_cierre_sin_solucion_conserva_el_motivo` |
| 4. El duplicado conserva su relación y la cancelación su justificación | `Ticket.duplicate_of`, `closure_note`, `_find_main_ticket` | `test_duplicado_conserva_relacion_con_el_ticket_principal`, `test_duplicado_invalido_se_rechaza` (3 casos), `test_no_se_vincula_a_un_ticket_cancelado`, `test_cancelacion_conserva_su_justificacion`, `test_solicitante_no_cancela_un_ticket_en_atencion` |
| 5. Distinguir tiempo de atención, espera y fuera de servicio | `workflow.time_summary`, `format_duration` | `test_calculo_de_tiempos`, `test_tiempos_se_muestran_en_el_detalle`, `test_formato_de_duraciones` |
| Refinado: vistas del listado y pendientes del inicio | `services.apply_view`, `needs_my_action` | `test_vistas_del_listado_por_estado`, `test_vista_asignados_a_mi`, `test_inicio_muestra_lo_que_requiere_mi_accion` |

## HU-09 Comentarios

| Criterio | Código | Prueba (`tests/test_hu09_comentarios.py`) |
|---|---|---|
| 1. Un participante autorizado comenta | `workflow.can_comment`, `add_comment` | `test_participantes_pueden_comentar` (3 roles), `test_quien_no_participa_no_comenta`, `test_responsable_anterior_ya_no_comenta`, `test_comentario_vacio_o_tipo_invalido_se_rechaza`, `test_ticket_cerrado_no_admite_comentarios`, `test_sin_sesion_no_comenta` |
| 2. El autor y la fecha quedan registrados y no se modifican | `TicketComment`, disparador `historial_inalterable` | `test_autor_y_fecha_los_pone_el_sistema`, `test_no_hay_rutas_para_editar_o_borrar_comentarios`, `test_la_base_impide_modificar_el_historial` (5 casos) |
| 3. Consulta en orden cronológico | `workflow.timeline` | `test_seguimiento_en_orden_cronologico`, `test_tipo_de_comentario_se_muestra` |
| 4. Las evidencias respetan el límite y los permisos | `evidence.validate_files`, `download_evidence` | `test_comentario_con_evidencias`, `test_evidencia_mayor_a_10_mb_no_guarda_nada`, `test_evidencia_no_permitida_se_rechaza` (2 casos), `test_evidencia_de_comentario_respeta_permisos` |

## Migración

`migrations/versions/70f3da2be36c_seguimiento_asignacion_estados_y_.py`:

- Crea la tabla `ticket_comments`.
- Agrega columnas de seguimiento a `tickets`, `ticket_events` y `ticket_attachments`.
- Completa el historial de los tickets existentes.
- Crea el disparador que impide modificar el historial.

## Pruebas manuales (Sprint Review)

Primero ejecuta `flask db upgrade` y `flask datos-demo`.

| # | Quién | Paso | Resultado esperado |
|---|---|---|---|
| 1 | `admin.demo` | Abrir Inicio | Indicadores, y en «Para atender» el preventivo de la compresora con «Asignar responsable» |
| 2 | `admin.demo` | Asignarlo a Rubén y luego reasignarlo sin escribir motivo | La reasignación se rechaza y pide el motivo |
| 3 | `resp.demo` | Abrir el ticket y pulsar «Iniciar atención» y luego «Poner en espera» sin motivo | Se rechaza; la ventana vuelve a abrirse con el error |
| 4 | `resp.demo` | Elegir «Refacciones», escribir el motivo y guardar | Estado «En espera»; el aviso amarillo muestra el motivo |
| 5 | `resp.demo` | Agregar un comentario de tipo «Diagnóstico» con una foto | Aparece al final del seguimiento con autor, fecha y foto |
| 6 | `resp.demo` | Adjuntar `foto-grande-11mb.jpg` o `prueba.exe` en un comentario | Se rechaza y no se guarda nada |
| 7 | `soli.demo` | Abrir el ticket de la impresora 3D (resuelto) | Aviso «Solución aplicada» con los botones «Confirmar y cerrar» y «Reabrir» |
| 8 | `soli.demo` | Abrir el ticket del no-break (es de Ana) | Página «no encontrado» |
| 9 | Cualquiera | Abrir el no-break como administrador | Tiempos: atención 1 d 5 h, en espera 36 d 20 h (presupuesto y compra por separado) |
| 10 | `admin.demo` | Abrir el duplicado de la impresora | Muestra el vínculo al ticket principal, y el principal muestra a su duplicado |
