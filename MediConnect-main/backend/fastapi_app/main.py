"""
MediConnect FastAPI REST API
Entry point for REST API layer, Swagger documentation, and health probes.
"""

import os
import sys
from pathlib import Path

# Add core paths to sys.path
FASTAPI_DIR = Path(__file__).resolve().parent
BACKEND_DIR = FASTAPI_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
DJANGO_DIR = BACKEND_DIR / "django_app"

for p in [str(FASTAPI_DIR), str(BACKEND_DIR), str(PROJECT_ROOT), str(DJANGO_DIR)]:
    if p not in sys.path:
        sys.path.insert(0, p)

# Setup Django runtime so that models and ORM are accessible seamlessly
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
try:
    import django
    django.setup()
except Exception:
    # If database is offline or not yet migrated, FastAPI still initializes with health endpoints
    pass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from core.config import settings
from core.exceptions import register_exception_handlers
from api.v1.router import api_router

app = FastAPI(
    title="MediConnect REST API",
    description="Hospital Appointment & Telehealth System REST API Layer. Foundation Phase.",
    version=settings.VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Error Handlers
register_exception_handlers(app)

# Mount API v1 Routes
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", include_in_schema=False)
async def root():
    """Redirects root API requests directly to Swagger UI interactive documentation."""
    return RedirectResponse(url="/docs")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG
    )

