# Fabrique l'installateur : dist\ProximityChat-Setup.exe
#   1. PyInstaller emballe le logiciel (build\pyinstaller\ProximityChat\)
#   2. Inno Setup en fait un installateur classique (sans droits administrateur)
# Prérequis : le .venv du projet (avec pyinstaller) et Inno Setup 6.
$ErrorActionPreference = "Stop"
$racine = Split-Path $PSScriptRoot -Parent
Set-Location $racine

$python = Join-Path $racine ".venv\Scripts\python.exe"
& $python installateur\icone.py
if ($LASTEXITCODE) { throw "Icône impossible à fabriquer" }

& $python -m PyInstaller --noconfirm --clean --log-level WARN `
  --distpath build\pyinstaller --workpath build\travail installateur\ProximityChat.spec
if ($LASTEXITCODE) { throw "PyInstaller a échoué" }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 introuvable : winget install JRSoftware.InnoSetup" }
& $iscc /Q installateur\ProximityChat.iss
if ($LASTEXITCODE) { throw "Inno Setup a échoué" }

$setup = Get-Item dist\ProximityChat-Setup.exe
"Installateur prêt : $($setup.FullName) ($([math]::Round($setup.Length / 1MB, 1)) Mo)"

# Analyse antivirus (Microsoft Defender, puis VirusTotal si la clé est enregistrée) :
# résultats publiés sur le site dans site\public\securite.json
& $python installateur\antivirus.py
if ($LASTEXITCODE) { throw "Analyse antivirus impossible" }
