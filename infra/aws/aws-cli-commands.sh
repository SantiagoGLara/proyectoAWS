#!/usr/bin/env bash
# ==============================================================================
# aws-cli-commands.sh — Guía reproducible de despliegue en AWS Free Plan
# NOTA: Revisar cada variable antes de ejecutar. No contiene secretos.
# ==============================================================================
set -euo pipefail

export AWS_REGION="${AWS_REGION:-us-east-1}"
export AWS_ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
export PROJECT_PREFIX="medistock-${AWS_ACCOUNT_ID}"

# 0. Registrar condiciones del laboratorio Free Plan (Sección 2 - Free Plan)
echo "Cuenta AWS: $AWS_ACCOUNT_ID | Región: $AWS_REGION"
aws ec2 describe-availability-zones --region "$AWS_REGION" --query 'AvailabilityZones[0:2].ZoneName' --output table

# 1. DynamoDB cifrado en reposo con clave de partición por organización (pk)
aws dynamodb create-table \
  --table-name medistock_eventos_auditoria \
  --attribute-definitions AttributeName=pk,AttributeType=S AttributeName=sk,AttributeType=S \
  --key-schema AttributeName=pk,KeyType=HASH AttributeName=sk,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST \
  --sse-specification Enabled=true \
  --region "$AWS_REGION"

# 2. Rol IAM mínimo privilegio para EC2 (solo PutItem y Query sobre la tabla)
aws iam create-role \
  --role-name "${PROJECT_PREFIX}-ec2-role" \
  --assume-role-policy-document file://infra/iam/ec2-saas-trust-policy.json

sed -e "s/__AWS_REGION__/${AWS_REGION}/g" \
    -e "s/__AWS_ACCOUNT_ID__/${AWS_ACCOUNT_ID}/g" \
    infra/iam/ec2-saas-dynamodb-policy.json > /tmp/ec2-ddb-policy.json

aws iam put-role-policy \
  --role-name "${PROJECT_PREFIX}-ec2-role" \
  --policy-name "MediStockDynamoDBLeastPrivilege" \
  --policy-document file:///tmp/ec2-ddb-policy.json

aws iam create-instance-profile --instance-profile-name "${PROJECT_PREFIX}-ec2-profile"
aws iam add-role-to-instance-profile \
  --instance-profile-name "${PROJECT_PREFIX}-ec2-profile" \
  --role-name "${PROJECT_PREFIX}-ec2-role"

# 3. Buckets S3 privados (estáticos y respaldos separados) con cifrado y bloqueo público
export STATIC_BUCKET="${PROJECT_PREFIX}-static-web"
export BACKUPS_BUCKET="${PROJECT_PREFIX}-db-backups"

for B in "$STATIC_BUCKET" "$BACKUPS_BUCKET"; do
  aws s3api create-bucket --bucket "$B" --region "$AWS_REGION"
  aws s3api put-public-access-block --bucket "$B" \
    --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
  aws s3api put-bucket-encryption --bucket "$B" \
    --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
done

sed -e "s/__BACKUPS_BUCKET_NAME__/${BACKUPS_BUCKET}/g" \
    infra/iam/s3-backups-private-policy.json > /tmp/backups-policy.json
aws s3api put-bucket-policy --bucket "$BACKUPS_BUCKET" --policy file:///tmp/backups-policy.json

# Subir frontend estático al bucket privado
aws s3 sync saas/frontend/ "s3://${STATIC_BUCKET}/" --exclude "*.example"

# 4. CloudFront Origin Access Control (OAC) y distribución HTTPS
# (Crear OAC y distribución apuntando al dominio S3 ${STATIC_BUCKET}.s3.${AWS_REGION}.amazonaws.com
#  y asociar el segundo origen HTTPS hacia la EC2 para /api/* con Redirect HTTP->HTTPS).
OAC_ID=$(aws cloudfront create-origin-access-control \
  --origin-access-control-config \
  "Name=${PROJECT_PREFIX}-oac,Description=OAC para S3 privado MediStock,SigningProtocol=sigv4,SigningBehavior=always,OriginAccessControlOriginType=s3" \
  --query 'OriginAccessControl.Id' --output text)
echo "OAC creado: $OAC_ID"
echo "Nota: Al crear la distribución CloudFront con el OAC $OAC_ID, aplica infra/iam/s3-cloudfront-oac-policy.json sobre $STATIC_BUCKET."

# 5. Elastic Beanstalk (Actividad B: PaaS v1 -> v2 -> v1)
python3 paas-eb/scripts/package_versions.py
echo "Paquetes generados en paas-eb/dist/horariocheck-v1.zip y horariocheck-v2.zip"
echo "Comandos sugeridos con EB CLI (o desde Consola AWS -> Elastic Beanstalk):"
echo "  1) Crear app 'horariocheck-paas' con plataforma Python 3.12 (Amazon Linux 2023)"
echo "  2) Desplegar versión v1 (horariocheck-v1.zip) en entorno instancia única"
echo "  3) Verificar /health y POST /api/validar"
echo "  4) Subir y desplegar versión v2 (horariocheck-v2.zip)"
echo "  5) Restaurar versión v1 desde Application Versions y medir tiempo de recuperación"
