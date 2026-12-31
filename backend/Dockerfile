FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN groupadd --system projectscout \
    && useradd --system --gid projectscout --create-home projectscout

COPY pyproject.toml README.md ./
COPY app ./app

# Set INSTALL_EMBEDDINGS=true to bake the optional sentence-transformers
# runtime into the image for local semantic embeddings (~2 GB larger).
ARG INSTALL_EMBEDDINGS=false
RUN pip install --upgrade pip \
    && if [ "$INSTALL_EMBEDDINGS" = "true" ]; then pip install ".[embeddings]"; else pip install .; fi

# Migration environment used by the Compose `migrate` service and release steps.
COPY alembic.ini ./
COPY alembic ./alembic

USER projectscout

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
