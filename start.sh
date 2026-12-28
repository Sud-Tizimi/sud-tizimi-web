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
# The address of the database without its user and password.
db=$(sed -nE 's#^DATABASE_URL=.*@([^/?"]+).*#\1#p' backend/.env | tail -1)
db=${db:-127.0.0.1:3306}
[[ $db == *:* ]] || db=$db:3306
if ! nc -z -w 3 "${db%:*}" "${db##*:}" 2>/dev/null; then
  echo "MySQL is not answering at $db. Start it and try again, for example: brew services start mysql" >&2
  exit 1
fi
[ -d frontend/node_modules ] || npm --prefix frontend ci
trap 'trap - INT TERM EXIT; kill 0' INT TERM EXIT
# The first start downloads models and packages, later ones take seconds.
limit=120
[ -d speech/.venv ] && [ -f speech/engine/overlap.onnx ] && [ -d backend/.venv ] || limit=1800
wait_for() {  # name, process, address
  local until=$((SECONDS + limit))
  until curl -sf -m 3 "$3" >/dev/null; do
    kill -0 "$2" 2>/dev/null || { echo "$1 has stopped, the reason is above." >&2; exit 1; }
    [ $SECONDS -lt $until ] || { echo "$1 did not answer in $limit seconds at $3" >&2; exit 1; }
    sleep 1
  done
}
./speech/run.sh & speech=$!
./backend/run.sh & backend=$!
npm --prefix frontend run dev -- --host localhost & frontend=$!  # only this computer, not the whole Wi-Fi
wait_for "Speech service" $speech http://127.0.0.1:8099/health
wait_for "Backend" $backend http://127.0.0.1:8000/api/health/ready
wait_for "Frontend" $frontend http://localhost:5173
echo
echo "  Ready: http://localhost:5173"
echo
[ -n "${NO_OPEN:-}" ] || open http://localhost:5173 2>/dev/null || true
wait
