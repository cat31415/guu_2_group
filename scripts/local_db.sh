#!/usr/bin/env bash
# Isolated local PostgreSQL cluster. Does not modify system PostgreSQL.
set -euo pipefail
cd "$(dirname "$0")/.."
CRM_PG_BIN="${CRM_PG_BIN:-/usr/lib/postgresql/16/bin}"
CRM_PG_DATA="$PWD/.local/postgres"
CRM_PG_PORT="${CRM_PG_PORT:-55432}"
if [[ ! -x "$CRM_PG_BIN/initdb" ]]; then
  echo 'PostgreSQL 16 binaries missing. Set CRM_PG_BIN or use Docker Compose.' >&2
  exit 1
fi
mkdir -p .local
if [[ "${1:-start}" == stop ]]; then
  "$CRM_PG_BIN/pg_ctl" -D "$CRM_PG_DATA" stop -m fast
  exit
fi
if [[ ! -f "$CRM_PG_DATA/PG_VERSION" ]]; then
  umask 077
  printf '%s\n' 'crm-local-demo' > .local/pg-password
  "$CRM_PG_BIN/initdb" -D "$CRM_PG_DATA" --username=crm --pwfile=.local/pg-password --auth-host=scram-sha-256 --auth-local=trust --encoding=UTF8 --locale=C.UTF-8
  rm .local/pg-password
fi
if ! "$CRM_PG_BIN/pg_ctl" -D "$CRM_PG_DATA" status >/dev/null 2>&1; then
  "$CRM_PG_BIN/pg_ctl" -D "$CRM_PG_DATA" -l "$PWD/.local/postgres.log" -o "-p $CRM_PG_PORT -h 127.0.0.1 -k $PWD/.local" -w start
fi
CRM_DB_EXISTS=$("$CRM_PG_BIN/psql" -h "$PWD/.local" -p "$CRM_PG_PORT" -U crm -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='kvartal'")
if [[ "$CRM_DB_EXISTS" != 1 ]]; then
  "$CRM_PG_BIN/createdb" -h "$PWD/.local" -p "$CRM_PG_PORT" -U crm kvartal
fi
