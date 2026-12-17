# 4. Guión de Demostración (≤ 5 min) y Procedimiento de Cierre

## 4.1 Guión de demostración en vivo / video (máximo 5 minutos)

| Bloque | Tiempo | Qué mostrar y demostrar |
|---|---|---|
| **1. Arquitectura y SaaS multi-clínica** | `0:00 – 1:15` | • Abrir la URL única de CloudFront (`https://<dist>.cloudfront.net`, o `https://localhost:8443` en entorno local).<br>• Mostrar el acceso directo anónimo a S3 rechazado (`403 AccessDenied`) frente al acceso HTTPS por CloudFront (`200 OK`, prueba **P05**).<br>• Iniciar sesión como `captura@norte.medistock.local` (Clínica Norte) y crear un insumo válido (**P01**); mostrar su registro en PostgreSQL y el evento generado en la pestaña **Historial (DynamoDB)**. |
| **2. Controles de acceso (RBAC) y aislamiento entre organizaciones** | `1:15 – 2:45` | • Iniciar sesión como `lector@norte.medistock.local`: consultar el insumo (`200 OK`) e intentar modificarlo vía API/curl recibiendo `403 Forbidden` (**P02**).<br>• Iniciar sesión en una segunda ventana/sesión como `captura@sur.medistock.local` (Clínica Sur): verificar que ve datos distintos e intentar consultar/editar el ID del insumo de Clínica Norte o pasar `?org_slug=clinica-norte`, mostrando el rechazo `404`/`403` (**P03**).<br>• Responder brevemente el debate de por qué incluso `admin@sur.medistock.local` no accede a datos de Clínica Norte (capas RBAC, multi-tenancy, SQL DML e IAM). |
| **3. Seguridad en bases de datos y auditoría** | `2:45 – 3:45` | • Mostrar verificación TLS en PostgreSQL (`pg_stat_ssl` activo y rechazo `sslmode=disable`, **P06**) y demostración DAC (`GRANT SELECT` -> lectura OK, `REVOKE SELECT` -> `permission denied`, **P07**).<br>• Mostrar política IAM de mínimo privilegio para DynamoDB (`PutItem` y `Query`, sin `DeleteItem`, **P08**) y correlación de `X-Request-ID` en logs JSON + evento en CloudTrail (**P10**). |
| **4. Aplicación PaaS en AWS Elastic Beanstalk (`v1 → v2 → v1`)** | `3:45 – 5:00` | • Mostrar `HorarioCheck` `v1.0.0` (`/health` = `200 {"status":"ok"}`) validando un bloque de lunes de `09:00–17:00` sin fecha específica (`valido: true`).<br>• Desplegar `v2.0.0` en Elastic Beanstalk y repetir exactamente la misma petición (`valido: false` porque la jornada continua supera 6 h sin receso).<br>• Restaurar `v1.0.0` desde *Application Versions* de EB, confirmar estado *Ok*, versión activa `v1.0.0` y mostrar el tiempo medido de recuperación (**P09**). |

---

## 4.2 Evidencia de cierre y eliminación de recursos (Entregable 5)

Al finalizar la revisión docente, **todo recurso exclusivo del laboratorio debe eliminarse** para evitar consumo de créditos o cargos en AWS Free Plan.

### Recursos a retirar (incluidos los creados automáticamente por Elastic Beanstalk)

1. **AWS Elastic Beanstalk** (ejecutar primero o mediante [cleanup-aws.sh](file:///home/santifichi/Descargas/proyectoAWS/infra/aws/cleanup-aws.sh)):
   - Terminar el entorno (`horariocheck-env`) y eliminar la aplicación (`horariocheck-paas`). Esto retira automáticamente la instancia EC2 de EB, su Security Group, IP elástica / Load Balancer y grupo de logs si `DeleteOnTerminate: true`.
   - Vaciar y eliminar el bucket S3 autogenerado por Elastic Beanstalk: `elasticbeanstalk-<region>-<account-id>`.
   - Verificar en IAM si se desea conservar o eliminar `aws-elasticbeanstalk-ec2-role` y `aws-elasticbeanstalk-service-role` si no hay otros entornos.
2. **Amazon CloudFront**: Deshabilitar la distribución, esperar estado *Deployed*, eliminar la distribución y eliminar el Origin Access Control (OAC).
3. **Amazon EC2 (SaaS)**: Terminar la instancia EC2 de MediStock (y la de PostgreSQL fallback si se usó), liberar IP elástica si existe y eliminar Security Groups creados para el laboratorio.
4. **Amazon RDS**: Eliminar la instancia PostgreSQL desmarcando *Create final snapshot* y *Retain automated backups*.
5. **Amazon S3**: Vaciar y eliminar los buckets `medistock-<account>-static-web` y `medistock-<account>-db-backups`.
6. **Amazon DynamoDB**: Eliminar la tabla `medistock_eventos_auditoria`.
7. **AWS IAM y CloudTrail**: Eliminar el rol `medistock-<account>-ec2-role`, el Instance Profile asociado y cualquier Trail personalizado creado para la práctica.

### Lista de verificación final de consumo (para adjuntar captura)

- [ ] `aws elasticbeanstalk describe-environments --include-deleted=false` → lista vacía `[]`.
- [ ] `aws ec2 describe-instances --filters Name=instance-state-name,Values=running` → sin instancias activas.
- [ ] `aws rds describe-db-instances` → lista vacía `[]`.
- [ ] `aws dynamodb list-tables` → sin `medistock_eventos_auditoria`.
- [ ] `aws s3 ls` → sin buckets del proyecto ni `elasticbeanstalk-*`.
- [ ] Consola **AWS Billing and Cost Management → Bills / Free Tier** revisada y capturada como evidencia de cierre en `$0.00` adicional.
