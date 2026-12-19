# Deployment Guide

## Docker Compose Deployment
```bash
cp .env.example .env
# Edit .env to set strong POSTGRES_PASSWORD and JWT_SECRET_KEY
docker compose -f infrastructure/docker-compose.yml up --build -d
```
Services started:
- `postgres`: PostgreSQL 16 with persistent volume `postgres_data` and health check.
- `backend`: Runs `alembic upgrade head`, optional demo seeding, and FastAPI/Uvicorn on port `8000`.
- `frontend`: Multi-stage production Vite build served by Nginx with `/api/` reverse proxy and security headers on port `3000`.

## Standalone Local Development
Backend runs smoothly against SQLite when `DATABASE_URL` is omitted from `.env`. Set `DATABASE_URL=postgresql+psycopg2://...` to target any PostgreSQL server.
