#!/bin/bash
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -x "/opt/anaconda3/bin/python3" ]; then
  PY="/opt/anaconda3/bin/python3"
elif [ -x "/opt/homebrew/bin/python3" ]; then
  PY="/opt/homebrew/bin/python3"
else
  PY="$(command -v python3)"
fi
"$PY" "$APP_DIR/launcher.py"
