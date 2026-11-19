#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
test -s .env || { echo 'Provide private deployment .env first'; exit 2; }
test -s data/index/current || { echo 'Import the published bundle first; do not run collection'; exit 2; }
mkdir -p tls acme/.well-known/acme-challenge
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
docker compose config --quiet
COMPOSE_PARALLEL_LIMIT=1 docker compose build
docker compose up -d --wait --wait-timeout 180
echo 'Ready. Run authenticated smoke from this server with --internal-compose.'
