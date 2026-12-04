# Met la doc en ligne (GitHub Pages) : https://rooky378.github.io/proximity-chat-valorant/
# A lancer depuis le dossier docs :   .\publier.ps1
# Il faut "gh" connecte a ton compte GitHub (gh auth status).
# Seule la doc compilee part en ligne : ni ton code, ni tes captures, ni tes notes.

$ErrorActionPreference = "Stop"
$depot = "https://github.com/rooky378/proximity-chat-valorant.git"
Set-Location $PSScriptRoot

$env:DOC_BASE = "/proximity-chat-valorant/"
npx vuepress build . --clean-cache
if ($LASTEXITCODE -ne 0) { throw "La compilation de la doc a echoue." }
Remove-Item Env:DOC_BASE

$dossier = Join-Path $env:TEMP "doc-proximity-pages"
if (Test-Path $dossier) { Remove-Item $dossier -Recurse -Force }
git clone --quiet --depth 1 $depot $dossier
Get-ChildItem $dossier -Force | Where-Object Name -notin ".git", "README.md" | Remove-Item -Recurse -Force
Copy-Item ".vuepress\dist\*" $dossier -Recurse
New-Item (Join-Path $dossier ".nojekyll") -ItemType File -Force | Out-Null

Set-Location $dossier
git add -A
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Host "Rien a publier : la doc en ligne est deja a jour."; exit 0 }
git -c user.name="termi" -c user.email="termi@local" commit --quiet -m "Mise a jour de la documentation"
git push --quiet
Write-Host "Publie ! En ligne dans 1 a 2 minutes : https://rooky378.github.io/proximity-chat-valorant/"
