# Universal Study Hub automation entrypoint
SHELL := /usr/bin/env bash
.DEFAULT_GOAL := help

PYTHON ?= python3
PORT ?= 8750
IMAGE_NAME ?= study-hub
VERSION ?= $(shell cat VERSION 2>/dev/null || echo 1.0.0)

.PHONY: help dev validate test smoke docker-build docker-dev sync-assets notebooklm deploy

help:
	@echo "Study Hub targets:"
	@echo "  make dev          Run local dev server on http://127.0.0.1:$(PORT)"
	@echo "  make validate     Run static syntax, cycle, CSS, emoji, secret, and schema checks"
	@echo "  make test         Run zero-dep stdlib unittest + JS parity test suite"
	@echo "  make smoke        Boot ephemeral server with temp data dir and verify HTTP routes"
	@echo "  make docker-build Build standalone container image ($(IMAGE_NAME):$(VERSION))"
	@echo "  make docker-dev   Run container locally via docker compose (persists to ./local-data)"
	@echo "  make sync-assets  Preview asset sync (override ARGS='--target local --apply')"
	@echo "  make notebooklm   Dry-run local NotebookLM export (ARGS='--slug dp-750 --dry-run')"
	@echo "  make deploy       Run CI checks and canary deploy via deploy/deploy.sh"

dev:
	STUDY_HUB_ENV=local $(PYTHON) -B -u server.py --port $(PORT)

validate:
	$(PYTHON) -B scripts/validate.py

test:
	$(PYTHON) -B -m unittest discover -s tests -v

smoke:
	@set -euo pipefail; \
	TMP_DATA="$$(mktemp -d)"; \
	SMOKE_PORT=18750; \
	STUDY_HUB_ENV=local STUDY_HUB_DISABLE_DOTENV=1 STUDY_HUB_DATA_DIR="$${TMP_DATA}" \
	  $(PYTHON) -B -u server.py --host 127.0.0.1 --port "$${SMOKE_PORT}" >/tmp/study-hub-smoke.log 2>&1 & \
	SERVER_PID=$$!; \
	trap 'kill "$${SERVER_PID}" >/dev/null 2>&1 || true; rm -rf "$${TMP_DATA}" /tmp/study-hub-smoke.log' EXIT; \
	for _ in $$(seq 1 30); do \
	  if curl -fsS "http://127.0.0.1:$${SMOKE_PORT}/api/health" >/dev/null 2>&1; then break; fi; \
	  sleep 0.25; \
	done; \
	  $(PYTHON) -c "import json, urllib.request; \
	  base = 'http://127.0.0.1:18750'; \
	  health = json.loads(urllib.request.urlopen(base + '/api/health').read()); \
	  assert health.get('ok') is True and health.get('env') == 'local', health; \
	  subs = json.loads(urllib.request.urlopen(base + '/api/subjects').read()); \
	  slugs = [s.get('slug') for s in subs.get('subjects', [])]; \
	  assert 'frm-part1' in slugs and 'dp-750' not in slugs, subs; \
	  statuses = [urllib.request.urlopen(base + p).status for p in ('/', '/dp-750')]; \
	  assert statuses == [200, 200], statuses; \
	  print('Smoke OK:', health)"

docker-build:
	docker build --build-arg STUDY_HUB_VERSION="$(VERSION)" -t "$(IMAGE_NAME):$(VERSION)" -t "$(IMAGE_NAME):latest" .

docker-dev:
	mkdir -p local-data
	docker compose up --build

sync-assets:
	$(PYTHON) -B scripts/sync_assets.py $(or $(ARGS),--target local --dry-run)

notebooklm:
	$(PYTHON) -B scripts/push_notebooklm.py $(or $(ARGS),--slug dp-750 --dry-run)

deploy:
	./deploy/deploy.sh
