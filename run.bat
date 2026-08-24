@echo off
title LiquorDesk POS - Server Terminal
color 0A
echo =======================================================================
echo                 LIQUORDESK POS - BOOTING SERVICE
echo =======================================================================
echo.
echo Activating Virtual Environment...
if not exist venv\Scripts\activate.bat (
    echo [ERROR] Virtual environment 'venv' not found.
    echo Please run 'install.bat' first to download packages and configure DB.
    echo.
    pause
    exit /b 1
)

call venv\Scripts\activate.bat
echo.
echo Booting Local SQLite Database Reconnection Engine...
echo.
echo -----------------------------------------------------------------------
echo POS TERMINAL READY:
echo Network Address: http://127.0.0.1:5000/
echo Default Admin:   admin / admin123
echo Default Cashier: cashier / cashier123
echo -----------------------------------------------------------------------
echo.
echo Launching default web browser at the POS Billing Login screen...
start http://127.0.0.1:5000/login
echo.
echo Spinning up Flask Application in optimized offline desktop mode...
python app.py
pause
