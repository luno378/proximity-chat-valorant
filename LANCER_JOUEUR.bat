@echo off
rem Pour jouer : double-clic sur ce fichier (apres INSTALLER_JOUEUR.bat).
chcp 65001 >nul
cd /d "%~dp0"
title Chat de proximite (joueur) - laisse cette fenetre ouverte

if exist joueur_reglages.json goto pret
echo Lance d'abord INSTALLER_JOUEUR.bat.
pause
exit /b 1

:pret
set "PY=py -3"
py -3 --version >nul 2>&1
if not errorlevel 1 goto lancer
set "PY=python"
python --version >nul 2>&1
if not errorlevel 1 goto lancer
echo Python est introuvable : relance INSTALLER_JOUEUR.bat.
pause
exit /b 1

:lancer
%PY% joueur.py --ouvrir-mumble
echo.
pause
