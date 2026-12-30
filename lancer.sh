#!/bin/sh
cd "$(dirname "$0")" || exit 1
docker compose stop worker
docker compose --profile gpu up -d ollama || exit 1
docker compose run --rm -T --build worker python -m stockbot.daily
status=$?
docker compose --profile gpu stop ollama   # libère la carte graphique
docker compose up -d --build ui
exit $status
