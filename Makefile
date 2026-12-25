# Shortcuts for the commands in README.md, for GNU Make on Windows, macOS and Linux.
#
# Python targets (pipeline, dashboard, api, test, smoke-test): Python 3.11+ with requirements.txt installed.
#   They use the "python" of the active environment. Another one: make test PYTHON=.venv/bin/python
# Docker targets (build, load-data, docker-pipeline, up, down): Docker with Compose v2, and DB_PASSWORD in .env.
# docker-smoke-test: Python, Docker and internet access. It makes its own password, database, volumes and ports.
#
# A target fails when its command fails. Make prints the exit code of the command and itself exits with 2.
# Only load-data and docker-smoke-test download data. "up" never loads data or runs the pipeline.

PYTHON ?= python

.DEFAULT_GOAL := help
.PHONY: help pipeline dashboard api test smoke-test build load-data docker-pipeline up down docker-smoke-test

help:
	@echo pipeline - extract, train and write results, needs the database in .env
	@echo dashboard - start the dashboard on http://localhost:8501
	@echo api - start the API on http://127.0.0.1:8000/docs
	@echo test - run the tests, no database needed
	@echo smoke-test - check a running dashboard and API, reads only
	@echo build - Docker: build the images
	@echo load-data - Docker, once: download AdventureWorks into the container database
	@echo docker-pipeline - Docker: run the pipeline
	@echo up - Docker: start database, dashboard and API, loads no data
	@echo down - Docker: stop the containers and keep all data
	@echo docker-smoke-test - Docker: test a separate stack from scratch, then delete only that stack

pipeline:
	$(PYTHON) run_pipeline.py

dashboard:
	$(PYTHON) -m streamlit run dashboard/app.py

api:
	$(PYTHON) -m uvicorn api.main:app

test:
	$(PYTHON) -m pytest

smoke-test:
	$(PYTHON) -m scripts.smoke_test

build:
	docker compose --profile setup build

load-data:
	docker compose run --rm load-data

docker-pipeline:
	docker compose run --rm pipeline

up:
	docker compose up -d --wait

down:
	docker compose down

docker-smoke-test:
	$(PYTHON) -m scripts.smoke_test --disposable
