#!/usr/bin/env bash
# Tests con una BD de pruebas propia: scripts/test.sh <sufijo> [args de pytest]
# Ej.: scripts/test.sh f2 core/tests api/tests/test_f2_api.py   → usa riesgo_test_f2 (se crea sola).
# No imprime secretos.
set -euo pipefail
cd "$(dirname "$0")/.."
suffix="${1:?sufijo}"; shift
set -a; source .env; set +a
export TEST_DATABASE_URL="${TEST_DATABASE_URL%/*}/riesgo_test_${suffix}"
exec uv run pytest -p no:warnings "$@"
