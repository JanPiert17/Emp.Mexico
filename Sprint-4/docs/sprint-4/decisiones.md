# Sprint 4: decisiones del equipo

Sprint 4, del 16 al 29 de noviembre de 2026. Historias: HU-10 Resolver, cerrar y reabrir; HU-11 Historial; HU-12 Panel. En este sprint también se cambia el inicio de sesión al correo electrónico y se refuerza la seguridad de las contraseñas, a pedido del equipo.

Cada decisión indica si es un **hecho** (lo dice el brief o la historia), una **interpretación** del equipo o un asunto **por validar** con la empresa.

## Acceso con correo y contraseñas seguras

| Decisión | Tipo |
|---|---|
| Se inicia sesión con el **correo electrónico** y ya no con el nombre de usuario. El usuario se conserva como identificador corto que se muestra en el sistema. | Interpretación (cambio pedido en este sprint) |
| El correo es obligatorio y único. Se guarda en minúsculas y sin espacios, así que `Ana@Bajio.MX` y `ana@bajio.mx` son el mismo. Se valida su formato (parte local, @ y dominio con extensión; sin espacios ni puntos dobles; máximo 254 caracteres). | Interpretación |
| Al migrar, las cuentas sin correo reciben uno provisional `<usuario>@bajio.example`, que el administrador debe cambiar por el real. | Interpretación |
| **Política de contraseñas:** de 8 a 128 caracteres, con mayúscula, minúscula, número y símbolo; sin espacios al inicio o al final; no puede ser una contraseña común ni contener el correo, el usuario o el nombre. La misma regla se aplica en los formularios, en la administración de usuarios y en el comando `crear-admin`. | Interpretación |
| **Hash:** solo se guarda el hash **scrypt** con sal aleatoria (Werkzeug), nunca la contraseña. Los hashes antiguos se actualizan solos a scrypt en el siguiente inicio de sesión. | Interpretación |
| **Bloqueo:** tras 5 intentos fallidos en 15 minutos, ese correo queda bloqueado 15 minutos. Se cuenta por correo escrito, exista o no la cuenta, para no revelar qué correos están registrados. El mensaje de error sigue siendo genérico («Correo o contraseña incorrectos»). | Interpretación |
| **Mi cuenta:** cada persona puede cambiar su contraseña; se le pide la actual y se cierran sus sesiones en otros equipos. Si la olvida, el administrador la restablece, porque el sistema no envía correos (no hay servidor de correo definido). | Interpretación / por validar |

## HU-10 Resolver, cerrar y nueva atención

| Decisión | Tipo |
|---|---|
| **Resolver** exige escribir la solución aplicada. **Cancelar** exige una justificación. | Hecho (criterio 1) |
| **Cerrar sin solución** exige la justificación y también **lo que se intentó**. Las dos quedan en el ticket y en el historial. | Hecho (criterio 3) |
| **Confirmar el cierre** lo hacen el solicitante o el administrador. El responsable no puede confirmar su propio trabajo. | Interpretación (criterio 2) |
| Un ticket cerrado, cerrado sin solución, cancelado o duplicado no admite cambios de estado, asignación, clasificación, comentarios, costos ni cambios de condición. | Hecho (criterio 4) |
| **Volvió a fallar:** de un ticket cerrado o cerrado sin solución se crea una **nueva atención relacionada**. Debe ser del mismo equipo y queda vinculada con el anterior en los dos sentidos. El ticket anterior no se reabre ni se modifica: solo registra en su historial que se abrió la nueva atención. | Hecho (criterio 5) + interpretación |
| **Reabrir** se mantiene solo para un ticket «Resuelto» que el solicitante todavía no confirma. Después del cierre se usa «Volvió a fallar». | Interpretación |
| **Costos:** el responsable o el administrador registran concepto, monto en pesos (MXN) y proveedor opcional. Los costos no se editan ni se borran y se muestran en el historial y con su total. El brief los pide en «Resolución». | Hecho (brief) + interpretación |
| Diagnóstico, actividades, pruebas y acuerdos se registran como comentarios con su tipo (Sprint 3), con evidencias. | Interpretación |

## HU-11 Historial

| Decisión | Tipo |
|---|---|
| Eventos que se conservan: registro, asignación, reasignación, clasificación, cada cambio de estado (con motivo), cambio de condición del equipo, duplicado vinculado, nueva atención, comentarios con su tipo y evidencias, y costos. | Hecho (criterio 1) + interpretación |
| Cada evento guarda la acción, la persona, la fecha y hora, el valor anterior y el nuevo, y el motivo. | Hecho (criterio 2) |
| No hay rutas para editar ni borrar. Además, un disparador de PostgreSQL rechaza `UPDATE` y `DELETE` en eventos, comentarios, evidencias y costos. | Hecho (criterio 3) |
| El historial está dentro del detalle del ticket, así que respeta los mismos permisos: quien no puede ver el ticket recibe «no encontrado». | Hecho (criterio 4) |
| El historial se muestra en orden cronológico, se puede filtrar (todo, solo cambios o solo comentarios) y se puede imprimir o guardar como PDF desde el navegador. | Interpretación |

## HU-12 Panel y exportación

| Decisión | Tipo |
|---|---|
| Ven el panel el **administrador** (todos los tickets) y el **responsable** (solo los que puede consultar). El solicitante no tiene panel: sus tickets están en «Inicio» y en «Tickets». | Interpretación (criterio 2) |
| **Filtros:** fechas de registro (desde y hasta, en hora de México), área, categoría del equipo, prioridad, tipo y responsable (incluye «sin asignar»). Todos los conteos y la exportación usan exactamente los mismos filtros. | Hecho (criterio 1) |
| **Indicadores:** pendientes (y cuántos son de prioridad alta o crítica), sin asignar, en atención, en espera, por confirmar, cerrados con solución, cerrados sin solución, tiempo promedio de resolución, tiempo total fuera de servicio y costo registrado. | Interpretación (criterio 3) |
| **Gráficas:** tickets por estado, pendientes por prioridad, registrados y cerrados por mes (6 meses), carga por responsable y tickets por área. Son barras simples hechas con CSS, sin librerías externas; cada barra muestra su número y las de dos series llevan leyenda. | Interpretación |
| **Preventivos:** próxima fecha = último preventivo cerrado + periodicidad. Si nunca se ha hecho, vence en la fecha «a partir del». Estados: **vencido** (la fecha ya pasó), **próximo** (vence en 14 días o menos), **en curso** (hay un preventivo abierto) y **al día**. Desde el panel se programa el preventivo con un clic. | Hecho (criterio 4) + interpretación / por validar |
| **CSV:** UTF-8 con BOM (Excel muestra bien los acentos), separado por comas. Tiene una fila por ticket con 20 columnas: folio, resumen, tipo, prioridad, estado, motivo de espera, equipo, área, personas, fechas, horas de atención, espera y fuera de servicio, costo total y tickets relacionados. Los textos que empiezan con `=`, `+`, `-` o `@` se protegen para que Excel no los tome como fórmulas. | Hecho (criterio 5) + interpretación |
| También se exporta el listado de tickets, con su vista y sus filtros, para cualquier usuario y solo con sus tickets visibles. | Interpretación |

## Interfaz

- **Inicio de sesión** en dos columnas: a un lado la marca y lo que hace el sistema, al otro el formulario con botón para mostrar la contraseña y aviso de mayúsculas activadas.
- **Panel de mantenimiento:** indicadores, gráficas y tabla de preventivos.
- **Navegación:** sección «Gestión» con el panel y opción «Mi cuenta» en el menú de usuario.
- **Detalles generales:**
  - Atajo `/` para buscar un folio.
  - Ícono de la pestaña del navegador.
  - Los estilos se actualizan solos sin tener que presionar Ctrl + F5.
  - Los requisitos de la contraseña se marcan mientras se escribe.
- Se revisaron todas las pantallas en celular (390 px): ninguna se desborda a lo ancho.

## Lo que el brief pide y queda fuera de los cuatro sprints

Esto se documenta para la entrega final. No se implementó porque las historias no lo pedían y no se autoriza ampliar el alcance sin aprobación.

| Pendiente | Origen | Propuesta |
|---|---|---|
| Importar el inventario XLSX depurado | Brief §6 «Equipos» y §9 | Comando `flask importar-inventario archivo.xlsx` cuando la empresa entregue el archivo |
| Respaldo y restauración | Brief §6 «Continuidad» y §8 (mensual y antes de cambios) | Comandos para respaldar la base y las evidencias con `pg_dump` y restaurarlas, y un manual |
| Manuales de instalación, respaldo y restauración, administración y usuario; sesión de capacitación | Brief §11 | Documentos a elaborar en la etapa de entrega |
| Logotipo y colores institucionales | Brief §8 | Los colores están en variables CSS y se cambian en un solo lugar cuando la empresa los entregue |
| Auditoría de acciones administrativas (usuarios y catálogos) | Brief §6 «Continuidad» | Registro de quién crea, edita o desactiva cuentas, áreas y equipos |
| Capacidades complementarias (§7): custodio actual de cada equipo, componentes electrónicos individuales, solicitudes de instalación o configuración, atención externa con proveedor, baja de equipos con historial, solicitudes de software o cuentas sin equipo | Brief §7 | Fase posterior, con aprobación de la empresa |
| Recuperar la contraseña por correo | Consecuencia del inicio con correo | Requiere un servidor de correo de la empresa |

## Preguntas para la empresa (mecanismo común)

1. ¿Qué dominio de correo usan (por ejemplo `@empresa.com.mx`)? ¿Conviene aceptar solo ese dominio?
2. ¿Están de acuerdo con la política de contraseñas y con el bloqueo de 15 minutos?
3. ¿Los preventivos «próximos» deben avisarse con 14 días de anticipación o con otro plazo?
4. ¿Qué columnas necesita su hoja de cálculo para la exportación?
5. ¿Quién más, además del encargado de TI, debe ver el panel?
