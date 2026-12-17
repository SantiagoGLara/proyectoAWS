"""HorarioCheck PaaS v1.0.0 — Validador básico de horarios para AWS Elastic Beanstalk."""

import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

APP_VERSION = "v1.0.0"
VALID_DAYS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

logger = logging.getLogger("horariocheck")
handler = logging.StreamHandler(sys.stdout)
logger.handlers.clear()
logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False


class HorarioBloque(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    dia: Literal["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
    hora_inicio: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    hora_fin: str = Field(pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    tipo: Literal["academico", "laboral"] = "laboral"
    fecha: str | None = Field(default=None, description="Fecha opcional YYYY-MM-DD")

    @field_validator("fecha")
    @classmethod
    def check_fecha(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not DATE_RE.match(v):
            raise ValueError("La fecha debe tener formato YYYY-MM-DD.")
        datetime.strptime(v, "%Y-%m-%d")
        return v


class ValidacionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bloques: list[HorarioBloque] = Field(min_length=1, max_length=14)


app = FastAPI(title="HorarioCheck PaaS", version=APP_VERSION, docs_url=None, redoc_url=None)
TEMPLATE_PATH = Path(__file__).parent / "templates" / "index.html"


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-App-Version"] = APP_VERSION
    logger.info(
        json.dumps(
            {
                "version": APP_VERSION,
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            }
        )
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "version": APP_VERSION,
            "valido": False,
            "errores": [err["msg"] for err in exc.errors()],
            "request_id": getattr(request.state, "request_id", ""),
        },
    )


def _to_minutes(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


@app.get("/health")
def health():
    """Responde 200 OK sin revelar configuración ni detalles internos."""
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(content=TEMPLATE_PATH.read_text(encoding="utf-8"))


@app.post("/api/validar")
def validar_horario(payload: ValidacionRequest):
    """Validación v1: verifica formato horario, hora_fin > hora_inicio y máximo 12 h por bloque."""
    errores: list[str] = []
    resumen: list[dict] = []

    for idx, b in enumerate(payload.bloques, start=1):
        ini = _to_minutes(b.hora_inicio)
        fin = _to_minutes(b.hora_fin)
        if fin <= ini:
            errores.append(f"Bloque #{idx} ({b.dia}): la hora de fin debe ser posterior a la de inicio.")
            continue
        duracion_horas = round((fin - ini) / 60, 2)
        if duracion_horas > 12:
            errores.append(f"Bloque #{idx} ({b.dia}): excede el máximo de 12 horas ({duracion_horas} h).")
        else:
            resumen.append(
                {
                    "bloque": idx,
                    "dia": b.dia,
                    "rango": f"{b.hora_inicio}-{b.hora_fin}",
                    "duracion_horas": duracion_horas,
                    "tipo": b.tipo,
                }
            )

    return {
        "version": APP_VERSION,
        "valido": len(errores) == 0,
        "reglas_aplicadas": [
            "Formato HH:MM válido",
            "Hora de fin posterior a hora de inicio",
            "Duración máxima por bloque de 12 horas",
        ],
        "errores": errores,
        "bloques_evaluados": resumen,
    }
