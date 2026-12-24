# syntax=docker/dockerfile:1
#
# ObfuscateJS — multi-stage obfuscation toolkit, web UI, and REST API.
#
#   docker build -t obfuscatejs:2.1.0 -t obfuscatejs:latest .
#   docker run --rm -p 32552:32552 obfuscatejs:latest
#   # open http://localhost:32552
#
# CLI use without the server:
#   docker run --rm -v "$PWD:/work" obfuscatejs:latest \
#       python3 obfuscate.py --file /work/payload.js -o /work/obfuscated.js --seed 42
#
# Run the test suite inside Docker (see test.sh):
#   docker build --target test -t obfuscatejs:test .
#   docker run --rm obfuscatejs:test

FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="ObfuscateJS" \
      org.opencontainers.image.description="Multi-step JavaScript obfuscation toolkit with terminal-style web UI and REST API" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OBFUSCATE_PORT=32552 \
    OBFUSCATE_HOST=0.0.0.0

WORKDIR /app

# Obfuscation stages + pipeline runner + server (stdlib only, no pip installs)
COPY *.py ./
COPY config.ini ./
# Web UI (static, runs fully client-side)
COPY webui/ ./webui/
# Dead-code corpus mined by AddDeadCode and served via /api/corpus
COPY deadcode/ ./deadcode/
# HTML test-page template for make_html.py
COPY template.html ./

# Run as an unprivileged user
RUN useradd --create-home --uid 10001 obfuscate \
    && chown -R obfuscate:obfuscate /app
USER obfuscate

EXPOSE 32552

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python3", "-c", "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('OBFUSCATE_PORT','32552')+'/api/health',timeout=2)"]

# Default: web UI + API. Override with any CLI stage, e.g.:
#   docker run obfuscatejs:latest python3 obfuscate.py --help
ENTRYPOINT ["python3"]
CMD ["server.py"]


# ------------------------------------------------------------------ #
# Test target: adds pytest + Node so the entire suite can run,       #
# including the JavaScript execution-equivalence tests.              #
# ------------------------------------------------------------------ #
FROM runtime AS test

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pytest hypothesis

COPY tests/ ./tests/

USER obfuscate
ENTRYPOINT ["python3", "-m", "pytest"]
CMD ["tests/", "-q"]
