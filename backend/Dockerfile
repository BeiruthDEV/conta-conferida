FROM python:3.12.12-slim-bookworm AS dependencias
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

FROM python:3.12.12-slim-bookworm AS base
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home app \
 && install -d -o app -g app /dados/arquivos
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app

# Só para o CI: `docker build --target testes`. Não vai para produção.
FROM base AS testes
COPY --from=dependencias /bin/uv /bin/uv
COPY --from=dependencias /opt/venv /opt/venv
COPY pyproject.toml uv.lock ./
RUN UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --frozen
COPY . .
CMD ["pytest", "-p", "no:cacheprovider"]

FROM base AS execucao
COPY --from=dependencias /opt/venv /opt/venv
COPY alembic.ini ./
COPY migracoes migracoes
COPY auditoria auditoria
COPY oficial oficial
USER app
EXPOSE 8000
CMD ["uvicorn", "auditoria.web.app:criar_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
