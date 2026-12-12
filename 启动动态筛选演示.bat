@echo off
setlocal

set "ROOT=%~dp0"
set "APP=%ROOT%label-app\app.py"
set "VENV_PY=D:\work\workbuddy-space\_tmp\venv-al\Scripts\pythonw.exe"

if not exist "%VENV_PY%" goto fallback
start "" "%VENV_PY%" "%APP%"
goto :eof

:fallback
start "" pythonw "%APP%"
