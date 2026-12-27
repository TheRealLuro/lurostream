@echo off
cd /d "%~dp0"
python games\nonstop.py --stop
timeout /t 4 >nul
