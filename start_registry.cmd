@echo off
rem Start the A2A Agent Registry (run from this directory)
cd /d "%~dp0"
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000