@echo off
cd /d "%~dp0"
if exist "D:\Anaconda\pythonw.exe" (
    start "" "D:\Anaconda\pythonw.exe" "run.py"
) else (
    start "" pythonw "run.py"
)
