#!/usr/bin/env bash
# Starts the whole project and opens it: http://localhost:5173. Ctrl+C stops everything.
# The first start prepares the environments and takes a few minutes.
set -euo pipefail
cd "$(dirname "$0")"
for port in 5173 8000 8099; do
  if lsof -ti "tcp:$port" -sTCP:LISTEN >/dev/null; then
    echo "Port $port is busy. Is the project already running?" >&2
    exit 1
  fi
done
[ -f backend/.env ] || { echo "backend/.env is missing, copy backend/.env.example" >&2; exit 1; }
[ -d frontend/node_modules ] || npm --prefix frontend ci
trap 'trap - INT TERM EXIT; kill 0' INT TERM EXIT
./speech/run.sh &
./backend/run.sh &
npm --prefix frontend run dev -- --host localhost &  # only this computer, not the whole Wi-Fi
for url in http://127.0.0.1:8099/health http://127.0.0.1:8000/api/health/ready http://localhost:5173; do
  until curl -sf -m 3 "$url" >/dev/null; do sleep 1; done
done
echo
echo "  Ready: http://localhost:5173"
echo
[ -n "${NO_OPEN:-}" ] || open http://localhost:5173 2>/dev/null || true
wait
