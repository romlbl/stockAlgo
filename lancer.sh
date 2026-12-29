#!/bin/sh
cd "$(dirname "$0")" || exit 1
docker compose stop worker
docker compose --profile gpu up -d ollama
docker compose run --rm --build worker python -m stockbot.daily
docker compose --profile gpu stop ollama   # libère la carte graphique
docker compose up -d --build ui
