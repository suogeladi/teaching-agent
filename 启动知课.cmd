@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto missing
if not exist "web\dist\index.html" (
    call npm.cmd ci --prefix web --no-audit --no-fund
    if errorlevel 1 goto missing
    call npm.cmd run build --prefix web
    if errorlevel 1 goto missing
)
if exist "%USERPROFILE%\.ollama\models\manifests\registry.ollama.ai\library\bge-m3\latest" (
    curl.exe -fsS --max-time 2 http://127.0.0.1:11434/api/version >nul 2>nul
    if errorlevel 1 powershell.exe -NoProfile -NonInteractive -Command "$env:OLLAMA_HOST='127.0.0.1:11434'; if (Get-Command ollama.exe -ErrorAction SilentlyContinue) { Start-Process ollama.exe -ArgumentList 'serve' -WindowStyle Hidden }"
)
curl.exe -fsS --max-time 2 http://127.0.0.1:8000/api/state >nul 2>nul
if not errorlevel 1 (
    start "" http://127.0.0.1:8000
    exit /b
)
".venv\Scripts\python.exe" workbench.py --open
if errorlevel 1 goto missing
exit /b
:missing
echo See README.md for setup instructions.
pause
