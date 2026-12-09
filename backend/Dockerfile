ARG PYTHON_BASE_IMAGE=python:3.13-slim
FROM ${PYTHON_BASE_IMAGE}
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt requirements-rag.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-rag.txt \
    && useradd --system --no-create-home appuser \
    && install -d -m 0700 -o appuser -g appuser /srv/.personal-memory
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
COPY app ./app
USER appuser
