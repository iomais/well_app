@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

REM ============================================================
REM  تشغيل موقع الآبار محلياً على الجهاز (ويندوز)
REM  بيقرأ ويكتب في data\wells.db مباشرة - من غير فايربيز
REM ============================================================

set PORT=8000
set WELLS_BACKEND=sqlite

echo.
echo === 1) التأكد من بايثون ===
where py >nul 2>nul
if %errorlevel%==0 (
  set PY=py -3
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    set PY=python
  ) else (
    echo [!] بايثون مش متسطّب.
    echo     نزّله من https://www.python.org/downloads/windows/
    echo     ومهم جداً: علّم على "Add python.exe to PATH" وقت التسطيب.
    pause
    exit /b 1
  )
)
%PY% --version

echo.
echo === 2) تجهيز بيئة بايثون (مرة واحدة بس) ===
if not exist ".venv-local\Scripts\python.exe" (
  echo بيعمل بيئة جديدة... ممكن ياخد دقيقة.
  %PY% -m venv .venv-local
)
call ".venv-local\Scripts\activate.bat"
python -m pip install --quiet --upgrade pip
python -m pip install --quiet flask openpyxl

echo.
echo === 3) عنوان الجهاز على الواي فاي ===
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4 Address"') do (
  for /f "tokens=* delims= " %%b in ("%%a") do echo     http://%%b:%PORT%
)
echo.
echo   (لو ظهر أكتر من عنوان، اللي بيبدأ بـ 192.168 أو 10. غالباً هو الصح)
echo.
echo   حط في التطبيق على التليفون:
echo     1) دوس أيقونة الترس (الاعدادات) فوق على الشمال
echo     2) اكتب عنوان الكمبيوتر:  http://العنوان-اللي-فوق:%PORT%
echo     3) احفظ، وبعد كده دوس Sync
echo.
echo   استخدم واي فاي البيت الموثوق بس.
echo   مفيش port forwarding على الراوتر.
echo   وخد نسخة من data\wells.db قبل أول مزامنة حقيقية.
echo.
echo   وكمان تقدر تفتح صفحة الإعدادات دي من المتصفح:
echo     http://127.0.0.1:%PORT%/sync-config
echo.
echo === 4) تشغيل الموقع ===
echo   سيب الشاشة دي مفتوحة طول ما أنت شغال.
echo   للإيقاف: اقفل الشاشة أو اضغط Ctrl+C
echo.
start "" http://127.0.0.1:%PORT%
python app.py

pause
