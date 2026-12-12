@echo off
rem Qabul AI desktop: Windows'dagi .NET Framework 4 kompilyatori bilan yig'ish (hech narsa o'rnatish shart emas)
setlocal
set F=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
set D=%~dp0
if not exist "%D%build" mkdir "%D%build"
set RES=
if exist "%D%extension\manifest.json" (
  powershell -NoProfile -Command "Compress-Archive -Path '%D%extension\*' -DestinationPath '%D%build\kengaytma.zip' -Force"
  set RES=-resource:"%D%build\kengaytma.zip",kengaytma.zip
)
"%F%\csc.exe" -nologo -codepage:65001 -target:winexe -optimize+ -win32icon:"%D%src\app.ico" -out:"%D%build\QabulAI.exe" ^
  -r:"%F%\WPF\UIAutomationClient.dll" -r:"%F%\WPF\UIAutomationTypes.dll" -r:"%F%\WPF\WindowsBase.dll" ^
  -r:System.Windows.Forms.dll -r:System.Drawing.dll -r:System.Web.Extensions.dll -r:System.Security.dll ^
  -r:System.IO.Compression.dll -r:System.IO.Compression.FileSystem.dll %RES% "%D%src\*.cs"
endlocal
