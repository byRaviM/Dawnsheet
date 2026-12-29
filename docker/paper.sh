#!/bin/sh
# "docker compose exec dawnsheet paper" makes a paper now.
cd /app
exec docker/entrypoint.sh env PYTHON=python sh scripts/daily.sh
