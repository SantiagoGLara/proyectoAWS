"""Aplicación principal FastAPI para MediStock SaaS multi-organización."""

import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.dynamo import ensure_local_table_if_configured
from app.logging_utils import configure_logging
from app.rate_limit import SlidingWindowRateLimiter
from app.routes import auth, historial, insumos, usuarios

settings = get_settings()
logger = configure_logging(settings.log_level)
rate_limiter = SlidingWindowRateLimiter(limit_per_minute=settings.rate_limit_per_minute)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_local_table_if_configured()
    logger.info("MediStock SaaS API iniciada.")
    yield


app = FastAPI(
    title="MediStock SaaS API",
    version="1.0.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Organization-Slug"],
)


@app.middleware("http")
async def security_observability_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()

    forwarded_for = request.headers.get("X-Forwarded-For")
    client_ip = forwarded_for.split(",")[0].strip() if forwarded_for else (request.client.host if request.client else "unknown")

    if request.url.path != "/api/health":
        allowed, retry_after = rate_limiter.allow(client_ip)
        if not allowed:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.warning(
                "Límite de solicitudes excedido",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status.HTTP_429_TOO_MANY_REQUESTS,
                    "duration_ms": duration_ms,
                    "client_ip": client_ip,
                },
            )
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Demasiadas solicitudes. Intente nuevamente en unos segundos.", "request_id": request_id},
                headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
            )

    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"

    logger.info(
        "Solicitud procesada",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
            "client_ip": client_ip,
            "org_slug": getattr(request.state, "org_slug", None),
            "user_id": getattr(request.state, "user_id", None),
        },
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    errors = [
        {"campo": ".".join(str(p) for p in err["loc"]), "mensaje": err["msg"]}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Entrada inválida.", "errores": errors, "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, _exc: Exception):
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    logger.exception(
        "Error interno controlado",
        extra={"request_id": request_id, "method": request.method, "path": request.url.path},
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Error interno del servidor.", "request_id": request_id},
        headers={"X-Request-ID": request_id},
    )


@app.get("/api/health", tags=["Salud"])
def health_check() -> dict[str, str]:
    """Verificación de estado sin exponer configuración interna."""
    return {"status": "ok"}


app.include_router(auth.router)
app.include_router(insumos.router)
app.include_router(usuarios.router)
app.include_router(historial.router)
