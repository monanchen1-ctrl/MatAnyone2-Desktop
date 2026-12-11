@echo off
chcp 65001 >nul
setlocal EnableExtensions
pushd "%~dp0"

set "CSC=%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo [ERROR] .NET Framework C# compiler not found at %CSC%
  popd
  exit /b 1
)

set "OUT=..\MatAnyone2Desktop.exe"
set "ICON=..\assets\matanyone2_app.ico"

if exist "%ICON%" (
  "%CSC%" /nologo /target:winexe /optimize+ /win32icon:"%ICON%" /out:"%OUT%" /r:System.Windows.Forms.dll Launcher.cs || goto :fail
) else (
  "%CSC%" /nologo /target:winexe /optimize+ /out:"%OUT%" /r:System.Windows.Forms.dll Launcher.cs || goto :fail
)

echo [SUCCESS] Built launcher: %OUT%
popd
exit /b 0

:fail
echo [ERROR] Failed to compile Launcher.cs
popd
exit /b 1
