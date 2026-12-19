"""NIRIKSHAK FastAPI Main Application Entrypoint.

Ministry of Home Affairs / Narcotics Control Bureau — Problem Statement 26231.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics_audit, auth, cases_tests, evidence, kits_admin, reviews
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.middleware import RateLimitAndSecurityMiddleware
from app.services.cryptography.service import key_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure database schema exists for zero-friction local dev (Alembic migrations are also provided)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        key_manager.register_active_key(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="NIRIKSHAK API — Digital Field Drug Testing & Forensic Evidence Platform",
    description=(
        "REST API for the Narcotics Control Bureau (Ministry of Home Affairs) Problem Statement 26231. "
        "Provides authenticated field-test workflows, OpenCV reference colour-card calibration, "
        "CIELAB/CIEDE2000 configurable classification, SHA-256 + Ed25519 tamper-evident digital evidence, "
        "and hash-chained audit logging. Presumptive field-test results require laboratory confirmation."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(RateLimitAndSecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Package-SHA256", "Content-Disposition"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(cases_tests.router, prefix="/api")
app.include_router(evidence.router, prefix="/api")
app.include_router(reviews.router, prefix="/api")
app.include_router(kits_admin.router, prefix="/api")
app.include_router(analytics_audit.router, prefix="/api")


@app.get("/api/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "signing_key_id": settings.SIGNING_KEY_ID,
    }
