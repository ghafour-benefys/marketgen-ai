FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Les dépendances de test (pytest, ruff) ne sont pas installées dans l'image de production.
ARG INSTALL_DEV=true
# Polices des visuels de post (latin et arabe) et mise en forme de l'arabe (fribidi).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-core libfribidi0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./
RUN pip install -r requirements.txt \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install -r requirements-dev.txt; fi

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
