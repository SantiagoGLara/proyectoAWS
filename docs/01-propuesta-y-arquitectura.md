# 1. Propuesta, Arquitectura SaaS e Infraestructura AWS

## 1.1 Ficha de la Propuesta (Actividad A — SaaS)

| Elemento | Definición |
|---|---|
| **Nombre del proyecto** | **MediStock SaaS** — Sistema de control de inventario e insumos médicos multi-organización |
| **Problema que resuelve** | Las clínicas pequeñas y medianas gestionan sus insumos (guantes, jeringas, cubrebocas, soluciones) en hojas de cálculo aisladas, sin trazabilidad de entradas/salidas ni separación de permisos. MediStock ofrece una plataforma web única donde múltiples clínicas operan desde la **misma URL** con aislamiento estricto de datos. |
| **Organizaciones de prueba** | 1. **Clínica Norte** (`org_slug = clinica-norte`)<br>2. **Clínica Sur** (`org_slug = clinica-sur`) |
| **Roles en la aplicación** | • **Administrador de organización (`admin_org`)**: gestiona miembros y roles de su organización, consulta sus insumos e historial y puede reactivar insumos dados de baja.<br>• **Capturista (`capturista`)**: crea, actualiza, da de baja lógica insumos y registra movimientos (`ENTRADA`, `SALIDA`, `AJUSTE`) en su organización.<br>• **Lector (`lector`)**: consulta únicamente los insumos, movimientos e historial de su organización. |
| **Flujo principal** | 1. El usuario inicia sesión en la URL única del SaaS (`/api/auth/login`).<br>2. El servidor valida sus credenciales (PBKDF2-SHA256) y obtiene `org_id`, `org_slug` y `rol` desde PostgreSQL, emitiendo un JWT firmado.<br>3. En cada operación (`/api/insumos`, `/api/usuarios`, `/api/historial`), el servidor deriva el alcance de organización a partir del usuario autenticado en BD.<br>4. Las operaciones de inventario actualizan `insumos` y `movimientos_inventario` en PostgreSQL de forma transaccional y registran un evento de auditoría en Amazon DynamoDB.<br>5. El historial se consulta filtrando por la clave de partición de la organización construida exclusivamente en el servidor. |

### Modelo de datos relacional (PostgreSQL / Amazon RDS)

El esquema definido en [01_schema_migrator.sql](file:///home/santifichi/Descargas/proyectoAWS/infra/sql/01_schema_migrator.sql) contiene cuatro tablas operativas relacionadas y una tabla auxiliar para demostración DAC (`dac_prueba_auditoria`):

```mermaid
erDiagram
    ORGANIZACIONES ||--o{ USUARIOS : "agrupa"
    ORGANIZACIONES ||--o{ INSUMOS : "posee"
    ORGANIZACIONES ||--o{ MOVIMIENTOS_INVENTARIO : "registra"
    INSUMOS ||--o{ MOVIMIENTOS_INVENTARIO : "tiene"
    USUARIOS ||--o{ MOVIMIENTOS_INVENTARIO : "ejecuta"

    ORGANIZACIONES {
        serial id PK
        varchar slug UK
        varchar nombre
        boolean activo
    }
    USUARIOS {
        serial id PK
        int org_id FK
        varchar email UK
        varchar nombre
        varchar password_hash
        varchar rol
        boolean activo
    }
    INSUMOS {
        serial id PK
        int org_id FK
        varchar codigo
        varchar nombre
        varchar categoria
        varchar unidad
        int stock_actual
        int stock_minimo
        boolean activo
    }
    MOVIMIENTOS_INVENTARIO {
        serial id PK
        int org_id FK
        int insumo_id FK
        int usuario_id FK
        varchar tipo
        int cantidad
        varchar motivo
        timestamptz created_at
    }
```

### Modelo no relacional (Amazon DynamoDB)

| Aspecto | Diseño implementado |
|---|---|
| **Tabla** | `medistock_eventos_auditoria` (cifrado en reposo habilitado SSE) |
| **Consulta que resuelve** | 1) Consultar todos los eventos de auditoría de una clínica.<br>2) Consultar el historial cronológico de eventos de un insumo específico dentro de su organización (`GET /api/historial?insumo_id=<id>`). |
| **Clave de partición (`pk`)** | `ORG#<org_slug>` (String). Siempre construida en el servidor (`build_org_pk` en [dynamo.py](file:///home/santifichi/Descargas/proyectoAWS/saas/backend/app/dynamo.py)) con la organización del usuario autenticado. |
| **Clave de ordenamiento (`sk`)** | `INSUMO#<insumo_id_08d>#<created_at_iso>#<event_id>` (String). Permite consultar todos los eventos de la partición o acotar a un insumo mediante `begins_with(sk, "INSUMO#<id>#")`. |

---

## 1.2 Arquitectura en AWS

```mermaid
flowchart TB
    User["Usuario / Navegador (HTTPS)"] --> DNS["DNS asignado por AWS / Route 53"]
    DNS --> CF["Amazon CloudFront (Terminación HTTPS)"]

    subgraph SaaS["Actividad A: MediStock SaaS"]
        CF -->|"Origen S3 con OAC (SigV4)"| S3Web["Amazon S3 Privado (Frontend estático, SSE-AES256, Block Public Access)"]
        CF -->|"Ruta /api/* sobre HTTPS"| EC2["Amazon EC2 Linux (Nginx TLS + Uvicorn usuario sin privilegios 'medistock')"]
        EC2 -->|"TLS verify-full + DML mínimo privilegio"| RDS["Amazon RDS PostgreSQL Privado (Cifrado en reposo, rds.force_ssl=1)"]
        EC2 -->|"IAM Instance Role (PutItem, Query)"| DDB["Amazon DynamoDB (pk = ORG#slug, cifrado SSE)"]
        RDS -.->|"Respaldos cifrados"| S3Bkp["Amazon S3 Privado de Respaldos (SSE-AES256)"]
    end

    subgraph Audit["Auditoría y Seguridad"]
        CT["AWS CloudTrail (Eventos de administración)"] -.-> SaaS
    end

    subgraph PaaS["Actividad B: HorarioCheck PaaS"]
        User -->|"HTTPS / Origen restringido"| EB["AWS Elastic Beanstalk (Python 3.12, v1 -> v2 -> v1, /health)"]
    end
```

### Inventario de componentes, nombres DNS y responsabilidades

| Componente | Servicio AWS | Nombre / Destino | Responsabilidad y controles |
|---|---|---|---|
| **Frontend estático** | Amazon S3 + CloudFront (OAC) | Bucket `medistock-<account>-static-web` → `https://<dist>.cloudfront.net` | Block Public Access activo, SSE-AES256, acceso exclusivo vía Origin Access Control (`s3:GetObject` con `AWS:SourceArn`). |
| **Backend SaaS (IaaS)** | Amazon EC2 (Linux) | Instancia pública restringida → `https://<ec2-dns>/api/` (o tras CloudFront `/api/*`) | Usuario Linux sin privilegios `medistock`, servicio `systemd` endurecido ([medistock-saas.service](file:///home/santifichi/Descargas/proyectoAWS/infra/ec2/medistock-saas.service)), Nginx TLS 1.2/1.3, logs JSON en `/var/log/medistock`, SSH limitado a IP autorizada. |
| **Base relacional** | Amazon RDS PostgreSQL (o EC2 fallback) | `<rds-endpoint>:5432` (sin acceso público) | Subred privada, Security Group solo desde SG de EC2, cifrado en reposo, `rds.force_ssl=1`, usuario de ejecución `medistock_app` sin DDL. |
| **Base NoSQL** | Amazon DynamoDB | Tabla `medistock_eventos_auditoria` | Cifrado SSE, clave `pk = ORG#<org_slug>`, IAM Role de EC2 limitado a `PutItem` y `Query` ([ec2-saas-dynamodb-policy.json](file:///home/santifichi/Descargas/proyectoAWS/infra/iam/ec2-saas-dynamodb-policy.json)). |
| **Respaldos** | Amazon S3 | Bucket `medistock-<account>-db-backups` | Bucket privado separado del frontend estático, política que exige `aws:SecureTransport` y SSE-AES256. |
| **Auditoría** | AWS CloudTrail + Logs App | CloudTrail Event History + `/var/log/medistock/app.log` | Eventos de administración de AWS en CloudTrail y correlación HTTP por `X-Request-ID` en logs JSON. |
| **Aplicación PaaS** | AWS Elastic Beanstalk | `http(s)://<env>.<region>.elasticbeanstalk.com` | Aplicación independiente FastAPI sin BD, desplegada en plataforma Python 3.12. Incluye `/health`; v1 aplica reglas básicas de horario y v2 agrega festivos, jornadas continuas de más de 6 horas y detección de traslapes entre varios bloques. El ciclo de publicación y recuperación es `v1 -> v2 -> v1` ([paas-eb](file:///home/santifichi/Descargas/proyectoAWS/paas-eb)). |

### Registro de condiciones en AWS Free Plan y configuración DNS

- **Plan / Región / Créditos**: Registrar antes de aprovisionar (`Plan: AWS Free Plan`, `Región recomendada: us-east-1`, `Créditos disponibles: <completar según consola Billing>`).
- **DNS sin compra de dominio**: Para evitar cargos de registro y zona hospedada en Route 53, se utilizan los nombres DNS asignados por AWS (`*.cloudfront.net`, `*.compute-1.amazonaws.com`, `*.elasticbeanstalk.com`). En caso de contar con dominio propio en Route 53, se crearían registros `ALIAS (A/AAAA)` apuntando a la distribución CloudFront para el dominio raíz (`app.tudominio.com`) y `CNAME` hacia el dominio de Elastic Beanstalk (`paas.tudominio.com`), validando certificados TLS mediante AWS Certificate Manager (ACM) en `us-east-1`.
- **Alternativa RDS**: Si el Free Plan de la cuenta no habilitara RDS, se incluye [postgres-ec2-fallback.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/ec2/postgres-ec2-fallback.sh) para desplegar PostgreSQL privado sobre EC2 con volumen EBS cifrado, `ssl=on` y `hostnossl reject`.

---

## 1.3 Comparación IaaS (EC2) vs PaaS (Elastic Beanstalk)

| Tarea operativa | En EC2 para MediStock SaaS (IaaS) | En Elastic Beanstalk para HorarioCheck (PaaS) |
|---|---|---|
| **Sistema operativo y parches** | Configurado manualmente por el estudiante (`dnf/apt update`, usuario `medistock`, permisos). | Aprovisionado y gestionado automáticamente por la plataforma Amazon Linux 2023 Python 3.12 de EB. |
| **Servidor web y proceso** | Instalación manual de Nginx, unidad `systemd` ([medistock-saas.service](file:///home/santifichi/Descargas/proyectoAWS/infra/ec2/medistock-saas.service)) y certificados TLS. | EB configura el proxy inverso y arranca `gunicorn`/`uvicorn` leyendo `Procfile` y `.ebextensions`. |
| **Publicación y rollback** | Copia manual de código, reinicio de servicio y rollback manual de directorio/commit. | Carga de archivo `.zip` (`v1` / `v2`) y restauración en un clic desde *Application Versions*. |
| **Monitoreo y salud** | Consulta manual de `systemctl status` y archivos `/var/log/medistock`. | Health check automático en `/health`, estados `Ok/Warning/Severe` y agregación de logs hacia CloudWatch. |
