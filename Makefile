.PHONY: bootstrap run stop test lint frontend-install frontend-dev

bootstrap:
	python3 -m venv .venv
	.venv/bin/pip install -U pip
	cd backend && ../.venv/bin/pip install -e ".[dev]"
	cd frontend && npm install

run:
	cd backend && ../.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

stop:
	@echo "Stop uvicorn / docker compose manually if needed."

test:
	.venv/bin/pytest backend/tests -v --tb=short

lint:
	.venv/bin/ruff check backend
	.venv/bin/mypy backend/app --ignore-missing-imports
	cd frontend && npm run lint

frontend-dev:
	cd frontend && npm run dev
