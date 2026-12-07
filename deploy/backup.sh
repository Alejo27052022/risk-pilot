#!/usr/bin/env bash
# Copia de Postgres con fecha en ./backups y rotación de 14 días.
# Uso (desde la raíz del repo): deploy/backup.sh   |  cron: 0 3 * * * cd /ruta/risk-pilot && deploy/backup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
DC="docker compose -f docker-compose.prod.yml"
mkdir -p backups
OUT="backups/riesgo-$(date +%Y%m%d-%H%M%S).sql.gz"
$DC exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$OUT"
find backups -name 'riesgo-*.sql.gz' -mtime +14 -delete
echo "Copia creada: $OUT"
# Restaurar: gunzip -c backups/ARCHIVO.sql.gz | docker compose -f docker-compose.prod.yml exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
