@echo off
chcp 65001 >nul
echo ============================================
echo   RefAcademia - Windows .EXE Olusturucu
echo ============================================
echo.

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [HATA] Python bulunamadi. Lutfen https://www.python.org/downloads/ adresinden Python 3.10+ kurun.
    pause
    exit /b 1
)

echo [1/3] Gerekli kutuphaneler kuruluyor...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

echo.
echo [2/3] RefAcademia.exe derleniyor...
python -m PyInstaller --noconfirm --clean --onefile --noconsole ^
  --name "RefAcademia" ^
  --icon "assets\AppIcon.ico" ^
  --add-data "static;static" ^
  --hidden-import "uvicorn.logging" ^
  --hidden-import "uvicorn.loops" ^
  --hidden-import "uvicorn.loops.auto" ^
  --hidden-import "uvicorn.protocols" ^
  --hidden-import "uvicorn.protocols.http" ^
  --hidden-import "uvicorn.protocols.http.auto" ^
  --hidden-import "uvicorn.protocols.websockets" ^
  --hidden-import "uvicorn.protocols.websockets.auto" ^
  --hidden-import "uvicorn.lifespan" ^
  --hidden-import "uvicorn.lifespan.on" ^
  --hidden-import "multipart" ^
  --hidden-import "python_multipart" ^
  --hidden-import "PyPDF2" ^
  desktop_entry.py

if %errorlevel% neq 0 (
    echo [HATA] Derleme basarisiz oldu.
    pause
    exit /b 1
)

echo.
echo [3/3] TAMAMLANDI!
echo Windows uygulamaniz hazir: dist\RefAcademia.exe
echo Cift tiklayarak kurulumsuz kullanabilirsiniz.
echo.
pause
