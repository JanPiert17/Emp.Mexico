# Sprint 4: trazabilidad

Esta tabla relaciona cada criterio de aceptación con el código que lo implementa y con la prueba automática que lo demuestra. Hay **274 pruebas** en total (`python -m pytest`, contra PostgreSQL); 96 son nuevas de este sprint.

## Acceso con correo y contraseñas (cambio del sprint)

| Requisito | Código | Prueba (`tests/test_acceso_correo.py`) |
|---|---|---|
| Iniciar sesión con correo; mayúsculas y espacios no importan | `auth/services.py::authenticate`, `auth/forms.py::LoginForm` | `test_correo_no_distingue_mayusculas_ni_espacios` (HU-01), `test_ya_no_se_inicia_sesion_con_el_usuario` |
| Validar el formato del correo | `auth/credentials.py::email_problem` | `test_correos_validos` (3), `test_correos_invalidos` (10), `test_login_con_correo_mal_escrito_no_consulta_la_base`, `test_correo_obligatorio_al_crear_usuario` |
| Política de contraseñas | `credentials.py::password_problems` | `test_politica_de_contrasenas` (8), `test_la_contrasena_no_puede_contener_datos_personales`, `test_administrador_no_puede_poner_contrasena_debil` |
| Solo se guarda el hash scrypt con sal | `credentials.py::hash_password`, `User.set_password` | `test_solo_se_guarda_el_hash_scrypt`, `test_dos_cuentas_con_la_misma_clave_tienen_hash_distinto`, `test_hash_antiguo_se_actualiza_al_iniciar_sesion` |
| Bloqueo tras 5 intentos sin revelar cuentas | `LoginAttempt`, `_register_failure` | `test_cinco_intentos_fallidos_bloquean_el_correo`, `test_el_bloqueo_no_revela_si_la_cuenta_existe`, `test_el_bloqueo_vence_a_los_15_minutos`, `test_inicio_correcto_reinicia_el_contador`, `test_mensaje_generico_se_mantiene` |
| Cambiar la propia contraseña | `auth/routes.py::account` | `test_cambiar_mi_contrasena`, `test_cambiar_contrasena_cierra_otras_sesiones`, `test_cambio_de_contrasena_invalido` (3) |
| Comandos de instalación | `cli.py` | `tests/test_comandos.py` (6) |

## HU-10 Resolver, cerrar y reabrir

| Criterio | Código | Prueba (`tests/test_hu10_cierre.py`) |
|---|---|---|
| 1. Solución o justificación según corresponda | `workflow.change_status` (`needs_reason`) | `test_resolver_exige_la_solucion`, `test_cancelar_exige_justificacion` |
| 2. Una persona autorizada confirma el cierre | `TRANSITIONS[RESOLVED]` | `test_confirmar_el_cierre` (4 casos) |
| 3. Cierre sin solución con justificación y lo intentado | `needs_attempts`, `Ticket.attempts_note` | `test_cierre_sin_solucion_exige_lo_que_se_intento`, `test_cierre_sin_solucion_conserva_justificacion_e_intentos` |
| 4. Un ticket cerrado no admite cambios ordinarios | `TicketStatus.FINAL` en todo el flujo | `test_ticket_cerrado_no_admite_cambios` |
| 5. Nueva atención relacionada si reaparece | `services.create_ticket` (`previous_folio`), `can_follow_up` | `test_nueva_atencion_relacionada` (2), `test_nueva_atencion_debe_ser_del_mismo_equipo`, `test_no_hay_nueva_atencion_de_un_ticket_abierto_o_ajeno`, `test_reabrir_antes_de_confirmar_sigue_disponible` |
| Refinado: costos de la atención | `workflow.add_cost`, `TicketCost` | `test_registrar_costo`, `test_monto_invalido_se_rechaza` (5), `test_solicitante_no_registra_costos`, `test_costos_no_se_pueden_modificar` |

## HU-11 Historial

| Criterio | Código | Prueba (`tests/test_hu11_historial.py`) |
|---|---|---|
| 1. Muestra los eventos relevantes | `workflow.timeline` | `test_historial_reconstruye_el_recorrido_completo` |
| 2. Acción, momento y persona | `TicketEvent`, `TicketComment`, `TicketCost` | `test_cada_evento_tiene_accion_fecha_y_persona` |
| 3. No se edita ni se elimina | Sin rutas de edición + disparador `historial_inalterable` | `test_no_existen_rutas_para_editar_el_historial`, `test_la_base_rechaza_modificar_o_borrar` (3 tablas); también `test_hu09_comentarios.py::test_la_base_impide_modificar_el_historial` |
| 4. Respeta los permisos de consulta | `get_visible_ticket_or_404` | `test_historial_respeta_permisos` (4 roles), `test_historial_se_puede_filtrar_e_imprimir` |

## HU-12 Panel

| Criterio | Código | Prueba (`tests/test_hu12_panel.py`) |
|---|---|---|
| 1. Los conteos coinciden con los filtros | `panel/services.py::filtered_query`, `summary` | `test_conteos_del_administrador`, `test_conteos_coinciden_con_los_filtros` (4), `test_filtro_por_fechas`, `test_csv_tiene_las_mismas_filas_que_el_panel` |
| 2. Panel y exportación respetan permisos | `visible_tickets_query`, permiso `panel.consultar` | `test_responsable_solo_cuenta_lo_que_puede_ver`, `test_solicitante_no_entra_al_panel`, `test_exportar_listado_solo_trae_tickets_visibles`, `test_sin_sesion_no_exporta` |
| 3. Distingue las situaciones principales | `templates/panel/index.html` | `test_panel_muestra_las_situaciones` |
| 4. Preventivos próximos y vencidos | `preventive_status`, `add_period` | `test_preventivo_vencido_proximo_y_al_dia`, `test_preventivo_cerrado_reinicia_el_conteo`, `test_suma_de_meses_respeta_fin_de_mes`, `test_panel_muestra_preventivos` |
| 5. Exportación CSV | `export_csv` | `test_csv_columnas_y_valores`, `test_csv_evita_formulas` |

## Migración

`migrations/versions/f20dabcd536d_sprint_4_correo_costos_y_nueva_atencion.py`:

- Hace obligatorio el correo y completa los que falten.
- Crea las tablas `login_attempts` y `ticket_costs`, con el disparador que impide modificar los costos.
- Agrega a `tickets` las columnas `attempts_note` y `previous_ticket_id`.

Se probó en los dos sentidos (`upgrade` y `downgrade`).

## Pruebas manuales (Sprint Review)

Primero ejecuta `flask db upgrade` y `flask datos-demo`. Las cuentas de demostración son `admin.demo@bajio.example`, `resp.demo@bajio.example` y `soli.demo@bajio.example`, todas con la contraseña `Demo2026!`.

| # | Paso | Resultado esperado |
|---|---|---|
| 1 | Iniciar sesión escribiendo el correo en mayúsculas | Entra igual |
| 2 | Escribir mal la contraseña 5 veces | El sexto intento dice que esperes 15 minutos |
| 3 | En «Mi cuenta», escribir una contraseña débil | Los requisitos se marcan en verde al cumplirse; si falta alguno, no se guarda |
| 4 | Como administrador, abrir **Panel** y filtrar por área | Indicadores, gráficas y preventivos cambian; «Exportar CSV» descarga los mismos tickets |
| 5 | Abrir el CSV en Excel | Acentos correctos y una fila por ticket |
| 6 | Como responsable, abrir el panel | Solo cuenta sus tickets |
| 7 | En un ticket en atención, «Registrar» un costo | Aparece en el historial y en el total |
| 8 | «Cerrar sin solución» sin escribir lo que se intentó | Se rechaza |
| 9 | En un ticket cerrado, pulsar «Volvió a fallar» | Se crea la nueva atención vinculada; el anterior registra el vínculo |
| 10 | En el historial, usar los filtros Cambios / Comentarios y «Imprimir» | Filtra y abre la vista de impresión |
