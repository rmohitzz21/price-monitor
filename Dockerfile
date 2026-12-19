FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 READ_ONLY=true
WORKDIR /srv/monitor
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd --create-home monitor
COPY app/ app/
COPY migrations/ migrations/
COPY alembic.ini .
RUN chown monitor:monitor /srv/monitor
USER monitor
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
