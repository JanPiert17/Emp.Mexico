# Sistema de tickets de mantenimiento

MVP web para registrar y dar seguimiento a tickets de mantenimiento de
**Automatización y Software del Bajío**.

Stack: Python 3.13+, Flask, PostgreSQL 17, SQLAlchemy, Flask-Migrate y Docker Compose.

| Sprint | Objetivo | Estado |
|---|---|---|
| 1 | Acceso y usuarios (HU-01, HU-02, HU-03) | Terminado |

## Requisitos

- Python 3.13 o superior
- Git
- Docker Desktop (con Docker Compose)

En Windows, todos los comandos se ejecutan en **Git Bash** (por ejemplo, la
terminal de VS Code con el perfil Git Bash).

## Puesta en marcha para desarrollo

```bash
# 1. Entorno virtual y dependencias
python -m venv .venv
source .venv/Scripts/activate        # en Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt

# 2. Configuración local
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Abre `.env`, pega la clave generada en `SECRET_KEY` y cambia
`POSTGRES_PASSWORD` por una contraseña propia. La aplicación arma la conexión
a la base con esos datos.

```bash
# 3. Base de datos (PostgreSQL en el puerto 5433 del equipo)
docker compose up -d db
docker ps                             # debe decir (healthy)

# 4. Tablas y primer administrador
flask db upgrade
flask crear-admin
flask datos-demo                      # opcional: usuarios ficticios de prueba

# 5. Ejecutar
python run.py
```

Abrir <http://127.0.0.1:5000>.

### Usuarios de demostración (`flask datos-demo`)

Todos con la contraseña `Demo2026!`. Son datos ficticios: no usar en producción.

| Usuario | Rol | Estado |
|---|---|---|
| `admin.demo` | Administrador | Activo |
| `resp.demo` | Responsable de mantenimiento | Activo |
| `soli.demo` | Solicitante | Activo |
| `inactivo.demo` | Solicitante | Inactivo |

## Pruebas automáticas

Usan la base `mantenimiento_test`, que se crea sola la primera vez que se
levanta el contenedor de PostgreSQL y se vacía en cada ejecución.

```bash
python -m pytest
```

## Ejecutar todo con Docker

Así se instalará en el servidor de la empresa: la aplicación corre con
Gunicorn y aplica las migraciones al arrancar.

```bash
docker compose up -d --build
docker compose exec web flask crear-admin
```

Abrir <http://localhost:8000>.

## Estructura

```
app/
  __init__.py         Fábrica de la aplicación (create_app)
  extensions.py       SQLAlchemy, migraciones, login y CSRF
  cli.py              Comandos: crear-admin, datos-demo
  auth/               HU-01 y HU-02: inicio de sesión, roles y permisos
  users/              HU-03: administración de usuarios
  main/               Página de inicio
  models/             Modelos de la base de datos
  templates/          Plantillas Jinja2
  static/css/         Estilos (colores de marca al inicio del archivo)
migrations/           Migraciones de la base de datos (Alembic)
tests/                Pruebas por historia de usuario
docs/sprint-1/        Decisiones, trazabilidad y registro del sprint
docker/initdb/        Script que crea la base de pruebas
```

## Comandos útiles

| Comando | Para qué |
|---|---|
| `flask db upgrade` | Aplicar migraciones pendientes |
| `flask db migrate -m "mensaje"` | Generar una migración después de cambiar un modelo |
| `flask crear-admin` | Crear un administrador |
| `docker compose up -d db` | Encender la base de datos |
| `docker compose down` | Apagar los contenedores (los datos se conservan) |

**Nunca** usar `docker compose down -v`: borra el volumen con todos los datos.
