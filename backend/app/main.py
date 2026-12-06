import logging
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import get_settings
from .db import get_engine, session_factory

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s', stream=sys.stdout)
log = logging.getLogger("pharmd")


def _background(stop: threading.Event):
    """Reconcile stuck payments and refresh news. Single-process; run one replica or move to a worker."""
    from .services import paystack as ps
    from .services.news import refresh_all
    last_news = 0.0
    while not stop.wait(120):
        try:
            db = session_factory()()
            try:
                ps.reconcile_pending(db, older_than_minutes=3)
                if time.time() - last_news > get_settings().news_refresh_minutes * 60:
                    refresh_all(db)
                    last_news = time.time()
            finally:
                db.close()
        except Exception:
            log.exception("background task failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    problems = s.validate()
    fatal = [p for p in problems if not p.startswith("WARNING")]
    for p in problems:
        log.warning("config: %s", p)
    if s.is_prod and fatal:
        raise RuntimeError("Invalid production configuration: " + "; ".join(fatal))
    if s.sentry_dsn:
        try:
            import sentry_sdk
            sentry_sdk.init(dsn=s.sentry_dsn, environment=s.env, send_default_pii=False)
        except ImportError:
            log.warning("SENTRY_DSN set but sentry-sdk not installed")
    stop = threading.Event()
    if s.env != "test":
        threading.Thread(target=_background, args=(stop,), daemon=True).start()
    yield
    stop.set()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="PharmD Clinical Hub API", version="1.0.0", lifespan=lifespan,
                  docs_url=None if s.is_prod else "/api/docs", redoc_url=None, openapi_url=None if s.is_prod else "/api/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()], allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Device-Id"])

    @app.middleware("http")
    async def sec_headers(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        try:
            resp = await call_next(request)
        except Exception:
            log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
            resp = JSONResponse({"detail": "Internal server error", "request_id": rid}, status_code=500)
        resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
                             "X-Request-ID": rid, "Permissions-Policy": "geolocation=(), camera=(), microphone=()"})
        if s.is_prod:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/") and "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errs = [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"].removeprefix("Value error, ")} for e in exc.errors()]
        return JSONResponse({"detail": "Validation failed", "errors": errs}, status_code=422)

    @app.get("/api/health")
    def health():
        try:
            with get_engine().connect() as c:
                c.execute(text("select 1"))
            return {"status": "ok", "database": "ok", "paystack_mode": s.paystack_mode}
        except Exception:
            return JSONResponse({"status": "degraded", "database": "down"}, status_code=503)

    from .routers import auth, billing, content, exams, reference, admin
    for r in (auth, billing, content, exams, reference, admin):
        app.include_router(r.router)
    return app


app = create_app()
