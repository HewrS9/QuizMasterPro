@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "QuizMaster_Pro.pyw"
    exit /b 0
)
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw "QuizMaster_Pro.pyw"
    exit /b 0
)
start "" pythonw "main.py"
exit /b 0
