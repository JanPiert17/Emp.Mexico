# Sprint 1: decisiones del equipo

**Sprint:** Acceso y usuarios · **Historias:** HU-01, HU-02, HU-03

Cada decisión indica si es un **hecho** del brief o las historias, o una
**interpretación** del equipo que podría requerir validación de la empresa.

## Actores y roles

| Rol | Responsabilidad | Permisos en el Sprint 1 |
|---|---|---|
| Administrador | Gestiona cuentas y configuración del sistema | Gestionar usuarios |
| Responsable de mantenimiento | Atiende los tickets que tiene asignados | Acceso a su panel |
| Solicitante | Reporta fallas y consulta sus tickets | Acceso a su panel |

- **Hecho:** las cuentas las crea un administrador (brief, sección 8).
- **Hecho:** participan solicitantes, responsables y personal administrador (HU-02).
- **Interpretación:** un usuario tiene un solo rol a la vez.
- Los permisos de tickets y equipos se agregarán a `ROLE_PERMISSIONS` en los
  siguientes sprints. Los permisos están en un solo archivo
  (`app/auth/permissions.py`), así que cambiarlos no exige tocar las rutas.

### Participación en tickets (para el Sprint 2)

La autorización combinará **rol** y **participación**:

- El solicitante consulta los tickets que reportó.
- El responsable consulta y actualiza los tickets que tiene asignados.
- El administrador consulta todos.

La participación se representará con las columnas `reporter_id` y
`assignee_id` del ticket. La reasignación quedará en el historial, que no se
borra (requisito "sin perder el historial" del brief).

## Datos de la cuenta

| Dato | Obligatorio | Regla |
|---|---|---|
| Usuario | Sí | 3–50 caracteres: letras, números, `.`, `-`, `_`. Se guarda en minúsculas. Único |
| Nombre completo | Sí | 3–120 caracteres |
| Rol | Sí | Uno de los tres roles; también lo valida la base (`CHECK`) |
| Contraseña | Sí | 8–128 caracteres, con al menos una letra y un número. Se guarda solo el hash |
| Estado | Sí | Activa o inactiva. Las cuentas nuevas quedan activas |
| Correo | No | Formato válido. Único si se captura |
| Área | No | Texto libre (en un sprint posterior podría ser un catálogo) |

## Autenticación (HU-01)

- **Mensaje único** ante credenciales inválidas: "Usuario o contraseña
  incorrectos". Además, cuando el usuario no existe igual se calcula un hash,
  para que el tiempo de respuesta no delate qué usuarios existen.
- **Cuenta inactiva:** se informa "Tu cuenta está desactivada" **solo si la
  contraseña es correcta**. Así la persona sabe a quién acudir, sin revelar
  nada a quien no conoce la contraseña. *(Interpretación: validar con la empresa.)*
- **Sesión:**
  - se limpia al iniciar sesión (evita reutilizar una sesión anterior);
  - expira tras 30 minutos sin actividad (configurable con `SESSION_MINUTES`);
  - la cookie es `HttpOnly` y `SameSite=Lax`, y `Secure` cuando haya HTTPS;
  - las páginas protegidas se envían con `Cache-Control: no-store`, para que
    el botón "atrás" no las muestre después de cerrar sesión.
- **Cierre de sesión** solo por `POST` con token CSRF, para que un enlace
  externo no pueda cerrar la sesión de alguien.
- Después de iniciar sesión solo se redirige a rutas internas (`next`).

## Autorización (HU-02)

- Cada ruta protegida declara su permiso con `@permission_required(...)`. La
  regla se revisa **antes** de ejecutar la vista, así que una operación
  rechazada no modifica datos, aunque se llame directamente a la URL o se
  envíe el formulario con otra herramienta.
- Sin sesión, la petición redirige al inicio de sesión. Con sesión pero sin
  permiso, responde **403**.
- El usuario se vuelve a cargar de la base en cada petición: si lo
  desactivan o le cambian el rol, el cambio aplica **en su siguiente clic**,
  no hasta que cierre sesión.
- Todos los formularios llevan token CSRF.

## Usuarios y roles (HU-03)

- **Las cuentas no se eliminan, se desactivan.** Una cuenta con actividad
  registrada debe seguir apareciendo en el historial de los tickets
  (requisito de continuidad del brief).
- Usuario y correo no se repiten, sin importar mayúsculas. Lo valida la
  aplicación y también la base de datos (índice único).
- El administrador **no puede desactivarse ni cambiarse el rol a sí mismo**.
- Siempre debe quedar **al menos un administrador activo**.
- Al desactivar una cuenta o restablecer su contraseña se cierran sus
  sesiones abiertas (campo `session_version`).
- El primer administrador se crea con `flask crear-admin`: no hay usuarios ni
  contraseñas escritos en el código.

## Requisitos no funcionales del sprint

| Requisito | Cómo se cumple |
|---|---|
| Interfaz en español | Todas las pantallas y mensajes |
| Zona horaria de México | Fechas guardadas en UTC y mostradas en `America/Mexico_City` |
| Instalación reproducible | Docker Compose + migraciones (`flask db upgrade`) |
| Contraseñas protegidas | Hash con `werkzeug.security` (scrypt) |
| Navegadores | HTML y CSS estándar, sin dependencias externas (Chrome, Firefox, Brave) |

## Preguntas para la empresa (mecanismo común)

1. ¿Es aceptable avisar "cuenta desactivada" cuando la contraseña es correcta?
2. ¿Las áreas son una lista fija? ¿Cuáles?
3. ¿Se requiere que cada usuario pueda cambiar su propia contraseña?
4. ¿Hay una política de contraseñas institucional?
5. ¿Cuáles son el logotipo y los colores institucionales? (Los colores están
   centralizados al inicio de `app/static/css/styles.css`.)
