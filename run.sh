#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY=".venv/Scripts/python.exe"; [ -x "$PY" ] || PY=".venv/bin/python"

docker compose up -d
echo "waiting for neo4j..."
for i in $(seq 1 30); do
  status=$(docker inspect --format='{{.State.Health.Status}}' travel-chatbot-neo4j 2>/dev/null || echo "starting")
  [ "$status" = "healthy" ] && break
  sleep 2
done

"$PY" -m uvicorn app.main:app --app-dir backend --port 8000 --reload
