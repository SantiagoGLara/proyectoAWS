# Proyecto Integrador AWS

## MediStock SaaS y HorarioCheck PaaS

**Informe y documentación de entrega**

### Resumen

El proyecto integra dos aplicaciones independientes. MediStock permite que dos clínicas gestionen insumos médicos desde una aplicación multi-organización con roles y auditoría. HorarioCheck valida horarios y se utiliza para mostrar la publicación, actualización y recuperación de versiones en AWS Elastic Beanstalk.

La solución combina una API FastAPI, una interfaz web, PostgreSQL, DynamoDB y servicios de AWS para distribución segura, cómputo, persistencia, auditoría y publicación PaaS. El código y la configuración reproducible se encuentran en este repositorio; los resultados de las pruebas y su evidencia están organizados en la matriz P01–P11.

## Documentos incluidos

| Sección de entrega | Archivo | Contenido |
|---|---|---|
| Propuesta y arquitectura | [`01-propuesta-y-arquitectura.md`](01-propuesta-y-arquitectura.md) | Problema, organizaciones, roles, flujo funcional, modelo relacional y NoSQL, diagrama e inventario de servicios. |
| Investigación de seguridad | [`02-investigacion-seguridad.md`](02-investigacion-seguridad.md) | Garantía de servicios web, REST/SOAP/webhooks, ejemplos documentados, seguridad de bases de datos y modelos MAC/DAC/RBAC. |
| Casos y resultados | [`03-matriz-pruebas-P01-P11.md`](03-matriz-pruebas-P01-P11.md) | Identidad, recurso, resultado esperado, resultado obtenido y evidencia por cada caso P01–P11. |
| Demostración y cierre | [`04-guia-demostracion-y-cierre.md`](04-guia-demostracion-y-cierre.md) | Guion de demostración de cinco minutos y procedimiento de verificación y retiro de recursos del laboratorio. |

## Código y configuración reproducible

- `saas/backend/`: API FastAPI, autenticación, autorización, validación, acceso a PostgreSQL y auditoría DynamoDB.
- `saas/frontend/`: cliente web estático.
- `paas-eb/v1/` y `paas-eb/v2/`: versiones de HorarioCheck; v2 permite capturar varios bloques horarios desde su interfaz.
- `infra/sql/`: esquema, usuarios de base de datos y privilegios de mínimo alcance.
- `infra/iam/`: políticas de instancia EC2, CloudFront OAC y bucket privado de respaldos.
- `infra/ec2/`, `infra/aws/` e `infra/docker/`: instalación, operación local, respaldos y procedimientos de infraestructura.
- `docker-compose.yml` y `.env.example`: entorno local reproducible sin credenciales AWS reales.

Las instrucciones de ejecución se encuentran en [`README.md`](../README.md). Los secretos y certificados locales no forman parte de la entrega; se generan en el equipo que reproduce el laboratorio.

## Orden sugerido de lectura y exposición

1. Presentar el problema, las dos organizaciones y el modelo de datos.
2. Explicar el aislamiento por organización, RBAC, acceso a datos y auditoría.
3. Recorrer los casos P01–P11 y mostrar una operación permitida y otra denegada.
4. Mostrar el ciclo HorarioCheck `v1 → v2 → v1` y comparar Elastic Beanstalk con la administración directa de EC2.
5. Cerrar con el consumo de recursos y la verificación de limpieza descrita en la guía de demostración.

