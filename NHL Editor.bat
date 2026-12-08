@echo off
cd /d "%~dp0"
if exist "%~dp0runtime\python\pythonw.exe" (
  start "" "%~dp0runtime\python\pythonw.exe" -B "%~dp0editor\nhl_editor.py"
  exit /b
)
where pyw >nul 2>nul && (start "" pyw -3 -B "%~dp0editor\nhl_editor.py" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw -B "%~dp0editor\nhl_editor.py" & exit /b)
echo Python was not found. Please use the ZIP from the Releases page or install Python 3.12+ and Pillow.
pause
