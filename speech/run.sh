#!/usr/bin/env bash
# Runs the speech server on http://127.0.0.1:8099. The first start prepares everything.
set -euo pipefail
cd "$(dirname "$0")"
[ -f engine/overlap.onnx ] || ./setup.sh
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt || { rm -rf .venv; exit 1; }
fi
exec .venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port "${PORT:-8099}"
