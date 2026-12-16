@echo off
cd /d "%~dp0"
python -m pip install numpy && python update.py
pause
