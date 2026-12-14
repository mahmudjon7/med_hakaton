@echo off
rem Qabul AI desktop: Windows'dagi .NET Framework 4 kompilyatori bilan yig'ish (hech narsa o'rnatish shart emas)
rem Markaziy backend: set BACKEND_URL=https://qabul.byteforce-team.uz  (bo'sh bo'lsa hozirgi server)
setlocal
set F=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
set D=%~dp0
if "%BACKEND_URL%"=="" set BACKEND_URL=https://77.216.146.43.sslip.io
if not exist "%D%build" mkdir "%D%build"
> "%D%build\BuildConfig.cs" echo namespace QabulDesktop { static class BuildConfig { public const string Server = "%BACKEND_URL%"; } }
set RES=
if exist "%D%extension\manifest.json" (
  rem Ichidagi kengaytma ham shu backendga ulanadi
  powershell -NoProfile -ExecutionPolicy Bypass -File "%D%pack_ext.ps1" -Src "%D%extension" -Out "%D%build\kengaytma.zip" -Server "%BACKEND_URL%"
  set RES=-resource:"%D%build\kengaytma.zip",kengaytma.zip
)
"%F%\csc.exe" -nologo -codepage:65001 -target:winexe -optimize+ -win32icon:"%D%src\app.ico" -out:"%D%build\QabulAI.exe" ^
  -r:"%F%\WPF\UIAutomationClient.dll" -r:"%F%\WPF\UIAutomationTypes.dll" -r:"%F%\WPF\WindowsBase.dll" ^
  -r:System.Windows.Forms.dll -r:System.Drawing.dll -r:System.Web.Extensions.dll -r:System.Security.dll ^
  -r:System.IO.Compression.dll -r:System.IO.Compression.FileSystem.dll %RES% "%D%src\*.cs" "%D%build\BuildConfig.cs"
endlocal
