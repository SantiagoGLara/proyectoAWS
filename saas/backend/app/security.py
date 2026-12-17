"""Autenticación JWT, hashing de contraseñas PBKDF2-SHA256 y control RBAC."""

import hashlib
import hmac
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.db import get_db_connection

PBKDF2_ITERATIONS = 260_000
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: int
    org_id: int
    org_slug: str
    org_nombre: str
    email: str
    nombre: str
    rol: str


def hash_password(password: str) -> str:
    """Genera un hash PBKDF2-SHA256 con sal aleatoria."""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verifica una contraseña en tiempo constante."""
    try:
        scheme, iter_str, salt_hex, hash_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        expected = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            iterations,
        ).hex()
        return hmac.compare_digest(expected, hash_hex)
    except Exception:
        return False


def create_access_token(user: AuthenticatedUser) -> str:
    """Emite un token JWT firmado para el usuario autenticado."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "org_id": user.org_id,
        "org_slug": user.org_slug,
        "rol": user.rol,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Valida el JWT y carga identidad, membresía y rol autorizados desde PostgreSQL."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticación requerida (Bearer token ausente).",
        )

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado.",
        )

    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.org_id, o.slug AS org_slug, o.nombre AS org_nombre,
                   u.email, u.nombre, u.rol, u.activo, o.activo AS org_activo
            FROM usuarios u
            JOIN organizaciones o ON o.id = u.org_id
            WHERE u.id = %s
            """,
            (user_id,),
        ).fetchone()

    if not row or not row["activo"] or not row["org_activo"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o organización inactivos.",
        )

    user = AuthenticatedUser(
        id=row["id"],
        org_id=row["org_id"],
        org_slug=row["org_slug"],
        org_nombre=row["org_nombre"],
        email=row["email"],
        nombre=row["nombre"],
        rol=row["rol"],
    )
    request.state.org_slug = user.org_slug
    request.state.user_id = user.id

    # Si el cliente envía explícitamente ?org_slug= o X-Organization-Slug distinto,
    # se rechaza con 403 Forbidden (defensa en profundidad contra manipulación de tenant).
    requested_org = request.query_params.get("org_slug") or request.headers.get("X-Organization-Slug")
    if requested_org and requested_org != user.org_slug:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado: no tiene permisos sobre la organización solicitada.",
        )

    return user


def require_roles(*allowed_roles: str) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    """Dependencia RBAC que exige uno de los roles permitidos."""

    def _checker(current_user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
        if current_user.rol not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operación no permitida para el rol '{current_user.rol}'.",
            )
        return current_user

    return _checker
