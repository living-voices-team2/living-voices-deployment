#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

echo "===== PREPARE DEVELOPMENT LANGUAGE ====="

LV_LANGUAGE_ID=$(docker compose \
    -f docker/docker-compose.yml "$@" \
    exec -T postgres \
    psql -U user -d recording -qAt -v ON_ERROR_STOP=1 \
    -c "INSERT INTO language (name)
        SELECT 'English'
        WHERE NOT EXISTS (
            SELECT 1 FROM language WHERE name = 'English'
        );
        SELECT id FROM language
        WHERE name = 'English'
        ORDER BY id LIMIT 1;")

export LV_LANGUAGE_ID

echo "Language ID: $LV_LANGUAGE_ID"

echo "===== RECORDING AND DICTIONARY ====="

python3 scripts/verify-edge.py

echo "===== TRANSCRIPTION AND TRANSLATION ====="

python3 scripts/verify-transcription.py --compose "$@"

echo "===== ALL INTEGRATION CHECKS PASSED ====="
