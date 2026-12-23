@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
    echo Creating Python virtual environment...
    py -m venv venv
)
call "venv\Scripts\activate.bat"
echo Installing or checking required packages...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Could not install requirements. Check your internet connection and try again.
    pause
    exit /b 1
)
echo Starting StockWise Internal Inventory System...
python app.py
pause
