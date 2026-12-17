#!/usr/bin/env bash
# ==============================================================================
# cleanup-aws.sh — Cierre del laboratorio y eliminación total de recursos AWS
# Incluye limpieza de recursos creados automáticamente por Elastic Beanstalk.
# ==============================================================================
set -euo pipefail

export AWS_REGION="${AWS_REGION:-us-east-1}"
export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export PROJECT_PREFIX="medistock-${AWS_ACCOUNT_ID}"

echo "=== Iniciando cierre de recursos en cuenta ${AWS_ACCOUNT_ID} (${AWS_REGION}) ==="

# 1. Elastic Beanstalk: terminar entorno y eliminar aplicación (elimina EC2, SG, EIP/ALB de EB)
EB_APP="${EB_APP_NAME:-horariocheck-paas}"
EB_ENV="${EB_ENV_NAME:-horariocheck-env}"
if aws elasticbeanstalk describe-environments --environment-names "$EB_ENV" --query 'Environments[0].EnvironmentId' --output text 2>/dev/null | grep -qv "None"; then
  echo "Terminando entorno Elastic Beanstalk: $EB_ENV"
  aws elasticbeanstalk terminate-environment --environment-name "$EB_ENV" --terminate-resources || true
  echo "Esperando terminación del entorno EB..."
  aws elasticbeanstalk wait environment-terminated --environment-names "$EB_ENV" || true
fi
aws elasticbeanstalk delete-application --application-name "$EB_APP" --terminate-env-by-force 2>/dev/null || true

# Eliminar bucket S3 autogenerado por Elastic Beanstalk (elasticbeanstalk-<region>-<account>)
EB_BUCKET="elasticbeanstalk-${AWS_REGION}-${AWS_ACCOUNT_ID}"
if aws s3api head-bucket --bucket "$EB_BUCKET" 2>/dev/null; then
  echo "Vaciando y eliminando bucket autogenerado por EB: $EB_BUCKET"
  aws s3 rm "s3://${EB_BUCKET}" --recursive || true
  aws s3api delete-bucket --bucket "$EB_BUCKET" || true
fi

# 2. DynamoDB
aws dynamodb delete-table --table-name medistock_eventos_auditoria --region "$AWS_REGION" 2>/dev/null || true

# 3. Buckets S3 del SaaS (estáticos y respaldos)
for B in "${PROJECT_PREFIX}-static-web" "${PROJECT_PREFIX}-db-backups"; do
  if aws s3api head-bucket --bucket "$B" 2>/dev/null; then
    aws s3 rm "s3://${B}" --recursive || true
    aws s3api delete-bucket --bucket "$B" || true
  fi
done

# 4. IAM Role e Instance Profile del SaaS
aws iam remove-role-from-instance-profile \
  --instance-profile-name "${PROJECT_PREFIX}-ec2-profile" \
  --role-name "${PROJECT_PREFIX}-ec2-role" 2>/dev/null || true
aws iam delete-instance-profile --instance-profile-name "${PROJECT_PREFIX}-ec2-profile" 2>/dev/null || true
aws iam delete-role-policy \
  --role-name "${PROJECT_PREFIX}-ec2-role" \
  --policy-name "MediStockDynamoDBLeastPrivilege" 2>/dev/null || true
aws iam delete-role --role-name "${PROJECT_PREFIX}-ec2-role" 2>/dev/null || true

echo "=== Verificación manual pendiente en Consola AWS ==="
echo "1) Deshabilitar y eliminar distribución CloudFront + Origin Access Control (OAC)."
echo "2) Terminar instancia EC2 del SaaS y eliminar su Security Group y Key Pair si no se reutilizan."
echo "3) Eliminar instancia RDS PostgreSQL (sin snapshot final si es laboratorio) y su DB Subnet/SG."
echo "4) Verificar en AWS Billing & Cost Management -> Bills / Free Tier que no queden cargos activos."
