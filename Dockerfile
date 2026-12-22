FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DB_PATH=/var/data/rescue.sqlite3 PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 rescue && mkdir -p /var/data && chown rescue:rescue /var/data
COPY --chown=rescue:rescue rescue ./rescue
COPY --chown=rescue:rescue static ./static
COPY --chown=rescue:rescue config ./config
COPY --chown=rescue:rescue wsgi.py .
USER rescue
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 1 --threads 8 --timeout 120 --graceful-timeout 30 --error-logfile - wsgi:application"]
