#!/usr/bin/env python3
"""
Script automatizado de verificación integral (P01-P11) sobre el entorno Docker local.
Ejecuta pruebas funcionales, de aislamiento multi-tenant, RBAC, DAC, TLS, DynamoDB,
PaaS v1/v2, observabilidad por Request-ID y respaldo/restauración.
"""

import json
import os
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_HTTPS = "https://localhost:8443"
BASE_HTTP = "http://localhost:8080"
PAAS_V1 = "http://localhost:8001"
PAAS_V2 = "http://localhost:8002"
DEMO_PASSWORD = os.environ.get("SEED_DEMO_PASSWORD", "DemoClinica2026!")

# Contexto SSL usando nuestra CA local generada para Nginx/Postgres
ROOT_DIR = Path(__file__).resolve().parent.parent
CA_CERT = ROOT_DIR / "infra" / "docker" / "certs" / "ca.crt"
SSL_CTX = ssl.create_default_context(cafile=str(CA_CERT)) if CA_CERT.exists() else ssl._create_unverified_context()


def http_json(url: str, method: str = "GET", body: dict | None = None, token: str | None = None, use_ssl_ctx: bool = True):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = SSL_CTX if (url.startswith("https://") and use_ssl_ctx) else None
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.headers), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return exc.code, dict(exc.headers), json.loads(raw) if raw else {}


def login(email: str) -> str:
    code, _, data = http_json(
        f"{BASE_HTTPS}/api/auth/login",
        method="POST",
        body={"email": email, "password": DEMO_PASSWORD},
    )
    assert code == 200, f"Login falló para {email}: HTTP {code} {data}"
    return data["access_token"]


def run_psql(user: str, password: str, db: str, sql: str, sslmode: str = "verify-full") -> subprocess.CompletedProcess:
    cmd = [
        "docker", "exec",
        "-e", f"PGPASSWORD={password}",
        "-e", f"PGSSLMODE={sslmode}",
    ]
    if sslmode in ("verify-ca", "verify-full"):
        cmd += ["-e", "PGSSLROOTCERT=/var/lib/postgresql/ssl/ca.crt"]
    cmd += [
        "medistock-postgres",
        "psql", "-h", "localhost", "-U", user, "-d", db, "-t", "-A", "-c", sql,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def main() -> None:
    results: list[tuple[str, str, str]] = []

    token_cap_a = login("captura@norte.medistock.local")
    token_lec_a = login("lector@norte.medistock.local")
    token_adm_a = login("admin@norte.medistock.local")
    token_cap_b = login("captura@sur.medistock.local")
    token_adm_b = login("admin@sur.medistock.local")

    # P01: Capturista de A crea registro válido -> PostgreSQL org A + evento DynamoDB
    unique_code = f"CAT-P01-{int(time.time())}"
    code, headers_p01, created = http_json(
        f"{BASE_HTTPS}/api/insumos",
        method="POST",
        token=token_cap_a,
        body={
            "codigo": unique_code,
            "nombre": "Catéter Venoso 20G",
            "categoria": "Curación",
            "unidad": "piezas",
            "stock_actual": 30,
            "stock_minimo": 10,
        },
    )
    assert code == 201 and created["org_id"] == 1, f"P01 falló: {code} {created}"
    insumo_a_id = created["id"]
    req_id_p01 = headers_p01.get("X-Request-ID") or headers_p01.get("x-request-id", "")

    code_h, _, hist_a = http_json(f"{BASE_HTTPS}/api/historial?insumo_id={insumo_a_id}", token=token_cap_a)
    assert code_h == 200 and any(e["insumo_codigo"] == unique_code for e in hist_a), f"P01 DynamoDB falló: {hist_a}"
    results.append(("P01", "PASS", f"Insumo id={insumo_a_id} creado en org=clinica-norte y evento registrado en DynamoDB (Request-ID: {req_id_p01})"))

    # P02: Lector de A consulta y luego intenta modificar -> 200 en consulta, 403 en PUT
    code_get, _, item_get = http_json(f"{BASE_HTTPS}/api/insumos/{insumo_a_id}", token=token_lec_a)
    code_put, _, err_put = http_json(
        f"{BASE_HTTPS}/api/insumos/{insumo_a_id}",
        method="PUT",
        token=token_lec_a,
        body={"nombre": "Intento Lector"},
    )
    _, _, item_after = http_json(f"{BASE_HTTPS}/api/insumos/{insumo_a_id}", token=token_lec_a)
    assert code_get == 200 and code_put == 403 and item_after["nombre"] == "Catéter Venoso 20G"
    results.append(("P02", "PASS", f"Lector obtuvo HTTP {code_get} en GET y HTTP {code_put} en PUT; nombre intacto"))

    # P03: Usuario de B intenta consultar/modificar registro de A y acceder a su historial
    c_b1, _, _ = http_json(f"{BASE_HTTPS}/api/insumos/{insumo_a_id}", token=token_cap_b)
    c_b2, _, _ = http_json(
        f"{BASE_HTTPS}/api/insumos/{insumo_a_id}",
        method="PUT",
        token=token_cap_b,
        body={"nombre": "Hack B"},
    )
    c_b3, _, _ = http_json(f"{BASE_HTTPS}/api/historial?insumo_id={insumo_a_id}", token=token_adm_b)
    c_b4, _, _ = http_json(f"{BASE_HTTPS}/api/insumos?org_slug=clinica-norte", token=token_adm_b)
    assert c_b1 == 404 and c_b2 == 404 and c_b3 == 404 and c_b4 == 403
    results.append(("P03", "PASS", f"Aislamiento B->A: GET={c_b1}, PUT={c_b2}, historial={c_b3}, ?org_slug=clinica-norte={c_b4}"))

    # P04: Sin sesión y entrada inválida con sesión autorizada
    c_noauth, _, _ = http_json(f"{BASE_HTTPS}/api/insumos")
    c_invalid, _, err_inv = http_json(
        f"{BASE_HTTPS}/api/insumos",
        method="POST",
        token=token_cap_a,
        body={"codigo": "BAD", "nombre": "X", "categoria": "C", "unidad": "u", "stock_actual": -5, "stock_minimo": 1, "org_id": 2},
    )
    assert c_noauth == 401 and c_invalid == 422
    results.append(("P04", "PASS", f"Sin sesión HTTP {c_noauth}; entrada inválida/extra org_id HTTP {c_invalid} controlada"))

    # P05: HTTPS gateway (simula CloudFront HTTPS) y redirección HTTP -> HTTPS
    req_https = urllib.request.Request(f"{BASE_HTTPS}/")
    with urllib.request.urlopen(req_https, context=SSL_CTX, timeout=5) as resp:
        assert resp.status == 200 and "MediStock SaaS" in resp.read().decode("utf-8")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        opener.open(f"{BASE_HTTP}/")
        raise AssertionError("Se esperaba redirección 301 en HTTP 8080")
    except urllib.error.HTTPError as exc:
        assert exc.code == 301
    results.append(("P05", "PASS", "Gateway HTTPS 8443 responde 200 y HTTP 8080 redirige 301 -> HTTPS (en AWS se complementa con OAC S3 403 directo)"))

    # P06: Conexión PostgreSQL TLS verificada vs rechazo sin TLS
    p6_ok = run_psql("medistock_app", os.environ.get("PG_APP_PASSWORD", "AppRuntimePass123!"), "medistock_db",
                     "SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();", sslmode="verify-full")
    p6_nossl = run_psql("medistock_app", os.environ.get("PG_APP_PASSWORD", "AppRuntimePass123!"), "medistock_db",
                        "SELECT 1;", sslmode="disable")
    assert p6_ok.returncode == 0 and p6_ok.stdout.strip().startswith("t|TLSv1")
    assert p6_nossl.returncode != 0
    results.append(("P06", "PASS", f"TLS verificado ({p6_ok.stdout.strip()}) y conexión sslmode=disable rechazada"))

    # P07: DAC GRANT/REVOKE SELECT y verificación de que medistock_app no puede CREATE TABLE
    mig_pw = os.environ.get("PG_MIGRATOR_PASSWORD", "MigratorPass123!")
    dac_pw = os.environ.get("PG_DAC_TESTER_PASSWORD", "DacTesterPass123!")
    app_pw = os.environ.get("PG_APP_PASSWORD", "AppRuntimePass123!")

    run_psql("medistock_migrator", mig_pw, "medistock_db", "GRANT SELECT ON TABLE dac_prueba_auditoria TO medistock_dac_tester;")
    dac_allow = run_psql("medistock_dac_tester", dac_pw, "medistock_db", "SELECT etiqueta FROM dac_prueba_auditoria;")
    run_psql("medistock_migrator", mig_pw, "medistock_db", "REVOKE SELECT ON TABLE dac_prueba_auditoria FROM medistock_dac_tester;")
    dac_deny = run_psql("medistock_dac_tester", dac_pw, "medistock_db", "SELECT etiqueta FROM dac_prueba_auditoria;")
    app_ddl = run_psql("medistock_app", app_pw, "medistock_db", "CREATE TABLE intento_ilegal (id int);")

    assert dac_allow.returncode == 0 and "dac-demo-1" in dac_allow.stdout
    assert dac_deny.returncode != 0 and "permission denied" in dac_deny.stderr
    assert app_ddl.returncode != 0 and "permission denied" in app_ddl.stderr
    results.append(("P07", "PASS", "DAC GRANT SELECT permitido, REVOKE SELECT denegado, y medistock_app sin permiso CREATE TABLE"))

    # P08: DynamoDB operación permitida vs política IAM sin DeleteItem
    policy_doc = json.loads((ROOT_DIR / "infra" / "iam" / "ec2-saas-dynamodb-policy.json").read_text(encoding="utf-8"))
    actions = policy_doc["Statement"][0]["Action"]
    assert set(actions) == {"dynamodb:PutItem", "dynamodb:Query"}
    assert "dynamodb:DeleteItem" not in actions and "dynamodb:Scan" not in actions
    results.append(("P08", "PASS", f"DynamoDB PutItem/Query verificados en API; política IAM acotada exclusivamente a {actions}"))

    # P09: PaaS v1 -> v2 -> v1 comportamiento, /health sin fuga y disponibilidad
    h1_c, h1_h, h1_d = http_json(f"{PAAS_V1}/health")
    assert h1_c == 200 and h1_d == {"status": "ok"}
    sample_payload = {
        "bloques": [{"dia": "Lunes", "hora_inicio": "09:00", "hora_fin": "17:00", "tipo": "laboral", "fecha": "2026-09-16"}]
    }
    v1_c, _, v1_d = http_json(f"{PAAS_V1}/api/validar", method="POST", body=sample_payload)
    v2_c, _, v2_d = http_json(f"{PAAS_V2}/api/validar", method="POST", body=sample_payload)
    assert v1_c == 200 and v1_d["version"] == "v1.0.0" and v1_d["valido"] is True
    assert v2_c == 200 and v2_d["version"] == "v2.0.0" and v2_d["valido"] is False and len(v2_d["errores"]) == 2
    results.append(("P09", "PASS", f"Misma entrada: v1 valido={v1_d['valido']}, v2 valido={v2_d['valido']} ({len(v2_d['errores'])} reglas nuevas); /health=200"))

    # P10: Trazabilidad por X-Request-ID en logs sin secretos
    logs_proc = subprocess.run(["docker", "logs", "medistock-saas-backend"], capture_output=True, text=True, check=True)
    assert req_id_p01 and req_id_p01 in logs_proc.stdout
    assert DEMO_PASSWORD not in logs_proc.stdout
    results.append(("P10", "PASS", f"Request-ID {req_id_p01} localizado en logs JSON de aplicación sin secretos"))

    # P11: Respaldo y restauración en base temporal con comparación de registro
    admin_pw = os.environ.get("PG_ADMIN_PASSWORD", "LocalAdminPass123!")
    dump_proc = subprocess.run(
        ["docker", "exec", "-e", f"PGPASSWORD={mig_pw}", "medistock-postgres",
         "pg_dump", "-U", "medistock_migrator", "-d", "medistock_db", "--no-owner", "--no-privileges"],
        capture_output=True, text=True, check=True,
    )
    run_psql("postgres", admin_pw, "postgres", "DROP DATABASE IF EXISTS medistock_restore_verify;")
    cr_proc = run_psql("postgres", admin_pw, "postgres", "CREATE DATABASE medistock_restore_verify OWNER medistock_migrator;")
    assert cr_proc.returncode == 0, f"Error creando BD temporal: {cr_proc.stderr}"
    restore_proc = subprocess.run(
        ["docker", "exec", "-i", "-e", f"PGPASSWORD={mig_pw}", "medistock-postgres",
         "psql", "-U", "medistock_migrator", "-d", "medistock_restore_verify", "-v", "ON_ERROR_STOP=1"],
        input=dump_proc.stdout, capture_output=True, text=True, check=True,
    )
    _ = restore_proc
    orig_row = run_psql("medistock_migrator", mig_pw, "medistock_db", f"SELECT codigo, nombre, stock_actual FROM insumos WHERE id = {insumo_a_id};").stdout.strip()
    rest_row = run_psql("medistock_migrator", mig_pw, "medistock_restore_verify", f"SELECT codigo, nombre, stock_actual FROM insumos WHERE id = {insumo_a_id};").stdout.strip()
    run_psql("postgres", admin_pw, "postgres", "DROP DATABASE IF EXISTS medistock_restore_verify;")
    assert orig_row == rest_row and unique_code in orig_row
    results.append(("P11", "PASS", f"Registro restaurado idéntico al original: {rest_row}"))

    print("\n=== RESUMEN DE VERIFICACIÓN P01–P11 ===")
    for pid, status_str, detail in results:
        print(f"[{pid}] {status_str} -> {detail}")


if __name__ == "__main__":
    main()
