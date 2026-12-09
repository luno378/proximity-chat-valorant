# Met la doc en ligne (GitHub Pages) : https://rooky378.github.io/proximity-chat-valorant/
# A lancer depuis le dossier docs :   .\publier.ps1
# Il faut "gh" connecte a ton compte GitHub (gh auth status).
# Seule la doc compilee part, sur la branche gh-pages du depot (le code est sur la branche main).

$depot = "https://github.com/rooky378/proximity-chat-valorant.git"
$dossier = Join-Path $env:TEMP "doc-proximity-pages"

function Stop-Publication($message) {
    Pop-Location
    Write-Host "ERREUR : $message" -ForegroundColor Red
    exit 1
}

Push-Location $PSScriptRoot

# 1. Compiler la doc pour le sous-dossier GitHub Pages
$env:DOC_BASE = "/proximity-chat-valorant/"
npx vuepress build . --clean-cache
$code = $LASTEXITCODE
Remove-Item Env:DOC_BASE
if ($code -ne 0) { Stop-Publication "la compilation de la doc a echoue." }

# 2. Recuperer le depot en ligne et remplacer son contenu par la nouvelle doc
if (Test-Path $dossier) { Remove-Item $dossier -Recurse -Force }
git clone --quiet --depth 1 --branch gh-pages $depot $dossier
if ($LASTEXITCODE -ne 0) { Stop-Publication "impossible de recuperer $depot (gh auth status ?)." }
Get-ChildItem $dossier -Force | Where-Object Name -notin ".git", "README.md" | Remove-Item -Recurse -Force
Copy-Item ".vuepress\dist\*" $dossier -Recurse
New-Item (Join-Path $dossier ".nojekyll") -ItemType File -Force | Out-Null

# 3. Envoyer, seulement s'il y a du changement
Set-Location $dossier
git add -A
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Pop-Location
    Write-Host "Rien a publier : la doc en ligne est deja a jour."
    exit 0
}
git -c user.name="termi" -c user.email="termi@local" commit --quiet -m "Mise a jour de la documentation"
git push --quiet
if ($LASTEXITCODE -ne 0) { Stop-Publication "l'envoi vers GitHub a echoue." }
Pop-Location
Write-Host "Publie ! En ligne dans 1 a 2 minutes : https://rooky378.github.io/proximity-chat-valorant/" -ForegroundColor Green
