# Enregistre ta clé d'API VirusTotal sur CE PC, chiffrée pour TON compte Windows.
# (installateur\.virustotal.key : illisible ailleurs, et jamais envoyé sur GitHub)
# Ta clé : virustotal.com > connecte-toi > clic sur ton profil en haut à droite > API key.
$fichier = Join-Path $PSScriptRoot ".virustotal.key"
$cle = Read-Host "Colle ta clé d'API VirusTotal puis appuie sur Entrée" -AsSecureString
if ($cle.Length -lt 32) { Write-Host "Clé trop courte : rien n'a été enregistré." -ForegroundColor Red; exit 1 }
$cle | ConvertFrom-SecureString | Set-Content -Encoding ascii $fichier
Write-Host "Clé enregistrée (chiffrée) dans $fichier" -ForegroundColor Green
