#!/usr/bin/env bash
# Docker Compose PostgreSQL init: create the service-owned databases.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" <<-EOSQL
  CREATE DATABASE catalog_db;
  CREATE DATABASE circulation_db;
  CREATE DATABASE fines_db;
  CREATE DATABASE ai_db;
  CREATE DATABASE catalog_test_db;
  CREATE DATABASE circulation_test_db;
  CREATE DATABASE fines_test_db;
EOSQL
