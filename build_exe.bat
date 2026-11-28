@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=D:\Anaconda\python.exe
if not exist "%PY%" set PY=python

echo [1/2] Checking PyInstaller...
"%PY%" -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo PyInstaller not found. Installing...
    "%PY%" -m pip install pyinstaller
    if errorlevel 1 exit /b 1
)

echo [2/2] Building ShibaKeyV2.exe...
"%PY%" -m PyInstaller --clean --noconfirm "ShibaKeyV2.spec"
if errorlevel 1 exit /b 1

echo.
echo Build succeeded: "%~dp0dist\ShibaKeyV2.exe"
pause
