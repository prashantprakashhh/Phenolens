.PHONY: setup-backend dev-backend dev-frontend test up down

setup-backend:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm install && npm run dev

test:
	cd backend && .venv/bin/pytest -v

up:
	docker compose up --build

down:
	docker compose down -v
