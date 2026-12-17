"""Gestión de conexiones seguras (TLS) a PostgreSQL usando la cuenta de ejecución."""

import os
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings


def _build_conn_kwargs() -> dict:
    settings = get_settings()
    kwargs: dict = {
        "host": settings.pg_host,
        "port": settings.pg_port,
        "dbname": settings.pg_database,
        "user": settings.pg_app_user,
        "password": settings.pg_app_password,
        "sslmode": settings.pg_ssl_mode,
        "row_factory": dict_row,
        "connect_timeout": 5,
    }
    if settings.pg_ssl_root_cert and os.path.exists(settings.pg_ssl_root_cert):
        kwargs["sslrootcert"] = settings.pg_ssl_root_cert
    return kwargs


@contextmanager
def get_db_connection() -> Iterator[psycopg.Connection]:
    """Abre y cierra una conexión TLS parametrizada a PostgreSQL."""
    conn = psycopg.connect(**_build_conn_kwargs())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
