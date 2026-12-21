# Library Modernization Program - cross-platform task runner.
# Native local development: `python scripts/tasks.py <target>`
# Docker Compose development: `make up`, `make test`, etc.

PYTHON ?= python
TASKS = $(PYTHON) scripts/tasks.py

.PHONY: help preflight up down seed test test-legacy test-services test-python test-frontend parity migrate load eval lint security local-up local-down local-status local-seed local-parity local-migrate local-test local-load local-eval local-observability local-reset

help:
	@$(TASKS) help

preflight:
	@$(TASKS) preflight

up:
	docker compose up -d --build

down:
	docker compose down -v

seed:
	@$(TASKS) seed

test: test-legacy test-services test-python test-frontend

test-legacy:
	@$(TASKS) test-legacy

test-services:
	@$(TASKS) test-services

test-python:
	@$(TASKS) test-python

test-frontend:
	@$(TASKS) test-frontend

parity:
	@$(TASKS) parity

migrate:
	@$(TASKS) migrate

load:
	@$(TASKS) load

eval:
	@$(TASKS) eval

lint:
	@$(TASKS) lint

security:
	@$(TASKS) security

local-up:
	@$(TASKS) local-up

local-down:
	@$(TASKS) local-down

local-status:
	@$(TASKS) local-status

local-seed:
	@$(TASKS) local-seed

local-parity:
	@$(TASKS) parity

local-migrate:
	@$(TASKS) migrate

local-test:
	@$(TASKS) test

local-load:
	@$(TASKS) load

local-eval:
	@$(TASKS) eval

local-observability:
	@$(TASKS) observability

local-reset:
	@$(TASKS) local-reset
