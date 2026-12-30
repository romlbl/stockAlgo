#!/bin/sh
cd "$(dirname "$0")" || exit 1
docker compose stop worker
docker compose --profile gpu up -d ollama || exit 1
docker compose run --rm -T --build worker python -m stockbot.daily
status=$?
# Ollama reste actif pour les recherches ; il libère la carte après 5 minutes d'inactivité
docker compose --profile gpu up -d --build ui worker
exit $status
