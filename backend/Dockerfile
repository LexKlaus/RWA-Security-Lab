# RWA Security Lab API (also used by the one-shot migration and secret tools). Base image pinned by digest (ADR-0003).
FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1
RUN pip install --no-cache-dir uv==0.11.32 \
 && useradd --create-home --uid 10002 app
WORKDIR /srv
COPY pyproject.toml uv.lock ./
# --frozen: install exactly what uv.lock records (versions and hashes); fail if the lock is stale.
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
# New named volumes take over the owner of these directories, so the unprivileged user can write to them.
RUN install -d -o app -g app -m 0700 /var/lib/lab/secrets /var/lib/lab/demo
USER app
ENV PATH=/opt/venv/bin:$PATH
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=10 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=2).status==200 else 1)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
