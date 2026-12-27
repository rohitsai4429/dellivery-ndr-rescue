#!/bin/sh
set -eu

if [ "${DEMO_SEED_ON_START:-false}" = "true" ]; then
  uv run --no-dev python -m scripts.seed_demo \
    --apply \
    --use-unpooled \
    --expected-host "${DEMO_SEED_EXPECTED_HOST:?}" \
    --expected-database "${DEMO_SEED_EXPECTED_DATABASE:?}" \
    --expected-tenant-prefix "${DEMO_SEED_EXPECTED_TENANT_PREFIX:?}"
fi

exec uv run --no-dev uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --no-access-log
