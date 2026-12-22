@echo off
setlocal
set "TARGET=%LOCALAPPDATA%\Programs\SERMAX AUTOGESTAO"
if not exist "%LOCALAPPDATA%\Programs" mkdir "%LOCALAPPDATA%\Programs"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '%~dp0payload.zip' -DestinationPath '%TARGET%' -Force"
if errorlevel 1 exit /b 1
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'SERMAX AUTOGESTÃO.lnk')); $s.TargetPath='%TARGET%\app\scripts\launch_windows.cmd'; $s.WorkingDirectory='%TARGET%\app'; $s.Save()"
if errorlevel 1 exit /b 1
echo Instalacao concluida. Atalho criado na area de trabalho.
start "" "%TARGET%\app\scripts\launch_windows.cmd"
exit /b 0
