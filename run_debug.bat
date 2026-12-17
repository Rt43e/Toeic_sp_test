@echo off
cd /d "%~dp0"
"C:\Users\PCSL\AppData\Local\Programs\Python\Python312\python.exe" main.py --debug
if errorlevel 1 pause
