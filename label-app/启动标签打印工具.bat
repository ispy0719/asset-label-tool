@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 优先用带图形界面的 Python（D 盘那个装好了 tkinter 和依赖）
set "PYW="
if exist "D:\Python313\pythonw.exe" set "PYW=D:\Python313\pythonw.exe"
if not defined PYW if exist "D:\Python313\python.exe" set "PYW=D:\Python313\python.exe"

if not defined PYW (
  for /f "delims=" %%i in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%i"
)

if not defined PYW (
  echo 没找到可用的 Python，无法启动。
  echo 请确认 D:\Python313 存在，或把 python 加入 PATH。
  pause
  exit /b 1
)

start "" "%PYW%" "%~dp0app.py" %*
