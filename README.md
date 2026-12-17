# Proyecto Integrador AWS: MediStock SaaS + HorarioCheck PaaS

Implementación completa de la práctica integradora de **SaaS seguro (IaaS + S3 + CloudFront OAC + RDS PostgreSQL + DynamoDB + IAM + Auditoría)** y **aplicación PaaS independiente en AWS Elastic Beanstalk (`v1 → v2 → v1`)**.

## Estructura del repositorio

- [saas/backend](file:///home/santifichi/Descargas/proyectoAWS/saas/backend): API REST en Python (FastAPI) con autenticación JWT, RBAC (`admin_org`, `capturista`, `lector`), aislamiento multi-organización en servidor, validación Pydantic (`extra="forbid"`), rate limiting, logs JSON con `X-Request-ID`, PostgreSQL TLS (`sslmode=verify-full`) y auditoría en DynamoDB (`pk = ORG#<org_slug>`).
- [saas/frontend](file:///home/santifichi/Descargas/proyectoAWS/saas/frontend): Aplicación web estática (HTML/CSS/JS) para alojarse en bucket S3 privado detrás de CloudFront con Origin Access Control (OAC).
- [paas-eb](file:///home/santifichi/Descargas/proyectoAWS/paas-eb): Segunda aplicación independiente (*HorarioCheck*, validador de horarios sin base de datos) con versiones [v1](file:///home/santifichi/Descargas/proyectoAWS/paas-eb/v1), [v2](file:///home/santifichi/Descargas/proyectoAWS/paas-eb/v2) y scripts de empaquetado `.zip` y medición de disponibilidad (`/health`).
- [infra/sql](file:///home/santifichi/Descargas/proyectoAWS/infra/sql): Esquema relacional para `medistock_migrator`, roles con mínimo privilegio para `medistock_app` (sin `CREATE`) y tabla de prueba DAC (`GRANT/REVOKE SELECT`).
- [infra/iam](file:///home/santifichi/Descargas/proyectoAWS/infra/iam): Políticas IAM de mínimo privilegio (EC2→DynamoDB solo `PutItem`/`Query`, CloudFront OAC→S3, S3 respaldos cifrados).
- [infra/ec2](file:///home/santifichi/Descargas/proyectoAWS/infra/ec2) y [infra/aws](file:///home/santifichi/Descargas/proyectoAWS/infra/aws): Scripts de aprovisionamiento Linux con usuario sin privilegios `medistock`, Nginx HTTPS, respaldo/recuperación y limpieza de recursos AWS.
- [docs](file:///home/santifichi/Descargas/proyectoAWS/docs):
  0. [00-indice-de-entrega.md](file:///home/santifichi/Descargas/proyectoAWS/docs/00-indice-de-entrega.md)
  1. [01-propuesta-y-arquitectura.md](file:///home/santifichi/Descargas/proyectoAWS/docs/01-propuesta-y-arquitectura.md)
  2. [02-investigacion-seguridad.md](file:///home/santifichi/Descargas/proyectoAWS/docs/02-investigacion-seguridad.md)
  3. [03-matriz-pruebas-P01-P11.md](file:///home/santifichi/Descargas/proyectoAWS/docs/03-matriz-pruebas-P01-P11.md)
  4. [04-guia-demostracion-y-cierre.md](file:///home/santifichi/Descargas/proyectoAWS/docs/04-guia-demostracion-y-cierre.md)

## Ejecución y verificación local reproducible (Docker + PostgreSQL TLS + DynamoDB Local)

```bash
# 1. Copiar variables sin secretos (opcional si se usan valores por defecto locales)
cp .env.example .env

# 2. Generar certificados TLS locales (CA + PostgreSQL + Nginx HTTPS)
./infra/docker/generate-local-certs.sh

# 3. Levantar todo el entorno (PostgreSQL TLS, DynamoDB Local, SaaS API, Nginx HTTPS, PaaS v1 y v2)
docker compose up -d --build

# 4. Cargar organizaciones y usuarios de prueba
docker compose exec saas-backend python -m app.seed

# 5. Ejecutar pruebas unitarias y matriz integral P01–P11
docker compose run --rm --no-deps -v "$(pwd)/saas/backend/tests:/app/tests:ro" saas-backend python -m pytest -v
python3 scripts/run_p01_p11_verification.py
python3 paas-eb/scripts/measure_availability.py --url http://localhost:8001 --count 10 --interval 0.1
```

- **Frontend y API SaaS (HTTPS)**: `https://localhost:8443`
- **PaaS v1 / v2 local**: `http://localhost:8001` y `http://localhost:8002`

## Empaquetado y despliegue en AWS

1. Generar paquetes `.zip` para Elastic Beanstalk:
   ```bash
   python3 paas-eb/scripts/package_versions.py
   ```
2. Seguir la secuencia de comandos y políticas en [aws-cli-commands.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/aws/aws-cli-commands.sh) y [setup-ec2.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/ec2/setup-ec2.sh).
3. Al finalizar la evaluación, ejecutar [cleanup-aws.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/aws/cleanup-aws.sh) y validar el checklist en [04-guia-demostracion-y-cierre.md](file:///home/santifichi/Descargas/proyectoAWS/docs/04-guia-demostracion-y-cierre.md).
