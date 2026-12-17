"""Acceso a Amazon DynamoDB con clave de partición por organización y mínimo privilegio."""

import uuid
from datetime import datetime, timezone
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.config import get_settings


def _get_dynamodb_resource():
    settings = get_settings()
    kwargs: dict[str, Any] = {"region_name": settings.aws_region}
    if settings.dynamodb_endpoint_url:
        kwargs["endpoint_url"] = settings.dynamodb_endpoint_url
    return boto3.resource("dynamodb", **kwargs)


def _get_table():
    settings = get_settings()
    return _get_dynamodb_resource().Table(settings.dynamodb_table_name)


def build_org_pk(org_slug: str) -> str:
    """Construye en el servidor la clave de partición ligada a la organización autorizada."""
    return f"ORG#{org_slug}"


def build_event_sk(insumo_id: int, created_at_iso: str, event_id: str) -> str:
    """Construye la clave de ordenamiento por insumo y marca temporal."""
    return f"INSUMO#{insumo_id:08d}#{created_at_iso}#{event_id}"


def ensure_local_table_if_configured() -> None:
    """Crea la tabla únicamente cuando se usa DynamoDB Local (pruebas Docker)."""
    settings = get_settings()
    if not settings.dynamodb_endpoint_url:
        return
    client = boto3.client(
        "dynamodb",
        region_name=settings.aws_region,
        endpoint_url=settings.dynamodb_endpoint_url,
    )
    existing = client.list_tables().get("TableNames", [])
    if settings.dynamodb_table_name in existing:
        return
    try:
        client.create_table(
            TableName=settings.dynamodb_table_name,
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ResourceInUseException":
            raise


def record_supply_event(
    *,
    org_slug: str,
    insumo_id: int,
    insumo_codigo: str,
    tipo_evento: str,
    actor_email: str,
    actor_rol: str,
    detalle: str,
) -> dict[str, Any]:
    """Registra un evento de inventario en DynamoDB (solo requiere dynamodb:PutItem)."""
    event_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()
    item = {
        "pk": build_org_pk(org_slug),
        "sk": build_event_sk(insumo_id, now_iso, event_id),
        "event_id": event_id,
        "org_slug": org_slug,
        "insumo_id": insumo_id,
        "insumo_codigo": insumo_codigo,
        "tipo_evento": tipo_evento,
        "actor_email": actor_email,
        "actor_rol": actor_rol,
        "detalle": detalle,
        "created_at": now_iso,
    }
    _get_table().put_item(Item=item)
    return item


def query_org_events(
    *,
    org_slug: str,
    insumo_id: int | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Consulta eventos exclusivamente dentro de la partición de la organización (solo dynamodb:Query)."""
    pk = build_org_pk(org_slug)
    if insumo_id is not None:
        key_cond = Key("pk").eq(pk) & Key("sk").begins_with(f"INSUMO#{insumo_id:08d}#")
    else:
        key_cond = Key("pk").eq(pk)

    response = _get_table().query(
        KeyConditionExpression=key_cond,
        Limit=limit,
        ScanIndexForward=False,
    )
    items = response.get("Items", [])
    items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return items
