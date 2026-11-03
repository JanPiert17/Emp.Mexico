# Sprint 1: trazabilidad

Relación entre cada criterio de aceptación, el código que lo implementa y la
prueba automática que lo demuestra. Todas las pruebas se ejecutan con
`python -m pytest` contra PostgreSQL.

## HU-01 Autenticación

| Criterio | Código | Prueba (`tests/test_hu01_autenticacion.py`) |
|---|---|---|
| 1. Usuario activo con credenciales válidas inicia sesión | `auth/services.py::authenticate`, `auth/routes.py::login` | `test_usuario_activo_inicia_sesion`, `test_usuario_no_distingue_mayusculas_ni_espacios` |
| 2. Credenciales inválidas no revelan qué dato falló | `auth/routes.py::INVALID_CREDENTIALS` | `test_contrasena_incorrecta_muestra_mensaje_generico`, `test_usuario_inexistente_muestra_el_mismo_mensaje`, `test_cuenta_inactiva_con_clave_incorrecta_no_revela_su_estado` |
| 3. Cuenta inactiva no inicia sesión | `auth/services.py::authenticate` | `test_cuenta_inactiva_no_inicia_sesion` |
| 4. Al cerrar sesión se pierde el acceso | `auth/routes.py::logout` | `test_cerrar_sesion_quita_el_acceso`, `test_cerrar_sesion_solo_acepta_post`, `test_paginas_protegidas_no_se_guardan_en_cache` |
| Refinado: rutas protegidas exigen sesión | `@login_required` | `test_paginas_protegidas_redirigen_al_login` |
| Refinado: redirección solo interna | `auth/routes.py::_safe_next_url` | `test_redireccion_posterior_solo_a_rutas_internas` |

## HU-02 Autorización por rol

| Criterio | Código | Prueba (`tests/test_hu02_autorizacion.py`) |
|---|---|---|
| 1. La persona autorizada realiza sus acciones | `auth/permissions.py`, `auth/decorators.py` | `test_administrador_accede_a_usuarios`, `test_menu_muestra_usuarios_solo_al_administrador` |
| 2. Sin permiso no consulta ni modifica | `@permission_required` | `test_sin_permiso_no_consulta_usuarios` |
| 3. Operación no autorizada no altera datos | `@permission_required` (se evalúa antes de la vista) | `test_crear_usuario_sin_permiso_no_altera_datos`, `test_desactivar_sin_permiso_no_altera_datos`, `test_cambiar_rol_sin_permiso_no_altera_datos`, `test_cambiar_contrasena_ajena_sin_permiso_no_altera_datos` |
| 4. Las reglas aplican con acceso directo | `@permission_required`, CSRF | `test_acceso_directo_sin_sesion_no_altera_datos`, `test_permiso_retirado_se_aplica_de_inmediato`, `test_formularios_exigen_token_csrf_en_produccion` |

## HU-03 Usuarios y roles

| Criterio | Código | Prueba (`tests/test_hu03_usuarios.py`) |
|---|---|---|
| 1. El administrador registra y actualiza usuarios | `users/services.py::create_user`, `update_user` | `test_administrador_registra_usuario`, `test_usuario_creado_puede_iniciar_sesion`, `test_administrador_actualiza_usuario`, `test_validaciones_del_formulario` |
| 2. No hay identificadores duplicados | `users/services.py::_check_unique`, índice único | `test_no_permite_usuario_duplicado_sin_importar_mayusculas`, `test_no_permite_correo_duplicado`, `test_editar_no_permite_tomar_usuario_existente` |
| 3. Activar o desactivar cuentas | `users/services.py::set_active` | `test_administrador_desactiva_y_activa_cuenta` |
| 4. Cuenta inactiva no inicia sesión | `auth/services.py`, `load_user` | `test_cuenta_desactivada_no_inicia_sesion`, `test_desactivar_cierra_la_sesion_abierta` |
| Refinado: las cuentas no se eliminan | Sin ruta de eliminación | `test_las_cuentas_no_se_eliminan` |
| Refinado: protección del administrador | `users/services.py::_ensure_admin_remains` | `test_administrador_no_puede_desactivarse_a_si_mismo`, `test_administrador_no_puede_cambiar_su_propio_rol`, `test_siempre_queda_un_administrador_activo` |
| Refinado: cambio de contraseña cierra sesiones | `users/services.py::reset_password` | `test_restablecer_contrasena_cierra_sesiones` |
| Refinado: búsqueda y filtros | `users/routes.py::list_users` | `test_listado_filtra_por_rol_estado_y_texto` |

## Resultado de la ejecución

```
42 passed
```

## Demostración sugerida para la Sprint Review

1. Entrar con `soli.demo` → ver su panel sin la opción "Usuarios".
2. Escribir `/usuarios` en la barra de direcciones → página 403.
3. Entrar con una contraseña incorrecta y con un usuario que no existe → mismo mensaje.
4. Intentar entrar con `inactivo.demo` → no entra.
5. Entrar con `admin.demo` → crear un usuario, intentar repetirlo (rechazado), editarlo y desactivarlo.
6. Con el usuario desactivado abierto en otro navegador → al dar clic queda fuera.
7. Cerrar sesión y usar el botón "atrás" → no se muestran datos.
