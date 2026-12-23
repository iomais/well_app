@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

REM ============================================================
REM  Wells site - LOCAL mode (Windows)
REM  Reads and writes data\wells.db directly.
REM  No Firebase, no internet needed after the first run.
REM ============================================================

set "PORT=8000"
set "WELLS_BACKEND=sqlite"

REM ---- Desktop shortcut with the app icon (created once, repaired if broken) ----
if exist "%~dp0make_shortcut.ps1" (
  start "" /min powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0make_shortcut.ps1" >nul 2>nul
)

echo.
echo === 1) Checking Python ===
set "PY="
where py >nul 2>nul
if %errorlevel%==0 set "PY=py -3"
if not defined PY (
  where python >nul 2>nul
  if %errorlevel%==0 set "PY=python"
)
if not defined PY (
  echo [!] Python is not installed on this computer.
  echo     Download it from https://www.python.org/downloads/windows/
  echo     IMPORTANT: tick "Add python.exe to PATH" before clicking Install.
  echo.
  pause
  exit /b 1
)
%PY% --version

echo.
echo === 2) Preparing the Python environment - first run only ===
if not exist ".venv-local\Scripts\python.exe" (
  echo Creating the environment... this can take a minute.
  %PY% -m venv .venv-local
)
if not exist ".venv-local\Scripts\python.exe" (
  echo [!] Could not create the Python environment.
  echo     Delete this folder and try again, or install Python again.
  echo.
  pause
  exit /b 1
)
call ".venv-local\Scripts\activate.bat"

REM المكتبات بتتظبط مرة واحدة بس: لو موجودة بنعدي من غير نت خالص.
python -c "import flask, openpyxl" >nul 2>nul
if not errorlevel 1 goto deps_ok

echo Installing Flask and openpyxl - needs the internet this one time...
python -m pip install --quiet --disable-pip-version-check flask openpyxl
python -c "import flask, openpyxl" >nul 2>nul
if errorlevel 1 (
  echo [!] Flask and openpyxl are not installed and there is no internet.
  echo     Connect to the internet once, run this file again, and after that
  echo     it works with no internet.
  echo.
  pause
  exit /b 1
)
:deps_ok

echo.
echo === 3) This computer address on the Wi-Fi ===
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4 Address"') do (
  for /f "tokens=* delims= " %%b in ("%%a") do echo     http://%%b:%PORT%
)
echo.
echo   If more than one address appears, the one starting with 192.168 or 10 is usually right.
echo.
echo   In the phone app:
echo     1. Tap the gear icon - Settings - at the top left of the green header.
echo     2. Type the computer address: http://THE-ADDRESS-ABOVE:%PORT%
echo     3. Save, then tap Sync.
echo.
echo   Use your trusted home Wi-Fi only.
echo   No port forwarding on the router is needed.
echo   Copy data\wells.db somewhere safe before the first real sync.
echo.
echo   The same address is on this page in the browser:
echo     http://127.0.0.1:%PORT%/sync-config
echo.
echo === 4) Starting the site ===
echo   Keep this window open while you work.
echo   To stop: close this window, or press Ctrl+C.
echo.
REM البرنامج هو اللي بيفتح المتصفح وبيشغّل نسخة واحدة بس
python desktop.py

echo.
echo The site has stopped.
pause
