"""HorarioCheck PaaS v2.0.0 — Agrega detección de traslapes, días festivos y descanso obligatorio."""

import json
import logging
import re
import sys
import time
import uuid
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

APP_VERSION = "v2.0.0"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Regla nueva v2: días festivos oficiales en los que no se autorizan turnos ordinarios
DIAS_FESTIVOS = {
    "2026-01-01": "Año Nuevo",
    "2026-02-02": "Día de la Constitución",
    "2026-03-16": "Natalicio de Benito Juárez",
    "2026-05-01": "Día del Trabajo",
    "2026-11-16": "Revolución Mexicana",
    "2026-12-25": "Navidad",
}
MAX_CONTINUOUS_HOURS_WITHOUT_BREAK = 6.0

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
    """Validación v2: reglas básicas + días festivos + jornada continua >6h + traslapes."""
    errores: list[str] = []
    resumen: list[dict] = []
    por_dia: dict[str, list[tuple[int, int, int]]] = defaultdict(list)

    for idx, b in enumerate(payload.bloques, start=1):
        ini = _to_minutes(b.hora_inicio)
        fin = _to_minutes(b.hora_fin)
        if fin <= ini:
            errores.append(f"Bloque #{idx} ({b.dia}): la hora de fin debe ser posterior a la de inicio.")
            continue

        duracion_horas = round((fin - ini) / 60, 2)
        if duracion_horas > 12:
            errores.append(f"Bloque #{idx} ({b.dia}): excede el máximo de 12 horas ({duracion_horas} h).")
            continue

        # Regla nueva v2 (1): descanso obligatorio si bloque continuo > 6h
        if duracion_horas > MAX_CONTINUOUS_HOURS_WITHOUT_BREAK:
            errores.append(
                f"Bloque #{idx} ({b.dia}): jornada continua de {duracion_horas} h excede 6 h sin receso obligatorio."
            )

        # Regla nueva v2 (2): validación contra días festivos
        if b.fecha and b.fecha in DIAS_FESTIVOS:
            errores.append(
                f"Bloque #{idx} ({b.fecha}): fecha inhábil por día festivo ({DIAS_FESTIVOS[b.fecha]})."
            )

        por_dia[b.dia].append((ini, fin, idx))
        resumen.append(
            {
                "bloque": idx,
                "dia": b.dia,
                "rango": f"{b.hora_inicio}-{b.hora_fin}",
                "duracion_horas": duracion_horas,
                "tipo": b.tipo,
                "fecha": b.fecha,
            }
        )

    # Regla nueva v2 (3): detección de traslapes en el mismo día
    for dia, intervalos in por_dia.items():
        intervalos.sort(key=lambda x: x[0])
        for i in range(len(intervalos) - 1):
            ini_a, fin_a, idx_a = intervalos[i]
            ini_b, _fin_b, idx_b = intervalos[i + 1]
            if ini_b < fin_a:
                errores.append(
                    f"Traslape en {dia}: el bloque #{idx_a} se empalma con el bloque #{idx_b}."
                )

    return {
        "version": APP_VERSION,
        "valido": len(errores) == 0,
        "reglas_aplicadas": [
            "Formato HH:MM válido y hora fin > hora inicio",
            "Duración máxima por bloque de 12 horas",
            "[v2] Máximo 6 horas continuas sin receso",
            "[v2] Bloqueo de días festivos oficiales",
            "[v2] Detección de traslapes en el mismo día",
        ],
        "errores": errores,
        "bloques_evaluados": resumen,
    }
