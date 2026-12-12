import logging
from urllib.parse import urlparse
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.db import close_db, ensure_indexes, get_db
from app.services import fx_service, lead_search_service, llm_service
from app.services.storage_service import CONTENT_TYPES, get_storage, upload_key
from app.routers import account, admin, admin_contracts, admin_kb, ads, auth, billing, business, cash, company, compliance, contracts, dashboard, demo, drafts, finance, health, jobs, internal, leads, logistics, messages, products, public, quotes, saved_searches, storefronts, uploads, verifications, webhooks

KNOWN_CODES = {"password_too_long", "invalid_city", "invalid_certification", "photo_required", "gdpr_required", "invalid_email", "product_too_long"}


async def validation_handler(_req: Request, exc: RequestValidationError):
    code, fields = "validation_error", []
    for e in exc.errors():
        fields.append(".".join(str(p) for p in e["loc"] if p != "body"))
        msg = str(e.get("ctx", {}).get("error", ""))
        if e["type"] == "value_error" and msg in KNOWN_CODES:
            code = msg
    return JSONResponse(status_code=422, content={"detail": {"code": code, "message_key": f"errors.{code}",
                                                              "fields": fields}})


PRIVATE_DIRS = ("quotes", "reports", "documents")  # generated PDFs: only the authenticated PDF endpoints return them


async def public_upload(path: str):
    """Photos and pitch PDFs from storage (local folder or R2), never the private PDFs above."""
    url = f"/uploads/{path}"
    data = None
    if upload_key(url) and path.split("/", 1)[0].lower() not in PRIVATE_DIRS:
        data = await get_storage().read(url)
    if data is None:
        return Response(status_code=404)
    # uuid names never change content: browsers and the CDN may keep them
    return Response(data, media_type=CONTENT_TYPES[Path(path).suffix],
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})


@asynccontextmanager
async def lifespan(_app):
    db = get_db()
    await ensure_indexes(db)
    s = get_settings()
    if s.database_url.startswith("mongomock://"):  # in-memory dev DB starts empty: seed demo logins
        if not s.seed_password:
            logging.getLogger(__name__).warning("SEED_PASSWORD unset in in-memory mode; demo password is demo12345")
            s.seed_password = "demo12345"
        from app.seed import seed

        await seed(db)
    yield
    await llm_service.aclose()
    await lead_search_service.aclose()
    await fx_service.aclose()
    await close_db()


WEAK_SECRETS = {"", "dev-secret-change-me", "change-me"}


def check_jwt_secret(s) -> None:
    """Public (non-localhost) deployments must not run with a guessable JWT secret."""
    if urlparse(s.frontend_origin).hostname not in {"localhost", "127.0.0.1"} and (
            s.jwt_secret in WEAK_SECRETS or len(s.jwt_secret) < 32):
        raise RuntimeError("Refusing to start: set JWT_SECRET to a private random value of 32+ characters")


def check_database_url(s) -> None:
    """Public (non-localhost) deployments must not run on the in-memory dev DB (data lost on every restart)."""
    if urlparse(s.frontend_origin).hostname not in {"localhost", "127.0.0.1"} and s.database_url.startswith("mongomock://"):
        raise RuntimeError("Refusing to start: set DATABASE_URL to your Neon connection string")


def create_app() -> FastAPI:
    s = get_settings()
    check_jwt_secret(s)
    check_database_url(s)
    app = FastAPI(title="KOBI-GPT", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[get_settings().frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        expose_headers=["X-Total-Count"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(drafts.router, prefix="/api")
    app.include_router(billing.router, prefix="/api")
    app.include_router(ads.router, prefix="/api")
    app.include_router(finance.router, prefix="/api")
    app.include_router(contracts.router, prefix="/api")
    app.include_router(billing.admin, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(account.router, prefix="/api")
    app.include_router(admin.router, prefix="/api")
    app.include_router(admin_kb.router, prefix="/api")
    app.include_router(admin_contracts.router, prefix="/api")
    app.include_router(verifications.router, prefix="/api")
    app.include_router(verifications.admin_router, prefix="/api")
    app.include_router(demo.router, prefix="/api")
    app.include_router(company.router, prefix="/api")
    app.include_router(products.router, prefix="/api")
    app.include_router(uploads.router, prefix="/api")
    app.include_router(dashboard.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(storefronts.router, prefix="/api")
    app.include_router(public.router, prefix="/api")
    app.include_router(compliance.router, prefix="/api")
    app.include_router(leads.router, prefix="/api")
    app.include_router(leads.pipeline_router, prefix="/api")
    app.include_router(saved_searches.router, prefix="/api")
    app.include_router(internal.router, prefix="/api")
    app.include_router(messages.router, prefix="/api")
    app.include_router(quotes.router, prefix="/api")
    app.include_router(logistics.router, prefix="/api")
    app.include_router(business.router, prefix="/api")
    app.include_router(cash.router, prefix="/api")
    app.include_router(webhooks.router, prefix="/api")
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_api_route("/uploads/{path:path}", public_upload, methods=["GET"], include_in_schema=False)
    return app


app = create_app()
