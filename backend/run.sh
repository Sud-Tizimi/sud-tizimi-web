#!/usr/bin/env bash
# Runs the API on http://127.0.0.1:8000. Settings are in backend/.env.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  # Some pinned packages have no builds for newer Pythons yet.
  "$(command -v python3.12 || command -v python3)" -m venv .venv
  .venv/bin/pip install -q -r requirements.txt || { rm -rf .venv; exit 1; }
fi
[ -x .venv/bin/indra-ocr ] || .venv/bin/pip install -q -r requirements.txt
# Without the model scans are read by Tesseract, so a failed download is not the end.
[ -f models/indra/rec.onnx ] || .venv/bin/python scripts/get_ocr_model.py || true
exec .venv/bin/python -m uvicorn app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
