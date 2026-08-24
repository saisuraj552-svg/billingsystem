@echo off
title LiquorDesk POS - Installation Assistant
color 0B
echo =======================================================================
echo                 LIQUORDESK POS - SETUP ASSISTANT
echo =======================================================================
echo.
echo Checking for Python installation...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not added to your system PATH.
    echo Please download and install Python 3.8+ on Windows: https://www.python.org/
    echo Make sure to check the box "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

echo [SUCCESS] Python detected.
echo.
echo Creating localized sandboxed Virtual Environment (venv)...
python -m venv venv
if %errorlevel% neq 0 (
    echo [ERROR] Failed to initialize virtual environment. Checking alternatives...
    virtualenv venv
)

echo [SUCCESS] Virtual environment configured.
echo.
echo Activating virtual environment and installing dependencies...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Dependencies installation failed. Please check internet connection.
    pause
    exit /b 1
)

echo [SUCCESS] Dependencies installed.
echo.
echo Generating SQLite database and seeding Karnataka liquor catalog...
python db.py
if %errorlevel% neq 0 (
    echo [ERROR] Database setup failed.
    pause
    exit /b 1
)

echo =======================================================================
echo          LIQUORDESK POS INSTALLED AND CONFIGURED SUCCESSFULY!
echo =======================================================================
echo.
echo Double-click 'run.bat' to launch the billing software at any time.
echo.
pause
