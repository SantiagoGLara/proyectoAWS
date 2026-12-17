"""Rutas de gestión de miembros y roles (exclusivo para Administrador de organización)."""

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import UniqueViolation

from app.db import get_db_connection
from app.schemas import UsuarioAdminResponse, UsuarioCreate, UsuarioRoleUpdate
from app.security import AuthenticatedUser, hash_password, require_roles

router = APIRouter(prefix="/api/usuarios", tags=["Usuarios de Organización"])


@router.get("", response_model=list[UsuarioAdminResponse])
def listar_usuarios(
    current_user: AuthenticatedUser = Depends(require_roles("admin_org")),
) -> list[UsuarioAdminResponse]:
    """Lista los miembros pertenecientes únicamente a la organización del administrador."""
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, email, nombre, rol, activo, created_at
            FROM usuarios
            WHERE org_id = %s
            ORDER BY id ASC
            """,
            (current_user.org_id,),
        ).fetchall()
    return [UsuarioAdminResponse(**r) for r in rows]


@router.post("", response_model=UsuarioAdminResponse, status_code=status.HTTP_201_CREATED)
def crear_usuario(
    payload: UsuarioCreate,
    current_user: AuthenticatedUser = Depends(require_roles("admin_org")),
) -> UsuarioAdminResponse:
    """Crea un miembro dentro de la organización del administrador autenticado."""
    password_hash = hash_password(payload.password)
    try:
        with get_db_connection() as conn:
            row = conn.execute(
                """
                INSERT INTO usuarios (org_id, email, nombre, password_hash, rol)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, org_id, email, nombre, rol, activo, created_at
                """,
                (current_user.org_id, payload.email.lower(), payload.nombre, password_hash, payload.rol),
            ).fetchone()
    except UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe un usuario registrado con ese correo electrónico.",
        )
    return UsuarioAdminResponse(**row)


@router.patch("/{usuario_id}", response_model=UsuarioAdminResponse)
def actualizar_usuario(
    usuario_id: int,
    payload: UsuarioRoleUpdate,
    current_user: AuthenticatedUser = Depends(require_roles("admin_org")),
) -> UsuarioAdminResponse:
    """Actualiza el rol o estado activo de un miembro de la misma organización."""
    with get_db_connection() as conn:
        existing = conn.execute(
            "SELECT id, org_id, email, nombre, rol, activo, created_at FROM usuarios WHERE id = %s AND org_id = %s",
            (usuario_id, current_user.org_id),
        ).fetchone()
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuario no encontrado en su organización.",
            )
        updated = conn.execute(
            """
            UPDATE usuarios
            SET rol = %s,
                activo = %s
            WHERE id = %s AND org_id = %s
            RETURNING id, org_id, email, nombre, rol, activo, created_at
            """,
            (
                payload.rol if payload.rol is not None else existing["rol"],
                payload.activo if payload.activo is not None else existing["activo"],
                usuario_id,
                current_user.org_id,
            ),
        ).fetchone()
    return UsuarioAdminResponse(**updated)
