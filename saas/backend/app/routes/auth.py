"""Rutas de autenticación y perfil de sesión."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.db import get_db_connection
from app.schemas import LoginRequest, LoginResponse, UserProfileResponse
from app.security import AuthenticatedUser, create_access_token, get_current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, request: Request) -> LoginResponse:
    """Autentica al usuario y deriva su organización y rol desde PostgreSQL."""
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.org_id, o.slug AS org_slug, o.nombre AS org_nombre,
                   u.email, u.nombre, u.password_hash, u.rol, u.activo, o.activo AS org_activo
            FROM usuarios u
            JOIN organizaciones o ON o.id = u.org_id
            WHERE LOWER(u.email) = LOWER(%s)
            """,
            (payload.email,),
        ).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas.",
        )

    if not row["activo"] or not row["org_activo"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta u organización desactivada.",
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

    token = create_access_token(user)
    return LoginResponse(
        access_token=token,
        user=UserProfileResponse(
            id=user.id,
            org_id=user.org_id,
            org_slug=user.org_slug,
            org_nombre=user.org_nombre,
            email=user.email,
            nombre=user.nombre,
            rol=user.rol,
        ),
    )


@router.get("/me", response_model=UserProfileResponse)
def me(current_user: AuthenticatedUser = Depends(get_current_user)) -> UserProfileResponse:
    """Retorna la identidad autenticada, su organización y su rol activo."""
    return UserProfileResponse(
        id=current_user.id,
        org_id=current_user.org_id,
        org_slug=current_user.org_slug,
        org_nombre=current_user.org_nombre,
        email=current_user.email,
        nombre=current_user.nombre,
        rol=current_user.rol,
    )
