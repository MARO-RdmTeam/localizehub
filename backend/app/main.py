from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import init_db
from .rate_limit import client_ip, limiter
from .routers import ai, auth, exports, files, glossary, projects, public, qa, strings, workspaces

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("localizehub")

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url="/api/docs" if settings.debug else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.debug else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    if request.method != "OPTIONS" and request.url.path not in ("/api/health",):
        try:
            limiter.check(f"global:{client_ip(request)}", settings.rate_limit_per_minute)
        except Exception as exc:  # HTTPException from the limiter
            from fastapi import HTTPException

            if isinstance(exc, HTTPException):
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"detail": exc.detail},
                    headers=exc.headers or None,
                )
            raise
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})


@app.on_event("startup")
def on_startup() -> None:
    # Creates missing tables. For PostgreSQL production, run `alembic upgrade head`.
    init_db()
    if settings.secret_key in ("dev-insecure-secret-change-me", "change-me-to-a-long-random-secret"):
        logger.warning("SECRET_KEY is using an insecure default. Set a strong SECRET_KEY in production.")
    if settings.email_configured:
        logger.info("Email provider: %s (sender: %s)", settings.email_provider, settings.smtp_from)
    else:
        logger.warning("Email is not configured. Set RESEND_API_KEY, SENDGRID_API_KEY, MAILJET_API_KEY and MAILJET_API_SECRET (free, works on Render free), BREVO_API_KEY, or SMTP_HOST. Links will only be logged.")


for router in (
    public.public_router,
    auth.router,
    workspaces.router,
    dashboard_router := public.dashboard_router,
    projects.router,
    files.router,
    strings.router,
    glossary.router,
    qa.router,
    ai.router,
    exports.router,
):
    app.include_router(router)
