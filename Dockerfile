# syntax=docker/dockerfile:1
# Build from the parent workspace root so subject image directories resolve automatically:
#   docker build -f study-hub/Dockerfile -t study-hub .

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

WORKDIR /app

# Copy the Universal Study Hub (excluding local secrets via .dockerignore)
COPY study-hub/ /app/study-hub/

# Copy localized course diagrams & rendered slide PNGs at matching relative paths
COPY mitx-scraper/output/mitx-stats/images/ /app/mitx-scraper/output/mitx-stats/images/
COPY dp750-scraper/output/images/ /app/dp750-scraper/output/images/

# Ensure no local API key file ever ships inside the image
RUN rm -f /app/study-hub/core/data/config.json

EXPOSE 8080

CMD ["python3", "-B", "-u", "/app/study-hub/server.py"]
