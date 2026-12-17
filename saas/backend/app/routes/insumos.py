"""Rutas CRUD de insumos médicos y movimientos con aislamiento estricto por organización."""

from fastapi import APIRouter, Depends, HTTPException, status
from psycopg.errors import UniqueViolation

from app.db import get_db_connection
from app.dynamo import record_supply_event
from app.schemas import (
    InsumoCreate,
    InsumoResponse,
    InsumoUpdate,
    MovimientoCreate,
    MovimientoResponse,
)
from app.security import AuthenticatedUser, require_roles

router = APIRouter(prefix="/api/insumos", tags=["Insumos"])

ALL_ROLES = ("admin_org", "capturista", "lector")


def _get_org_insumo_or_404(conn, insumo_id: int, org_id: int) -> dict:
    row = conn.execute(
        """
        SELECT id, org_id, codigo, nombre, categoria, unidad,
               stock_actual, stock_minimo, activo, created_at, updated_at
        FROM insumos
        WHERE id = %s AND org_id = %s
        """,
        (insumo_id, org_id),
    ).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Insumo no encontrado en su organización.",
        )
    return row


@router.get("", response_model=list[InsumoResponse])
def listar_insumos(
    current_user: AuthenticatedUser = Depends(require_roles(*ALL_ROLES)),
) -> list[InsumoResponse]:
    """Lista únicamente los insumos de la organización autenticada."""
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, codigo, nombre, categoria, unidad,
                   stock_actual, stock_minimo, activo, created_at, updated_at
            FROM insumos
            WHERE org_id = %s
            ORDER BY id ASC
            """,
            (current_user.org_id,),
        ).fetchall()
    return [InsumoResponse(**r) for r in rows]


@router.get("/{insumo_id}", response_model=InsumoResponse)
def detalle_insumo(
    insumo_id: int,
    current_user: AuthenticatedUser = Depends(require_roles(*ALL_ROLES)),
) -> InsumoResponse:
    """Consulta el detalle de un insumo perteneciente a la organización del usuario."""
    with get_db_connection() as conn:
        row = _get_org_insumo_or_404(conn, insumo_id, current_user.org_id)
    return InsumoResponse(**row)


@router.post("", response_model=InsumoResponse, status_code=status.HTTP_201_CREATED)
def crear_insumo(
    payload: InsumoCreate,
    current_user: AuthenticatedUser = Depends(require_roles("capturista")),
) -> InsumoResponse:
    """Crea un insumo en PostgreSQL y registra el evento en DynamoDB (solo capturista)."""
    try:
        with get_db_connection() as conn:
            row = conn.execute(
                """
                INSERT INTO insumos (org_id, codigo, nombre, categoria, unidad, stock_actual, stock_minimo)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, org_id, codigo, nombre, categoria, unidad,
                          stock_actual, stock_minimo, activo, created_at, updated_at
                """,
                (
                    current_user.org_id,
                    payload.codigo,
                    payload.nombre,
                    payload.categoria,
                    payload.unidad,
                    payload.stock_actual,
                    payload.stock_minimo,
                ),
            ).fetchone()
    except UniqueViolation:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un insumo con código '{payload.codigo}' en su organización.",
        )

    record_supply_event(
        org_slug=current_user.org_slug,
        insumo_id=row["id"],
        insumo_codigo=row["codigo"],
        tipo_evento="INSUMO_CREADO",
        actor_email=current_user.email,
        actor_rol=current_user.rol,
        detalle=f"Alta de insumo '{row['nombre']}' con stock inicial {row['stock_actual']} {row['unidad']}.",
    )
    return InsumoResponse(**row)


@router.put("/{insumo_id}", response_model=InsumoResponse)
def actualizar_insumo(
    insumo_id: int,
    payload: InsumoUpdate,
    current_user: AuthenticatedUser = Depends(require_roles("capturista")),
) -> InsumoResponse:
    """Actualiza metadatos o stock mínimo de un insumo propio de la organización."""
    with get_db_connection() as conn:
        existing = _get_org_insumo_or_404(conn, insumo_id, current_user.org_id)
        updated = conn.execute(
            """
            UPDATE insumos
            SET nombre = %s,
                categoria = %s,
                unidad = %s,
                stock_minimo = %s,
                updated_at = NOW()
            WHERE id = %s AND org_id = %s
            RETURNING id, org_id, codigo, nombre, categoria, unidad,
                      stock_actual, stock_minimo, activo, created_at, updated_at
            """,
            (
                payload.nombre if payload.nombre is not None else existing["nombre"],
                payload.categoria if payload.categoria is not None else existing["categoria"],
                payload.unidad if payload.unidad is not None else existing["unidad"],
                payload.stock_minimo if payload.stock_minimo is not None else existing["stock_minimo"],
                insumo_id,
                current_user.org_id,
            ),
        ).fetchone()

    record_supply_event(
        org_slug=current_user.org_slug,
        insumo_id=updated["id"],
        insumo_codigo=updated["codigo"],
        tipo_evento="INSUMO_ACTUALIZADO",
        actor_email=current_user.email,
        actor_rol=current_user.rol,
        detalle=f"Actualización de '{updated['nombre']}' (stock mínimo: {updated['stock_minimo']}).",
    )
    return InsumoResponse(**updated)


@router.delete("/{insumo_id}", response_model=InsumoResponse)
def desactivar_insumo(
    insumo_id: int,
    current_user: AuthenticatedUser = Depends(require_roles("capturista")),
) -> InsumoResponse:
    """Realiza baja lógica del insumo dentro de la organización autenticada."""
    with get_db_connection() as conn:
        _get_org_insumo_or_404(conn, insumo_id, current_user.org_id)
        updated = conn.execute(
            """
            UPDATE insumos
            SET activo = FALSE, updated_at = NOW()
            WHERE id = %s AND org_id = %s
            RETURNING id, org_id, codigo, nombre, categoria, unidad,
                      stock_actual, stock_minimo, activo, created_at, updated_at
            """,
            (insumo_id, current_user.org_id),
        ).fetchone()

    record_supply_event(
        org_slug=current_user.org_slug,
        insumo_id=updated["id"],
        insumo_codigo=updated["codigo"],
        tipo_evento="INSUMO_DESACTIVADO",
        actor_email=current_user.email,
        actor_rol=current_user.rol,
        detalle=f"Baja lógica del insumo '{updated['nombre']}'.",
    )
    return InsumoResponse(**updated)


@router.post("/{insumo_id}/reactivar", response_model=InsumoResponse)
def reactivar_insumo(
    insumo_id: int,
    current_user: AuthenticatedUser = Depends(require_roles("admin_org")),
) -> InsumoResponse:
    """Reactiva un insumo de la organización; esta acción se reserva al administrador."""
    with get_db_connection() as conn:
        existing = _get_org_insumo_or_404(conn, insumo_id, current_user.org_id)
        if existing["activo"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El insumo ya está activo.",
            )
        updated = conn.execute(
            """
            UPDATE insumos
            SET activo = TRUE, updated_at = NOW()
            WHERE id = %s AND org_id = %s AND activo = FALSE
            RETURNING id, org_id, codigo, nombre, categoria, unidad,
                      stock_actual, stock_minimo, activo, created_at, updated_at
            """,
            (insumo_id, current_user.org_id),
        ).fetchone()

    record_supply_event(
        org_slug=current_user.org_slug,
        insumo_id=updated["id"],
        insumo_codigo=updated["codigo"],
        tipo_evento="INSUMO_REACTIVADO",
        actor_email=current_user.email,
        actor_rol=current_user.rol,
        detalle=f"Reactivación del insumo '{updated['nombre']}' por administrador de organización.",
    )
    return InsumoResponse(**updated)


@router.post("/{insumo_id}/movimientos", response_model=MovimientoResponse, status_code=status.HTTP_201_CREATED)
def registrar_movimiento(
    insumo_id: int,
    payload: MovimientoCreate,
    current_user: AuthenticatedUser = Depends(require_roles("capturista")),
) -> MovimientoResponse:
    """Registra una entrada, salida o ajuste de inventario de forma transaccional."""
    with get_db_connection() as conn:
        insumo = conn.execute(
            """
            SELECT id, org_id, codigo, nombre, stock_actual, activo
            FROM insumos
            WHERE id = %s AND org_id = %s
            FOR UPDATE
            """,
            (insumo_id, current_user.org_id),
        ).fetchone()

        if not insumo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Insumo no encontrado en su organización.",
            )
        if not insumo["activo"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se pueden registrar movimientos sobre un insumo desactivado.",
            )

        if payload.tipo == "ENTRADA":
            nuevo_stock = insumo["stock_actual"] + payload.cantidad
        elif payload.tipo == "SALIDA":
            if insumo["stock_actual"] < payload.cantidad:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Stock insuficiente para realizar la salida solicitada.",
                )
            nuevo_stock = insumo["stock_actual"] - payload.cantidad
        else:  # AJUSTE: establece el stock exacto positivo
            nuevo_stock = payload.cantidad

        conn.execute(
            "UPDATE insumos SET stock_actual = %s, updated_at = NOW() WHERE id = %s AND org_id = %s",
            (nuevo_stock, insumo_id, current_user.org_id),
        )
        mov = conn.execute(
            """
            INSERT INTO movimientos_inventario (org_id, insumo_id, usuario_id, tipo, cantidad, motivo)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, insumo_id, usuario_id, tipo, cantidad, motivo, created_at
            """,
            (current_user.org_id, insumo_id, current_user.id, payload.tipo, payload.cantidad, payload.motivo),
        ).fetchone()

    record_supply_event(
        org_slug=current_user.org_slug,
        insumo_id=insumo["id"],
        insumo_codigo=insumo["codigo"],
        tipo_evento=f"MOVIMIENTO_{payload.tipo}",
        actor_email=current_user.email,
        actor_rol=current_user.rol,
        detalle=f"{payload.tipo} de {payload.cantidad} unidades ({payload.motivo}). Stock resultante: {nuevo_stock}.",
    )
    return MovimientoResponse(usuario_email=current_user.email, **mov)


@router.get("/{insumo_id}/movimientos", response_model=list[MovimientoResponse])
def listar_movimientos_insumo(
    insumo_id: int,
    current_user: AuthenticatedUser = Depends(require_roles(*ALL_ROLES)),
) -> list[MovimientoResponse]:
    """Lista movimientos de un insumo perteneciente a la organización del usuario."""
    with get_db_connection() as conn:
        _get_org_insumo_or_404(conn, insumo_id, current_user.org_id)
        rows = conn.execute(
            """
            SELECT m.id, m.org_id, m.insumo_id, m.usuario_id, u.email AS usuario_email,
                   m.tipo, m.cantidad, m.motivo, m.created_at
            FROM movimientos_inventario m
            JOIN usuarios u ON u.id = m.usuario_id
            WHERE m.insumo_id = %s AND m.org_id = %s
            ORDER BY m.created_at DESC, m.id DESC
            """,
            (insumo_id, current_user.org_id),
        ).fetchall()
    return [MovimientoResponse(**r) for r in rows]
