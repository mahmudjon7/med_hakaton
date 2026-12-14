# Kengaytmani zip qiladi: panel.js dagi server manzili markaziy backendga almashtiriladi (build.cmd chaqiradi)
param([string]$Src, [string]$Out, [string]$Server)
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("qabul_ext_" + [guid]::NewGuid())
Copy-Item $Src $tmp -Recurse
$p = Join-Path $tmp "panel.js"
$t = [IO.File]::ReadAllText($p)
$t = [regex]::Replace($t, 'const DEFAULT_SERVER = "[^"]*";', "const DEFAULT_SERVER = `"$Server`";")
[IO.File]::WriteAllText($p, $t, (New-Object Text.UTF8Encoding $false))
Compress-Archive -Path (Join-Path $tmp "*") -DestinationPath $Out -Force
Remove-Item $tmp -Recurse -Force
