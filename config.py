"""Configuración de la aplicación.

Todos los valores sensibles se leen del archivo .env (ver .env.example).
"""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_bool(name, default="false"):
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "si", "sí"}


def _database_url(database):
    """Arma la URL de PostgreSQL con los datos POSTGRES_* del archivo .env.

    Así la contraseña se escribe una sola vez. URL.create codifica los
    caracteres especiales de la contraseña (@, :, /, etc.).
    """
    if not os.getenv("POSTGRES_PASSWORD"):
        return None
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "mant_user"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5433")),
        database=database,
    ).render_as_string(hide_password=False)


def _normalize_url(url):
    """Ajusta una DATABASE_URL externa (por ejemplo, la que entrega Render).

    Render la entrega como postgres:// o postgresql://, y SQLAlchemy usaría
    psycopg2, que no está instalado. Se indica el driver psycopg (versión 3).
    """
    if not url:
        return None
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DB_NAME = os.getenv("POSTGRES_DB", "mantenimiento")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    # DATABASE_URL es opcional: si no existe se arma con los datos POSTGRES_*
    SQLALCHEMY_DATABASE_URI = _normalize_url(os.getenv("DATABASE_URL")) or _database_url(DB_NAME)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Zona horaria en la que se muestran las fechas (requisito de la empresa)
    APP_TIMEZONE = "America/Mexico_City"

    # Sesión: cookie protegida y expiración por inactividad
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE")
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=int(os.getenv("SESSION_MINUTES", "30")))

    # Evidencias: máximo 10 MB por archivo y 5 archivos por ticket
    MAX_FILE_SIZE = 10 * 1024 * 1024
    MAX_FILES_PER_UPLOAD = 5
    MAX_CONTENT_LENGTH = MAX_FILES_PER_UPLOAD * MAX_FILE_SIZE + 1024 * 1024
    # Carpeta privada de evidencias (fuera de /static: nadie la abre sin permiso)
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "instance" / "evidencias"))


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "clave-solo-para-pruebas"
    # Base exclusiva para pruebas: <POSTGRES_DB>_test (la crea Docker)
    SQLALCHEMY_DATABASE_URI = _normalize_url(os.getenv("TEST_DATABASE_URL")) or _database_url(f"{DB_NAME}_test")
    WTF_CSRF_ENABLED = False
    UPLOAD_FOLDER = os.getenv("TEST_UPLOAD_FOLDER", str(BASE_DIR / "instance" / "evidencias-pruebas"))
