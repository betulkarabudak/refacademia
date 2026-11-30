#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "=============================================="
echo "  RefAcademia - Standalone Linux App Builder"
echo "=============================================="

PY="$(command -v python3)"
"$PY" -m pip install -r requirements.txt pyinstaller

"$PY" -m PyInstaller --noconfirm --clean --onefile \
  --name "RefAcademia-Linux" \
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
echo "TAMAMLANDI! Bagimsiz Linux uygulamaniz hazir: dist/RefAcademia-Linux"
