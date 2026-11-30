#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "==============================================="
echo "  RefAcademia - Standalone macOS .app Builder"
echo "==============================================="

if [ -x "/opt/anaconda3/bin/python3" ]; then
  PY="/opt/anaconda3/bin/python3"
else
  PY="$(command -v python3)"
fi

"$PY" -m pip install -r requirements.txt pyinstaller

"$PY" -m PyInstaller --noconfirm --clean --windowed \
  --name "RefAcademia" \
  --add-data "static:static" \
  --hidden-import "uvicorn.logging" \
  --hidden-import "uvicorn.loops" \
  --hidden-import "uvicorn.loops.auto" \
  --hidden-import "uvicorn.protocols" \
  --hidden-import "uvicorn.protocols.http" \
  --hidden-import "uvicorn.protocols.http.auto" \
  --hidden-import "uvicorn.protocols.websockets" \
  --hidden-import "uvicorn.protocols.websockets.auto" \
  --hidden-import "uvicorn.lifespan" \
  --hidden-import "uvicorn.lifespan.on" \
  --hidden-import "multipart" \
  --hidden-import "python_multipart" \
  --hidden-import "PyPDF2" \
  desktop_entry.py

echo ""
echo "TAMAMLANDI! Bagimsiz macOS uygulamaniz hazir: dist/RefAcademia.app"
