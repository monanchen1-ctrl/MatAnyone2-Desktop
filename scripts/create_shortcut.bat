@echo off
chcp 65001 >nul
setlocal EnableExtensions
pushd "%~dp0\.."

set "TARGET=%CD%\start_desktop.bat"
if exist "%CD%\MatAnyone2Desktop.exe" set "TARGET=%CD%\MatAnyone2Desktop.exe"
set "ICON=%CD%\assets\matanyone2_app.ico"

powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'MatAnyone2 Desktop.lnk')); $s.TargetPath='%TARGET%'; $s.WorkingDirectory='%CD%'; if (Test-Path '%ICON%') { $s.IconLocation='%ICON%,0' }; $s.Description='MatAnyone 2 Native Desktop Matting Tool'; $s.Save(); Write-Host 'Desktop shortcut created successfully.' -ForegroundColor Green"

popd
pause
