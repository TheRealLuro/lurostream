@echo off
cd /d "%~dp0"
start "" /b pythonw games\nonstop.py
echo The players are training. They go on until you press Stop training.
timeout /t 4 >nul
