.PHONY: install seed backend frontend test build

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r ../requirements.txt
	cd frontend && npm install

seed:
	cd backend && .venv/bin/python -m app.seed

backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npx ng serve --port 4200

test:
	cd backend && .venv/bin/python -m pytest -q

build:
	cd frontend && npx ng build
