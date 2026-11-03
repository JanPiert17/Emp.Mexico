FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Mexico_City \
    FLASK_APP=run.py

WORKDIR /app

# Usuario sin privilegios para ejecutar la aplicación
RUN useradd --create-home --uid 1000 appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Carpeta de evidencias: el volumen hereda este dueño la primera vez
RUN mkdir -p /app/instance/evidencias && chown -R appuser /app/instance
USER appuser

EXPOSE 8000

# Aplica las migraciones pendientes y arranca el servidor de producción
CMD ["sh", "-c", "flask db upgrade && gunicorn --workers 3 --bind 0.0.0.0:8000 --access-logfile - 'app:create_app()'"]
