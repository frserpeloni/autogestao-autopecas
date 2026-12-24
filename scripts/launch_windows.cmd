@echo off
setlocal
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0launch_windows.ps1"
if errorlevel 1 (
  echo.
  echo O SERMAX AUTOGESTAO foi encerrado com erro. Consulte a mensagem acima.
  pause
)
