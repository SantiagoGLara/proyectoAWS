# Contexto del proyecto

## Propósito

Proyecto integrador AWS con dos aplicaciones independientes:

- **MediStock SaaS**: sistema web de inventario médico multi-organización. Clínica Norte y Clínica Sur usan la misma aplicación; el servidor aplica aislamiento de datos y roles (`admin_org`, `capturista`, `lector`).
- **HorarioCheck PaaS**: aplicación FastAPI independiente, publicada en Elastic Beanstalk para demostrar el ciclo `v1 → v2 → v1` y un endpoint `/health`.

La especificación entregada por el usuario es `Práctica  SaaS seguro y una aplicación PaaS en AWS .pdf` (fuera del repositorio). Los requisitos están resumidos en `docs/01-propuesta-y-arquitectura.md`, `docs/02-investigacion-seguridad.md`, `docs/03-matriz-pruebas-P01-P11.md` y `docs/04-guia-demostracion-y-cierre.md`. La especificación describe lo que se debe entregar y demostrar; no autoriza por sí sola a crear recursos en AWS.

## Estructura

- `saas/backend/`: API FastAPI, autenticación JWT, RBAC, PostgreSQL, auditoría DynamoDB y pruebas unitarias.
- `saas/frontend/`: cliente web estático (HTML/CSS/JavaScript).
- `paas-eb/v1/`, `paas-eb/v2/`: versiones de HorarioCheck para Elastic Beanstalk.
- `infra/docker/`: certificados locales, configuración Nginx y PostgreSQL TLS para Docker.
- `infra/sql/`: esquema y roles de PostgreSQL.
- `infra/ec2/`: servicio systemd, Nginx y aprovisionamiento EC2 para SaaS.
- `infra/iam/`: políticas IAM para DynamoDB, CloudFront OAC y respaldos privados.
- `infra/aws/`: comandos de despliegue, respaldo/restauración y limpieza.
- `scripts/`: verificación de la matriz P01–P11.
- `docs/`: arquitectura, investigación de seguridad, pruebas y guion de demostración/cierre.
- `docker-compose.yml`, `.env.example`: entorno reproducible local.

## Prueba local

Requisitos: Docker Engine y Docker Compose, además de Python 3 para los scripts auxiliares. Desde la raíz:

```bash
cp .env.example .env
./infra/docker/generate-local-certs.sh
docker compose up -d --build
docker compose exec saas-backend python -m app.seed
```

URLs locales:

- SaaS (frontend y API por HTTPS): `https://localhost:8443`
- PaaS v1: `http://localhost:8001`
- PaaS v2: `http://localhost:8002`

Las credenciales de demostración y valores locales están definidos en `.env.example` y `docs/04-guia-demostracion-y-cierre.md`; solo deben usarse en el entorno local. El certificado local puede requerir aceptar la advertencia del navegador o confiar manualmente en la CA local.

Para revisar las pruebas después de levantar el entorno:

```bash
docker compose run --rm --no-deps -v "$(pwd)/saas/backend/tests:/app/tests:ro" saas-backend python -m pytest -v
python3 scripts/run_p01_p11_verification.py
python3 paas-eb/scripts/measure_availability.py --url http://localhost:8001 --count 10 --interval 0.1
```

Para apagar el entorno local: `docker compose down`. Para borrar también los datos locales de PostgreSQL/DynamoDB: `docker compose down -v`.

## Arquitectura objetivo de AWS (según la especificación)

- Frontend estático en S3 privado, bloqueando acceso público, con cifrado y CloudFront OAC.
- Backend SaaS en EC2 Linux, proceso bajo usuario sin privilegios, Nginx/HTTPS, registros y Security Group restringido.
- PostgreSQL en RDS privado con cifrado en reposo, TLS y permisos mínimos; la documentación contempla PostgreSQL privado en EC2 como alternativa si RDS no está disponible.
- DynamoDB para auditoría, con clave de partición por organización y rol de instancia limitado a las acciones necesarias.
- HorarioCheck en Elastic Beanstalk, instancia única suficiente para la demostración, con publicación y rollback `v1 → v2 → v1`.
- CloudTrail para eventos de administración. DNS puede usar los nombres asignados por AWS; Route 53/dominio propio es opcional según la práctica.

La elegibilidad, cuotas, créditos y precios del plan gratuito dependen de la cuenta y pueden cambiar. Antes de cada despliegue, revisar AWS Billing/Free Tier y la estimación de recursos. Evitar dominio/zona Route 53 si no se necesitan. Al terminar la demostración, seguir el inventario de eliminación en `docs/04-guia-demostracion-y-cierre.md` y confirmar que no quedan recursos facturables.

## Guía para futuras modificaciones

- Leer este archivo y el documento de `docs/` relacionado antes de cambiar comportamiento o infraestructura.
- Mantener el aislamiento multi-organización en el servidor: organización derivada de la identidad autenticada; nunca confiar en `org_id` o `org_slug` del cliente. La reactivación de insumos corresponde solo a `admin_org`; la baja lógica y los movimientos corresponden a `capturista`.
- Mantener validación estricta, consultas parametrizadas, separación entre migrador y cuenta de ejecución, TLS para PostgreSQL y mínimo privilegio IAM.
- No añadir secretos, claves privadas, certificados reales ni `.env` al repositorio. Usar `.env.example` como plantilla sin credenciales reales.
- No ejecutar `infra/aws/aws-cli-commands.sh` ni otros comandos que creen/modifiquen recursos sin una solicitud explícita del usuario y una revisión previa de región, nombres, cargos potenciales y limpieza. El script contiene aprovisionamiento y deja partes de CloudFront para completar; no representa un despliegue automático completo.
- No afirmar que AWS está desplegado porque las pruebas locales pasen. La matriz `docs/03-matriz-pruebas-P01-P11.md` separa evidencia local de capturas aún pendientes en AWS.

## Documentos de referencia

- `README.md`: instrucciones rápidas de ejecución.
- `docs/01-propuesta-y-arquitectura.md`: definición funcional y arquitectura.
- `docs/02-investigacion-seguridad.md`: controles y fundamento.
- `docs/03-matriz-pruebas-P01-P11.md`: pruebas y evidencias local/AWS.
- `docs/04-guia-demostracion-y-cierre.md`: demostración y retiro de recursos.

