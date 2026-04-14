#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
  echo "Creating Python virtual environment .venv"
  python3 -m venv .venv
fi

source ".venv/bin/activate"

if [ ! -f ".env" ]; then
  cp ".env.example" ".env"
  echo "Created .env. Fill in your Feishu credentials and run again."
  exit 1
fi

python -m pip install -r requirements.txt
python app.py
