@echo off
setlocal
cd /d "%~dp0" || goto failed
if exist ".venv\Scripts\python.exe" goto setup
where py >nul 2>nul
if errorlevel 1 goto python_on_path
py -3 -m venv ".venv"
if errorlevel 1 goto failed
goto setup

:python_on_path
python -m venv ".venv"
if errorlevel 1 goto failed

:setup
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
echo.
echo Buka http://127.0.0.1:5000 setelah server berjalan.
echo Biarkan jendela ini terbuka selama memakai Orbit Hub.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Orbit Hub belum berjalan. Lihat pesan di atas dan petunjuk di README.md.
pause
exit /b 1
