"""Reglas del correo y de la contraseña (Sprint 4).

Se usan en los formularios, en la administración de usuarios y en los
comandos de la terminal, así la regla es la misma en todos lados.
"""

import re

from werkzeug.security import check_password_hash, generate_password_hash

# --- Correo electrónico -------------------------------------------------------------
EMAIL_MAX = 254
_EMAIL_PATTERN = re.compile(
    r"^[a-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"   # parte local, sin puntos dobles
    r"@([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$"            # dominio con extensión
)


def normalize_email(raw):
    """Quita espacios y pasa a minúsculas. Así «Ana@Empresa.MX» y
    «ana@empresa.mx» son el mismo correo."""
    return (raw or "").strip().lower()


def email_problem(raw):
    """Devuelve el motivo por el que el correo no es válido, o None si está bien."""
    email = normalize_email(raw)
    if not email:
        return "El correo es obligatorio."
    if len(email) > EMAIL_MAX:
        return "El correo no puede superar 254 caracteres."
    if " " in email or email.count("@") != 1:
        return "Escribe un correo válido, por ejemplo nombre@empresa.com."
    local = email.split("@")[0]
    if len(local) > 64 or not _EMAIL_PATTERN.match(email):
        return "Escribe un correo válido, por ejemplo nombre@empresa.com."
    return None


# --- Contraseña ------------------------------------------------------------------------
PASSWORD_MIN = 8
PASSWORD_MAX = 128
# Las contraseñas más usadas (sin importar mayúsculas ni números al final)
COMMON_PASSWORDS = {
    "password", "contrasena", "contraseña", "qwerty", "admin", "administrador", "usuario",
    "bienvenido", "mantenimiento", "empresa", "abc", "letmein", "welcome", "iloveyou", "temporal",
}

# Texto de cada regla, para mostrarlo en pantalla junto al campo
PASSWORD_RULES = [
    ("length", f"Entre {PASSWORD_MIN} y {PASSWORD_MAX} caracteres"),
    ("upper", "Una letra mayúscula"),
    ("lower", "Una letra minúscula"),
    ("digit", "Un número"),
    ("symbol", "Un símbolo, por ejemplo ! ? # $ % *"),
]


def password_problems(password, *, email=None, username=None, full_name=None):
    """Lista de reglas que la contraseña no cumple (vacía si es segura)."""
    password = password or ""
    problems = []
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        problems.append(f"Debe tener entre {PASSWORD_MIN} y {PASSWORD_MAX} caracteres.")
    if not re.search(r"[A-ZÁÉÍÓÚÑ]", password):
        problems.append("Debe incluir una letra mayúscula.")
    if not re.search(r"[a-záéíóúñ]", password):
        problems.append("Debe incluir una letra minúscula.")
    if not re.search(r"\d", password):
        problems.append("Debe incluir un número.")
    if not re.search(r"[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ\s]", password):
        problems.append("Debe incluir un símbolo, por ejemplo ! ? # $ % *.")
    if password != password.strip():
        problems.append("No puede empezar ni terminar con espacios.")

    lowered = password.lower()
    base = re.sub(r"[\d\W_]+$", "", lowered)  # «Admin2026!» → «admin»
    if base in COMMON_PASSWORDS:
        problems.append("Es una contraseña muy común; elige otra.")
    personal = [normalize_email(email).split("@")[0] if email else "", (username or "").lower()]
    personal += [part.lower() for part in (full_name or "").split() if len(part) >= 4]
    if any(len(item) >= 4 and item in lowered for item in personal):
        problems.append("No debe contener tu correo, tu usuario ni tu nombre.")
    return problems


# --- Hash -----------------------------------------------------------------------------
# scrypt con sal aleatoria: es lento a propósito para que adivinar contraseñas
# por fuerza bruta sea muy costoso. En la base solo se guarda este hash.
HASH_METHOD = "scrypt"


def hash_password(password):
    return generate_password_hash(password, method=HASH_METHOD)


def verify_password(password_hash, password):
    return check_password_hash(password_hash, password or "")


def needs_rehash(password_hash):
    """True si el hash se hizo con un método anterior (se actualiza al iniciar sesión)."""
    return not (password_hash or "").startswith(f"{HASH_METHOD}:")
