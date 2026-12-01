# Sistema de tickets de mantenimiento

MVP web para registrar y dar seguimiento a tickets de mantenimiento de
**Automatización y Software del Bajío**.

Stack: Python 3.13+, Flask, PostgreSQL 17, SQLAlchemy, Flask-Migrate y Docker Compose.

| Sprint | Objetivo | Estado |
|---|---|---|
| 1 | Acceso y usuarios (HU-01, HU-02, HU-03) | Terminado |
| 2 | Catálogos, registro y consulta de tickets (HU-04, HU-05, HU-06) | Terminado |
| 3 | Atención y seguimiento: asignación, estados y comentarios (HU-07, HU-08, HU-09) | Terminado |
| 4 | Cierre, historial y panel (HU-10, HU-11, HU-12) + inicio de sesión con correo | Terminado |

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

Se inicia sesión con el **correo**. Todos tienen la contraseña `Demo2026!`. Son datos ficticios (el dominio `.example` está reservado): no usar en producción.

| Correo | Rol | Estado |
|---|---|---|
| `admin.demo@bajio.example` | Administrador | Activo |
| `resp.demo@bajio.example` | Responsable de mantenimiento | Activo |
| `soli.demo@bajio.example` | Solicitante | Activo |
| `inactivo.demo@bajio.example` | Solicitante | Inactivo |

El mismo comando también crea 5 áreas, 6 categorías, 17 equipos (uno de ellos inactivo) y tickets de ejemplo con su seguimiento completo, tomados de los casos del brief: el no-break (espera por presupuesto y compra), la impresora 3D (resuelta), un duplicado, la PC sin video (cerrada sin solución) y un preventivo sin asignar. Se puede ejecutar varias veces sin duplicar datos.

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

## Despliegue en Render (Blueprint)

El archivo `render.yaml` crea la aplicación web y su base PostgreSQL 17.
Render genera `SECRET_KEY` y conecta `DATABASE_URL` solo; no hay que copiar
el archivo `.env`.

1. Subir los cambios a GitHub (incluido `render.yaml`).
2. En <https://dashboard.render.com>: **New + → Blueprint**, conectar el
   repositorio, elegir la rama y presionar **Apply**.
3. Esperar a que termine el primer despliegue. Al arrancar se aplican las
   migraciones (`flask db upgrade`).
4. Al arrancar se cargan los usuarios de demostración (`SEED_DEMO=true` en
   `render.yaml`): `admin.demo@bajio.example`, `resp.demo@bajio.example` y
   `soli.demo@bajio.example`, todos con la contraseña `Demo2026!`. Para un uso
   real, cambiar `SEED_DEMO` a `false` y crear el administrador desde el equipo
   local con la **External Database URL** de la base (Render → `mantenimiento-db`
   → **Connect**):

```bash
DATABASE_URL="<External Database URL>" flask crear-admin
```

Limitaciones del plan gratuito:

- La base de datos gratuita vence a los 30 días.
- La aplicación se suspende si no recibe visitas; la primera carga tarda.
- El disco no es permanente: las evidencias adjuntas se borran en cada
  despliegue o reinicio. Para conservarlas se necesita un plan con disco.

## Estructura

```
app/
  __init__.py         Fábrica de la aplicación (create_app)
  extensions.py       SQLAlchemy, migraciones, login y CSRF
  cli.py              Comandos: crear-admin, datos-demo
  auth/               HU-01 y HU-02: inicio de sesión, roles y permisos
  users/              HU-03: administración de usuarios
  catalogs/           HU-04: áreas y categorías
  equipment/          HU-04: equipos y periodicidad preventiva
  panel/              HU-12: panel, preventivos y exportación CSV
  tickets/            HU-05 a HU-11: registro, evidencias, consulta, permisos y seguimiento
                      (workflow.py: asignación, transiciones, comentarios y tiempos)
  common/             Errores de reglas compartidos
  main/               Página de inicio
  models/             Modelos de la base de datos
  templates/          Plantillas Jinja2
  static/css/         Estilos (colores de marca al inicio del archivo)
  static/fonts/       IBM Plex Sans (licencia OFL)
instance/evidencias/  Archivos adjuntos (no se suben a Git; en Docker es un volumen)
migrations/           Migraciones de la base de datos (Alembic)
tests/                Pruebas por historia de usuario
docs/sprint-N/        Decisiones, trazabilidad y registro de cada sprint
docker/initdb/        Script que crea la base de pruebas
```

## Comandos útiles

| Comando | Para qué |
|---|---|
| `flask db upgrade` | Aplicar migraciones pendientes |
| `flask db migrate -m "mensaje"` | Generar una migración después de cambiar un modelo |
| `flask crear-admin` | Crear un administrador (pide correo, nombre y contraseña segura) |
| `docker compose up -d db` | Encender la base de datos |
| `docker compose down` | Apagar los contenedores (los datos se conservan) |

**Nunca** usar `docker compose down -v`: borra el volumen con todos los datos.
