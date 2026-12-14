@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto check
set "PY=%LOCALAPPDATA%\DAKIR\agent-recall\Scripts\python.exe"
if exist "%PY%" goto check
py -3 -m venv "%LOCALAPPDATA%\DAKIR\agent-recall" || goto fail
:check
"%PY%" -c "import sys; assert sys.version_info >= (3,11)" || goto fail
"%PY%" -c "from cryptography.hazmat.primitives.ciphers.aead import AESGCM" 2>nul || "%PY%" -m pip install "cryptography>=43" || goto fail
"%PY%" -X utf8 StartRelay.py
if errorlevel 1 (
  pause
  exit /b 1
)
exit /b 0
:fail
echo Check Python 3.11+ and cryptography.
pause
exit /b 1
