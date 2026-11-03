"""Almacenamiento seguro de evidencias (HU-05, criterio 5).

- Solo se aceptan imágenes JPG, PNG o WEBP y documentos PDF.
- El tipo se comprueba por el contenido real del archivo, no solo por la
  extensión, para evitar que se suba otra cosa renombrada.
- Cada archivo pesa máximo 10 MB.
- Se guarda con un nombre aleatorio, fuera de la carpeta pública.
"""

import os
import secrets
from pathlib import Path

from flask import current_app
from werkzeug.utils import secure_filename

from app.common.errors import RuleError

ALLOWED = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "pdf": "application/pdf",
}
ALLOWED_LABEL = "JPG, PNG, WEBP o PDF"


def _detect_type(head):
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def upload_folder():
    folder = Path(current_app.config["UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def selected_files(files):
    """Ignora los campos de archivo que llegan vacíos."""
    return [file for file in files if file and file.filename]


def validate_files(files):
    """Revisa todos los archivos antes de guardar cualquiera."""
    max_size = current_app.config["MAX_FILE_SIZE"]
    max_files = current_app.config["MAX_FILES_PER_UPLOAD"]
    if len(files) > max_files:
        raise RuleError(f"Puedes adjuntar máximo {max_files} archivos.", "evidence")

    checked = []
    for file in files:
        name = file.filename
        extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if extension not in ALLOWED:
            raise RuleError(f"«{name}» no es un tipo permitido. Usa {ALLOWED_LABEL}.", "evidence")

        file.stream.seek(0, os.SEEK_END)
        size = file.stream.tell()
        file.stream.seek(0)
        if size == 0:
            raise RuleError(f"«{name}» está vacío.", "evidence")
        if size > max_size:
            raise RuleError(f"«{name}» pesa más de {max_size // (1024 * 1024)} MB.", "evidence")

        content_type = _detect_type(file.stream.read(16))
        file.stream.seek(0)
        if content_type is None or content_type != ALLOWED[extension]:
            raise RuleError(f"El contenido de «{name}» no corresponde a un archivo {extension.upper()}.", "evidence")

        checked.append((file, extension, content_type, size))
    return checked


def store(checked_files):
    """Guarda los archivos ya validados. Devuelve los datos para la base y
    las rutas escritas (para borrarlas si la base de datos falla)."""
    folder = upload_folder()
    stored, paths = [], []
    for file, extension, content_type, size in checked_files:
        stored_name = f"{secrets.token_hex(16)}.{extension}"
        path = folder / stored_name
        file.save(path)
        paths.append(path)
        original = secure_filename(file.filename) or f"evidencia.{extension}"
        stored.append(
            {
                "original_name": original[:255],
                "stored_name": stored_name,
                "content_type": content_type,
                "size_bytes": size,
            }
        )
    return stored, paths


def remove(paths):
    for path in paths:
        Path(path).unlink(missing_ok=True)


def file_path(attachment):
    return upload_folder() / attachment.stored_name
