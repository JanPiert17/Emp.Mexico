# Sprint 3: decisiones del equipo

Sprint 3, del 2 al 15 de noviembre de 2026. Historias: HU-07 Clasificación y asignación, HU-08 Estados del ticket y HU-09 Comentarios.

Cada decisión indica si es un **hecho** (lo dice el brief o la historia), una **interpretación** del equipo o un asunto **por validar** con la empresa.

## Participación en un ticket

| Papel | Quién es | Qué puede hacer |
|---|---|---|
| Administrador (encargado de TI) | Rol administrador | Ver todo, clasificar, asignar y reasignar, y hacer cualquier transición válida |
| Responsable actual | La persona asignada | Atender, poner en espera, resolver, cerrar sin solución, marcar duplicado y comentar |
| Solicitante | Quien registró el ticket | Cancelar antes de que empiece la atención, confirmar el cierre o reabrir, y comentar |
| Responsable anterior | Quien estuvo asignado antes | Solo consultar el ticket (conserva el historial de su trabajo) |

Las personas encargadas de las áreas pueden cambiar con frecuencia (hecho del brief). Por eso, quien deja de ser responsable conserva la consulta, pero ya no actúa sobre el ticket (interpretación).

## HU-07 Clasificación y asignación

| Decisión | Tipo |
|---|---|
| Clasificar es revisar el **tipo** (correctivo o preventivo) y la **prioridad** que propuso el solicitante. La condición del equipo se actualiza aparte. | Interpretación |
| Solo el administrador clasifica, asigna y reasigna (permiso `tickets.asignar`). | Interpretación / por validar |
| Puede ser responsable cualquier cuenta **activa** con rol responsable o administrador. Un solicitante no puede quedar asignado. | Interpretación |
| La primera asignación pasa el ticket de «Abierto» a «Asignado». La nota es opcional. | Interpretación |
| **Reasignar exige un motivo** de al menos 10 caracteres. No se puede reasignar a la misma persona. | Hecho (criterio 3) + interpretación |
| Se puede reasignar mientras el ticket está abierto, asignado, en atención o en espera. El estado no cambia al reasignar. | Interpretación |
| Cada asignación, reasignación o clasificación guarda quién la hizo, cuándo, el valor anterior, el nuevo y el motivo. | Hecho (criterio 4) |
| Si dos personas editan a la vez, el formulario envía el estado que la persona estaba viendo. Si el ticket cambió mientras tanto, se rechaza y se pide revisar. Además, la fila del ticket se bloquea mientras se modifica. | Interpretación |

## HU-08 Estados y transiciones

| Desde | Hacia | Quién | ¿Motivo? |
|---|---|---|---|
| Abierto | Asignado | Administrador (al asignar) | No |
| Abierto | Cancelado | Administrador, solicitante | Sí (justificación) |
| Abierto | Duplicado | Administrador | Sí + folio principal |
| Asignado | En atención | Responsable, administrador | No |
| Asignado | En espera | Responsable, administrador | Sí + qué se espera |
| Asignado | Duplicado | Responsable, administrador | Sí + folio principal |
| Asignado | Cancelado | Administrador, solicitante | Sí (justificación) |
| En atención | Resuelto | Responsable, administrador | Sí (solución aplicada) |
| En atención | En espera | Responsable, administrador | Sí + qué se espera |
| En atención | Cerrado sin solución | Responsable, administrador | Sí |
| En espera | En atención | Responsable, administrador | No |
| En espera | Cerrado sin solución | Responsable, administrador | Sí |
| En espera | Cancelado | Administrador | Sí (justificación) |
| Resuelto | Cerrado | Solicitante, administrador | No |
| Resuelto | En atención (reabrir) | Solicitante, responsable, administrador | Sí |

- **Estados finales:** cerrado, cerrado sin solución, cancelado y duplicado. Ya no admiten cambios, asignaciones ni comentarios (interpretación).
- **Resuelto no es cerrado.** El solicitante confirma que el problema quedó resuelto, o reabre el ticket si sigue fallando. Si el solicitante no responde, el administrador puede cerrarlo (interpretación / por validar).
- **Motivos de espera:** presupuesto, refacciones o compra, servicio técnico externo, disponibilidad del equipo y otro. Salen de los casos del brief (no-break y PC sin video). Una espera no pasa directo a otra: se reanuda y se vuelve a pausar con el nuevo motivo, así cada espera queda medida por separado (interpretación).
- **Duplicado:** se indica el folio del ticket que continúa la atención. No puede ser el mismo ticket, ni uno cancelado o duplicado, ni uno que la persona no pueda consultar. El ticket principal registra el vínculo en su seguimiento y muestra sus duplicados (hecho, criterio 4).
- **Cancelación, cierre sin solución y solución aplicada** se guardan en el ticket (`closure_note`) y en el evento del historial (hecho, criterio 4).
- **Transición no permitida:** se rechaza con un mensaje, se deshace todo y el ticket queda exactamente igual (criterio 2). Las pantallas solo muestran los botones que la persona puede usar, pero la regla se revisa siempre en el servidor.

### Tiempos (criterio 5)

- Cada evento guarda el estado anterior y el nuevo, y la condición del equipo anterior y la nueva. Con eso se calculan los tiempos sin depender de campos que se sobrescriben (interpretación).
- **Tiempo de atención:** suma de los periodos «En atención».
- **Tiempo en espera:** suma de los periodos «En espera», desglosada por motivo.
- **Tiempo sin asignar:** periodo «Abierto».
- **Tiempo fuera de servicio:** suma de los periodos en que el equipo estuvo «Fuera de servicio». Empieza cuando se detectó la falla, si se indicó, o al registrar el ticket. Termina cuando la condición cambia o el ticket se cierra. La operación limitada se mide aparte.
- Se cuenta tiempo de calendario, no horario laboral (interpretación / por validar). Mientras el ticket está abierto, el último periodo llega hasta el momento de la consulta.
- El detalle muestra una barra con la distribución del tiempo por estado y los totales.

## HU-09 Comentarios

| Decisión | Tipo |
|---|---|
| Comentan el solicitante, el responsable actual y el administrador, mientras el ticket no esté en un estado final. | Interpretación |
| Un comentario tiene texto obligatorio (3 a 4000 caracteres), un **tipo** (nota, diagnóstico, actividad realizada, prueba o acuerdo) y, opcionalmente, evidencias. Los tipos responden a lo que pide conservar el brief: diagnóstico, actividad, prueba y acuerdos. | Interpretación |
| El autor y la fecha los pone el servidor; se ignoran aunque se envíen en el formulario. | Hecho (criterio 2) |
| **Nada del historial se modifica.** No existen rutas para editar ni borrar. Además, un disparador de PostgreSQL rechaza cualquier `UPDATE` o `DELETE` sobre eventos, comentarios y evidencias. | Hecho (criterio 2) + interpretación |
| El **seguimiento** muestra eventos y comentarios mezclados en orden cronológico, del más antiguo al más reciente, con la caja para comentar al final. | Hecho (criterio 3) |
| Las evidencias de los comentarios usan las mismas reglas del Sprint 2: JPG, PNG, WEBP o PDF; 10 MB por archivo; 5 por comentario; tipo revisado por contenido; descarga solo para quien puede ver el ticket. | Hecho (criterio 4) |
| Si un archivo no es válido, no se guarda ni el comentario ni ningún archivo. | Interpretación |

## Interfaz

- **Detalle del ticket:**
  - Encabezado con las acciones disponibles. La principal va primero y las que cierran el ticket, al final.
  - Un aviso según la situación: sin responsable, en espera, resuelto por confirmar, duplicado, cancelado o cerrado.
  - Seguimiento cronológico y caja para comentar.
  - Tarjetas de responsable, tiempos, equipo y detalles.
  - Las acciones que piden datos se abren en una ventana. Si hay un error, la ventana vuelve a abrirse con lo escrito y el cursor en el campo que hay que corregir.
- **Inicio:** indicadores por rol (por ejemplo, el administrador ve los tickets sin asignar) y la lista «Para atender», ordenada por prioridad, con el siguiente paso de cada ticket.
- **Listado:** pestañas con contador (Activos, Sin asignar, Asignados a mí, En espera, Por confirmar, Cerrados y Todos). Los tickets en espera muestran su motivo.
- **Datos de demostración:** reproducen los casos del brief: el no-break con espera por presupuesto y por compra, la impresora 3D resuelta, un duplicado, la PC sin video cerrada sin solución y un preventivo sin asignar.

## Preguntas para la empresa (mecanismo común)

1. ¿Quién más, además del encargado de TI, puede asignar y reasignar tickets?
2. ¿Los tiempos deben contarse en horario laboral o en tiempo de calendario?
3. Si el solicitante no confirma un ticket resuelto, ¿después de cuántos días se cierra?
4. ¿Los motivos de espera propuestos cubren sus casos reales?
5. ¿Un solicitante puede cancelar su ticket después de que empezó la atención?
