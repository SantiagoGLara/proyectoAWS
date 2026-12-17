"""Esquemas Pydantic v2 con validación estricta (extra='forbid') contra inyección/tampering."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
import re

VALID_ROLES = ("admin_org", "capturista", "lector")
CODIGO_REGEX = re.compile(r"^[A-Z0-9][A-Z0-9\-_]{2,39}$")


class StrictBaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginRequest(StrictBaseModel):
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=6, max_length=128)


class UserProfileResponse(BaseModel):
    id: int
    org_id: int
    org_slug: str
    org_nombre: str
    email: str
    nombre: str
    rol: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class InsumoCreate(StrictBaseModel):
    codigo: str = Field(min_length=3, max_length=40)
    nombre: str = Field(min_length=3, max_length=140)
    categoria: str = Field(min_length=2, max_length=80)
    unidad: str = Field(min_length=1, max_length=32)
    stock_actual: int = Field(ge=0, le=1_000_000)
    stock_minimo: int = Field(ge=0, le=1_000_000)

    @field_validator("codigo")
    @classmethod
    def validate_codigo(cls, value: str) -> str:
        upper = value.upper()
        if not CODIGO_REGEX.match(upper):
            raise ValueError("El código debe tener entre 3 y 40 caracteres alfanuméricos, '-' o '_'.")
        return upper


class InsumoUpdate(StrictBaseModel):
    nombre: str | None = Field(default=None, min_length=3, max_length=140)
    categoria: str | None = Field(default=None, min_length=2, max_length=80)
    unidad: str | None = Field(default=None, min_length=1, max_length=32)
    stock_minimo: int | None = Field(default=None, ge=0, le=1_000_000)


class InsumoResponse(BaseModel):
    id: int
    org_id: int
    codigo: str
    nombre: str
    categoria: str
    unidad: str
    stock_actual: int
    stock_minimo: int
    activo: bool
    created_at: datetime
    updated_at: datetime


class MovimientoCreate(StrictBaseModel):
    tipo: Literal["ENTRADA", "SALIDA", "AJUSTE"]
    cantidad: int = Field(gt=0, le=100_000)
    motivo: str = Field(min_length=3, max_length=240)


class MovimientoResponse(BaseModel):
    id: int
    org_id: int
    insumo_id: int
    usuario_id: int
    usuario_email: str
    tipo: str
    cantidad: int
    motivo: str
    created_at: datetime


class UsuarioCreate(StrictBaseModel):
    email: str = Field(min_length=5, max_length=150)
    nombre: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    rol: Literal["admin_org", "capturista", "lector"]


class UsuarioRoleUpdate(StrictBaseModel):
    rol: Literal["admin_org", "capturista", "lector"] | None = None
    activo: bool | None = None


class UsuarioAdminResponse(BaseModel):
    id: int
    org_id: int
    email: str
    nombre: str
    rol: str
    activo: bool
    created_at: datetime


class EventoHistorialResponse(BaseModel):
    event_id: str
    org_slug: str
    insumo_id: int
    insumo_codigo: str
    tipo_evento: str
    actor_email: str
    actor_rol: str
    detalle: str
    created_at: str
