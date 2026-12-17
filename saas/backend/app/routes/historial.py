"""Consulta del historial de eventos en Amazon DynamoDB aislado por organización."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db import get_db_connection
from app.dynamo import query_org_events
from app.schemas import EventoHistorialResponse
from app.security import AuthenticatedUser, require_roles

router = APIRouter(prefix="/api/historial", tags=["Historial DynamoDB"])


@router.get("", response_model=list[EventoHistorialResponse])
def consultar_historial(
    insumo_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: AuthenticatedUser = Depends(require_roles("admin_org", "capturista", "lector")),
) -> list[EventoHistorialResponse]:
    """Consulta eventos en DynamoDB usando la clave de partición ORG#<org_slug> construida en el servidor."""
    if insumo_id is not None:
        with get_db_connection() as conn:
            row = conn.execute(
                "SELECT id FROM insumos WHERE id = %s AND org_id = %s",
                (insumo_id, current_user.org_id),
            ).fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Insumo no encontrado en su organización.",
            )

    items = query_org_events(
        org_slug=current_user.org_slug,
        insumo_id=insumo_id,
        limit=limit,
    )
    return [
        EventoHistorialResponse(
            event_id=item["event_id"],
            org_slug=item["org_slug"],
            insumo_id=int(item["insumo_id"]),
            insumo_codigo=item["insumo_codigo"],
            tipo_evento=item["tipo_evento"],
            actor_email=item["actor_email"],
            actor_rol=item["actor_rol"],
            detalle=item["detalle"],
            created_at=item["created_at"],
        )
        for item in items
    ]
