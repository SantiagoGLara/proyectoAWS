# 2. Investigación Aplicada e Implementación de Seguridad

## 2.1 Garantía de servicios web (Sección 3.1)

### Ficha resumen
- **Concepto**: Conjunto de propiedades que garantizan que un servicio web sea accesible para usuarios autorizados, responda de forma predecible ante entradas válidas e inválidas y permita diagnosticar y recuperar fallos operacionales (disponibilidad, seguridad, observabilidad y recuperación).
- **Fuentes oficiales**:
  - OWASP API Security Top 10 (2023): https://owasp.org/API-Security/
  - AWS CloudFront Origin Access Control (OAC): https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html
  - GitHub Validating Webhook Deliveries: https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries
- **Riesgo**: Exposición de datos sensibles en tránsito, acceso anónimo o entre organizaciones (BOLA/IDOR), denegación de servicio por exceso de peticiones y fallos silenciosos sin trazabilidad.
- **Control elegido**: Terminación HTTPS (TLS 1.2/1.3), autenticación JWT con validación en BD, autorización RBAC + alcance de organización, validación estricta Pydantic (`extra="forbid"`), rate limiting por IP (`429`), logs JSON con `X-Request-ID` sin secretos y `/health` mínimo sin fuga de configuración.
- **Evidencia**: Pruebas P01–P05, P09 y P10 en [03-matriz-pruebas-P01-P11.md](file:///home/santifichi/Descargas/proyectoAWS/docs/03-matriz-pruebas-P01-P11.md).

### Comparación: API REST vs SOAP vs Webhook

| Tipo | Qué se investiga | Cómo se relaciona con el proyecto |
|---|---|---|
| **API REST** | HTTPS obligatorio, autenticación por token, autorización por recurso/tenant, validación estricta de esquema y respuestas de error controladas (`401`/`403`/`404`/`422`/`429`). | Implementado en todas las rutas `/api/*` de MediStock SaaS. Una petición válida de `capturista` crea un insumo (`201`); un `lector` o usuario sin sesión o con entrada inválida recibe `403`, `401` o `422`. |
| **SOAP** | Contrato formal WSDL/XSD (define operaciones, tipos estrictos y espacios de nombres) y controles WS-Security a nivel de mensaje (firma XML, cifrado de elementos, *Timestamp/Nonce*) además de TLS en transporte. | Si MediStock integrara un ERP hospitalario vía SOAP, la validación Pydantic se sustituiría por validación contra el esquema XSD del WSDL y las cabeceras SOAP llevarían tokens/firmas WS-Security verificadas antes de ejecutar la lógica de negocio. |
| **Webhook** | Verificación criptográfica de firma HMAC (ej. `X-Hub-Signature-256`) sobre el cuerpo bruto usando comparación en tiempo constante, y manejo de idempotencia ante reintentos mediante identificador único de entrega (`X-Delivery-ID`). | Si un proveedor externo notificara recepciones de insumos mediante webhook, el receptor debería validar la firma HMAC-SHA256 con secreto compartido, rechazar firmas inválidas (`401`) y registrar el `delivery_id` en PostgreSQL/DynamoDB para no duplicar entradas de stock ante entregas repetidas. |

### Dos ejemplos reales documentados

1. **Validación de firmas en webhooks de GitHub (`X-Hub-Signature-256`)**
   - *Fuente*: [GitHub Docs — Validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries).
   - *Qué protege*: Autenticidad e integridad del payload; impide que un atacante envíe eventos falsificados a un endpoint público.
   - *Evidencia verificable*: Cálculo en el servidor de `HMAC-SHA256(secreto, raw_body)` y comparación con `hmac.compare_digest` frente a `X-Hub-Signature-256`; rechazo `401/403` si difiere.
   - *Aplicación al proyecto*: El mismo patrón de comparación en tiempo constante (`hmac.compare_digest`) se emplea en `verify_password` ([security.py](file:///home/santifichi/Descargas/proyectoAWS/saas/backend/app/security.py)) y se aplicaría a futuros webhooks de proveedores.

2. **Acceso firmado de Amazon CloudFront a origen privado S3 mediante OAC**
   - *Fuente*: [AWS Docs — Restricting access to an Amazon S3 origin](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html).
   - *Qué protege*: Impide el acceso directo anónimo al bucket S3 (evita eludir HTTPS, encabezados o controles de borde de CloudFront).
   - *Evidencia verificable*: CloudFront firma cada petición a S3 usando SigV4 mediante el Origin Access Control (OAC) y la política del bucket ([s3-cloudfront-oac-policy.json](file:///home/santifichi/Descargas/proyectoAWS/infra/iam/s3-cloudfront-oac-policy.json)) permite `s3:GetObject` únicamente a `cloudfront.amazonaws.com` con `AWS:SourceArn` de la distribución; una petición directa al endpoint S3 devuelve `403 AccessDenied`, mientras que por CloudFront devuelve `200 OK` por HTTPS.
   - *Aplicación al proyecto*: Implementado directamente para servir `saas/frontend/` desde S3 privado.

### Indicador de disponibilidad en laboratorio vs SLA de producción
- **Medición en laboratorio**: Se ejecuta `measure_availability.py` sobre `/health` (porcentaje de HTTP `200` en 10 comprobaciones) y se mide el tiempo de recuperación al revertir `v2 -> v1` en Elastic Beanstalk (ej. ~30–90 segundos de despliegue en instancia única).
- **Diferencia frente a producción**: Una prueba puntual en instancia única mide disponibilidad instantánea de laboratorio sin tolerancia a fallos de zona ni tráfico concurrente real. Un **SLA de producción** (ej. 99.9% = máx. 43.8 min de caída/mes) exige balanceador de carga (ALB), múltiples instancias en al menos 2 Zonas de Disponibilidad (Multi-AZ), despliegue *Blue/Green* o *Rolling* sin caída, RDS Multi-AZ, alarmas automatizadas y objetivos contractuales de RTO/RPO.

---

## 2.2 Aseguramiento de bases relacionales y no relacionales (Sección 3.2)

- **Comparación de modelos**:
  - **PostgreSQL (relacional)**: Organiza datos en tablas normalizadas (`organizaciones`, `usuarios`, `insumos`, `movimientos_inventario`), impone integridad referencial (`FOREIGN KEY`), unicidad por organización (`UNIQUE(org_id, codigo)`) y transacciones ACID para evitar saldos negativos.
  - **DynamoDB (NoSQL clave-valor / documento)**: Se diseña a partir del patrón de consulta. En MediStock se prioriza la consulta del historial de eventos dentro de una organización, modelando `pk = ORG#<org_slug>` y `sk = INSUMO#<id>#<fecha>#<uuid>`.

| Amenaza | Control implementado | Evidencia evaluable |
|---|---|---|
| **Manipulación de consultas SQL (SQLi)** | Consultas 100% parametrizadas con `psycopg` (`%s`) y validación estricta Pydantic. | Código en [insumos.py](file:///home/santifichi/Descargas/proyectoAWS/saas/backend/app/routes/insumos.py) + prueba P04 con entrada malformada rechazada (`422`) sin alterar BD. |
| **Exposición de PostgreSQL o cuentas privilegiadas** | Subred privada, Security Group restringido, separación entre `medistock_migrator` (DDL) y `medistock_app` (solo DML; `REVOKE CREATE ON SCHEMA public`). | [02_roles_least_privilege.sql](file:///home/santifichi/Descargas/proyectoAWS/infra/sql/02_roles_least_privilege.sql) + prueba P07 donde `medistock_app` recibe `permission denied` al intentar `CREATE TABLE`. |
| **Intercepción o exposición de datos almacenados** | Conexión TLS verificada (`sslmode=verify-full`, `rds.force_ssl=1` / `hostnossl reject`) y cifrado en reposo en RDS/EBS y DynamoDB SSE. | Prueba P06 (`pg_stat_ssl` activo y rechazo de `sslmode=disable`) + configuración SSE en DynamoDB/RDS. |
| **Lectura cruzada o permisos excesivos en DynamoDB** | Clave `pk = ORG#<org_slug>` construida en el servidor y política IAM restringida a `PutItem` y `Query`. | [dynamo.py](file:///home/santifichi/Descargas/proyectoAWS/saas/backend/app/dynamo.py) + [ec2-saas-dynamodb-policy.json](file:///home/santifichi/Descargas/proyectoAWS/infra/iam/ec2-saas-dynamodb-policy.json) (sin `DeleteItem` ni `Scan`) + P03/P08. |
| **Pérdida de datos o respaldos expuestos** | Respaldos lógicos `pg_dump` almacenados en bucket S3 privado separado con bloqueo público y cifrado AES256 + procedimiento de restauración. | [backup-and-restore.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/aws/backup-and-restore.sh) + prueba P11 de restauración en base temporal y cotejo de filas. |

---

## 2.3 Controles de acceso: MAC, DAC, RBAC y Debate (Sección 3.3)

| Modelo | Definición y fuente | Implementación / Análisis en el proyecto |
|---|---|---|
| **MAC — Control de Acceso Obligatorio** *(NIST CSRC / SELinux)* | Una política central del sistema impone etiquetas y reglas de seguridad que el propietario del recurso no puede modificar ni delegar. | **Análisis documentado de SELinux**: En RHEL/Amazon Linux, un servicio web como Nginx/Gunicorn se ejecuta bajo el dominio `httpd_t`. Aunque un archivo tenga permisos Unix `chmod 644` (DAC), si su contexto SELinux es `admin_home_t` o `shadow_t` en lugar de `httpd_sys_content_t` (o si el booleano `httpd_can_network_connect` está desactivado), el kernel deniega la lectura/conexión (`AVC: avc: denied`) porque la política MAC prevalece sobre los permisos tradicionales. |
| **DAC — Control de Acceso Discrecional** | El propietario de un objeto decide qué identidades tienen acceso a él dentro de las reglas del sistema. | **Demostración en PostgreSQL (P07)**: El propietario `medistock_migrator` otorga `GRANT SELECT ON TABLE dac_prueba_auditoria TO medistock_dac_tester` (lectura exitosa), luego ejecuta `REVOKE SELECT ...` y la siguiente consulta falla con `permission denied`. |
| **RBAC — Control de Acceso Basado en Roles** | Los permisos se asocian a funciones operativas (roles) y los usuarios heredan permisos según el rol asignado. | **Implementación en MediStock SaaS**: Roles `admin_org`, `capturista` y `lector` validados en cada endpoint mediante `require_roles(...)` ([security.py](file:///home/santifichi/Descargas/proyectoAWS/saas/backend/app/security.py)). El capturista administra el inventario operativo y el administrador puede reactivar bajas lógicas. Los permisos se comprueban en la API, además de ocultar acciones no disponibles en la interfaz. |

### Debate: ¿Por qué un Administrador de su organización sigue sin acceso a los datos de otra?

Un administrador de organización (`admin@norte.medistock.local`) tiene autoridad máxima **únicamente dentro de su ámbito lógico**, por cuatro capas independientes de separación:

1. **Roles de aplicación (RBAC)**: El rol `admin_org` define *qué acciones* puede realizar (gestionar usuarios/roles y consultar registros), no *sobre qué clientes* puede hacerlo.
2. **Ámbito de organización (Multi-tenancy)**: El servidor obtiene `org_id` y `org_slug` exclusivamente desde la membresía del usuario autenticado en PostgreSQL (`usuarios.org_id`). Toda consulta SQL filtra por `WHERE org_id = %s` y toda consulta DynamoDB construye `pk = ORG#<org_slug>` en el servidor. Así, incluso un `admin_org` de Clínica Norte recibe `403`/`404` si intenta leer un recurso o usuario de Clínica Sur.
3. **Privilegios SQL**: La API se conecta como `medistock_app`, una cuenta de ejecución sin privilegios de superusuario ni `CREATE/DROP`, lo que impide manipular esquemas o saltar restricciones si existiera un error de aplicación. Además, el administrador de una clínica jamás tiene acceso directo a credenciales SQL ni a consola de base de datos.
4. **Permisos IAM de infraestructura**: Ningún usuario final del SaaS posee credenciales IAM de AWS. El rol IAM pertenece únicamente a la instancia EC2 y está acotado a `dynamodb:PutItem` y `dynamodb:Query` sobre la tabla específica, sin capacidad de modificar recursos de red, buckets de respaldo o configuraciones de CloudFront.
