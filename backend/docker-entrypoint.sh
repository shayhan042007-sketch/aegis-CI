#!/bin/sh
set -eu

if [ "${MIGRATE_ON_STARTUP:-false}" = "true" ]; then
    alembic upgrade head
fi

exec "$@"
