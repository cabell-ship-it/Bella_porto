@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 (
    echo Gagal membuat virtual environment. Pastikan Python 3 terpasang dan tersedia lewat perintah py.
    exit /b 1
  )
)

".venv\Scripts\python.exe" -c "import flask, waitress, psycopg, dotenv; from vercel.blob import sync" >nul 2>nul
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 exit /b 1
)

if not defined HOST set "HOST=0.0.0.0"
if not defined PORT set "PORT=5000"
".venv\Scripts\python.exe" bella.py
