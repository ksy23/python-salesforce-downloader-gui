@echo off
REM Salesforce Document Downloader - Startup Script (Windows)
REM This script creates a virtual environment, installs dependencies, and starts the app

setlocal enabledelayedexpansion

echo ==========================================
echo   Salesforce Document Downloader
echo ==========================================
echo.

REM Get script directory
set "SCRIPT_DIR=%~dp0"
set "VENV_DIR=%SCRIPT_DIR%venv"

REM Check if Python is available
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo Error: Python is not installed or not in PATH
    pause
    exit /b 1
)

for /f "tokens=*" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo Using %PYTHON_VERSION%
echo.

REM Create virtual environment if it doesn't exist
if not exist "%VENV_DIR%" (
    echo Creating virtual environment...
    python -m venv "%VENV_DIR%"
    echo Virtual environment created at: %VENV_DIR%
    echo.
)

REM Activate virtual environment
echo Activating virtual environment...
call "%VENV_DIR%\Scripts\activate.bat"

REM Upgrade pip
echo Upgrading pip...
pip install --upgrade pip --quiet

REM Install dependencies
echo Installing dependencies...
pip install -r "%SCRIPT_DIR%requirements.txt" --quiet
echo Dependencies installed.
echo.

REM Start the application
echo Starting Salesforce Document Downloader...
echo ==========================================
echo.

cd /d "%SCRIPT_DIR%"
python main.py

REM Deactivate virtual environment when done
call deactivate

pause

