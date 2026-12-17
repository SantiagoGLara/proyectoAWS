"""Pruebas unitarias de seguridad y lógica de negocio sin dependencias externas."""

import os
import pytest
from pydantic import ValidationError

os.environ.setdefault("JWT_SECRET_KEY", "unit_test_secret_key_32_bytes_minimum")
os.environ.setdefault("PG_APP_PASSWORD", "unit_test_pg_pass")

from app.dynamo import build_event_sk, build_org_pk
from app.rate_limit import SlidingWindowRateLimiter
from app.schemas import InsumoCreate, MovimientoCreate
from app.security import AuthenticatedUser, create_access_token, hash_password, verify_password


def test_password_hashing_and_verification():
    hashed = hash_password("MiClaveSegura2026!")
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("MiClaveSegura2026!", hashed) is True
    assert verify_password("OtraClave", hashed) is False


def test_jwt_token_contains_server_claims():
    import jwt
    from app.config import get_settings

    user = AuthenticatedUser(
        id=7,
        org_id=1,
        org_slug="clinica-norte",
        org_nombre="Clínica Norte",
        email="captura@norte.medistock.local",
        nombre="Carlos",
        rol="capturista",
    )
    token = create_access_token(user)
    settings = get_settings()
    decoded = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    assert decoded["sub"] == "7"
    assert decoded["org_slug"] == "clinica-norte"
    assert decoded["rol"] == "capturista"


def test_strict_schema_rejects_extra_org_id_and_negative_stock():
    with pytest.raises(ValidationError):
        InsumoCreate(
            codigo="JER-10ML",
            nombre="Jeringa",
            categoria="Curación",
            unidad="piezas",
            stock_actual=-1,
            stock_minimo=5,
        )

    # Rechaza intento de inyectar org_id desde el cuerpo (extra='forbid')
    with pytest.raises(ValidationError):
        InsumoCreate(
            codigo="JER-10ML",
            nombre="Jeringa",
            categoria="Curación",
            unidad="piezas",
            stock_actual=10,
            stock_minimo=5,
            org_id=2,
        )

    with pytest.raises(ValidationError):
        MovimientoCreate(tipo="SALIDA", cantidad=0, motivo="Inválido")


def test_dynamodb_key_builders():
    assert build_org_pk("clinica-norte") == "ORG#clinica-norte"
    sk = build_event_sk(12, "2026-12-05T10:00:00+00:00", "abc-123")
    assert sk.startswith("INSUMO#00000012#2026-12-05T10:00:00+00:00#abc-123")


def test_rate_limiter_blocks_after_threshold():
    limiter = SlidingWindowRateLimiter(limit_per_minute=3, window_seconds=60)
    assert limiter.allow("10.0.0.1")[0] is True
    assert limiter.allow("10.0.0.1")[0] is True
    assert limiter.allow("10.0.0.1")[0] is True
    allowed, retry = limiter.allow("10.0.0.1")
    assert allowed is False
    assert retry >= 1
    assert limiter.allow("10.0.0.2")[0] is True
