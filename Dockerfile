# syntax=docker/dockerfile:1
# Standalone container image built directly from the study-hub/ directory:
#   docker build -t study-hub .

FROM python:3.15-slim

ARG STUDY_HUB_VERSION=""

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    STUDY_HUB_ENV=production \
    STUDY_HUB_VERSION=${STUDY_HUB_VERSION}

RUN useradd --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app/study-hub

COPY . /app/study-hub/

# Ensure no local API keys, OAuth tokens, or personal progress ever ship inside the image
RUN rm -f \
      /app/study-hub/core/data/config.json \
      /app/study-hub/core/data/gcal.json \
      /app/study-hub/core/data/usage.json \
      /app/study-hub/core/data/conversations.json \
      /app/study-hub/subjects/*/data/progress.json \
    && chown -R appuser:appuser /app/study-hub

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python3 -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8080\")}/api/health', timeout=3)" || exit 1

CMD ["python3", "-B", "-u", "/app/study-hub/server.py"]
