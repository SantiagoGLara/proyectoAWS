"""Carga idempotente de organizaciones de prueba, usuarios con 3 roles e insumos iniciales."""

import os
import psycopg
from psycopg.rows import dict_row

from app.config import get_settings
from app.dynamo import ensure_local_table_if_configured, record_supply_event
from app.security import hash_password


def run_seed() -> None:
    settings = get_settings()
    demo_password = os.environ.get("SEED_DEMO_PASSWORD")
    if not demo_password:
        raise RuntimeError("Debe definir SEED_DEMO_PASSWORD en el entorno antes de ejecutar seed.py.")

    ensure_local_table_if_configured()

    conn_kwargs = {
        "host": settings.pg_host,
        "port": settings.pg_port,
        "dbname": settings.pg_database,
        "user": settings.pg_app_user,
        "password": settings.pg_app_password,
        "sslmode": settings.pg_ssl_mode,
        "row_factory": dict_row,
    }
    if settings.pg_ssl_root_cert and os.path.exists(settings.pg_ssl_root_cert):
        conn_kwargs["sslrootcert"] = settings.pg_ssl_root_cert

    orgs = [
        ("clinica-norte", "Clínica Norte"),
        ("clinica-sur", "Clínica Sur"),
    ]

    with psycopg.connect(**conn_kwargs) as conn:
        org_ids: dict[str, int] = {}
        for slug, nombre in orgs:
            row = conn.execute(
                """
                INSERT INTO organizaciones (slug, nombre)
                VALUES (%s, %s)
                ON CONFLICT (slug) DO UPDATE SET nombre = EXCLUDED.nombre
                RETURNING id
                """,
                (slug, nombre),
            ).fetchone()
            org_ids[slug] = row["id"]

        pw_hash = hash_password(demo_password)
        users = [
            ("clinica-norte", "admin@norte.medistock.local", "Ana Admin Norte", "admin_org"),
            ("clinica-norte", "captura@norte.medistock.local", "Carlos Captura Norte", "capturista"),
            ("clinica-norte", "lector@norte.medistock.local", "Lucía Lector Norte", "lector"),
            ("clinica-sur", "admin@sur.medistock.local", "Sofía Admin Sur", "admin_org"),
            ("clinica-sur", "captura@sur.medistock.local", "Diego Captura Sur", "capturista"),
            ("clinica-sur", "lector@sur.medistock.local", "Mateo Lector Sur", "lector"),
        ]
        for slug, email, nombre, rol in users:
            conn.execute(
                """
                INSERT INTO usuarios (org_id, email, nombre, password_hash, rol)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (email) DO NOTHING
                """,
                (org_ids[slug], email, nombre, pw_hash, rol),
            )

        initial_supplies = [
            ("clinica-norte", "GUAN-NIT-M", "Guantes de Nitrilo M (Caja x100)", "Protección", "cajas", 45, 15),
            ("clinica-norte", "JERI-5ML", "Jeringas Estériles 5 ml", "Curación", "piezas", 220, 50),
            ("clinica-sur", "CUB-KN95", "Cubrebocas KN95 Clínico", "Protección", "piezas", 180, 40),
            ("clinica-sur", "SOL-SAL-500", "Solución Salina 0.9% 500 ml", "Farmacia", "frascos", 60, 20),
        ]
        for slug, codigo, nombre, cat, unidad, stock_act, stock_min in initial_supplies:
            existing = conn.execute(
                "SELECT id FROM insumos WHERE org_id = %s AND codigo = %s",
                (org_ids[slug], codigo),
            ).fetchone()
            if not existing:
                row = conn.execute(
                    """
                    INSERT INTO insumos (org_id, codigo, nombre, categoria, unidad, stock_actual, stock_minimo)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (org_ids[slug], codigo, nombre, cat, unidad, stock_act, stock_min),
                ).fetchone()
                record_supply_event(
                    org_slug=slug,
                    insumo_id=row["id"],
                    insumo_codigo=codigo,
                    tipo_evento="INSUMO_CREADO",
                    actor_email=f"captura@{slug.split('-')[1]}.medistock.local",
                    actor_rol="capturista",
                    detalle=f"Carga inicial de '{nombre}' con stock {stock_act} {unidad}.",
                )
        conn.commit()
    print("Seed completado correctamente para clinica-norte y clinica-sur.")


if __name__ == "__main__":
    run_seed()
