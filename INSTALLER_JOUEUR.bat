@echo off
rem Installation cote joueur : double-clic sur ce fichier.
chcp 65001 >nul
cd /d "%~dp0"
title Installation du chat de proximite (joueur)

set "PY=py -3"
py -3 --version >nul 2>&1
if not errorlevel 1 goto python_ok
set "PY=python"
python --version >nul 2>&1
if not errorlevel 1 goto python_ok

echo Python n'est pas installe sur ce PC.
where winget >nul 2>&1
if errorlevel 1 goto python_manuel
choice /m "Je l'installe maintenant ? Telechargement officiel, environ 30 Mo"
if errorlevel 2 goto python_manuel
winget install --id Python.Python.3.12 --exact --source winget --accept-package-agreements --accept-source-agreements
echo.
echo Python est installe. FERME cette fenetre puis relance INSTALLER_JOUEUR.bat.
pause
exit /b 0

:python_manuel
echo Installe Python depuis https://www.python.org
echo IMPORTANT : coche la case "Add python.exe to PATH" pendant l'installation.
echo Puis relance INSTALLER_JOUEUR.bat.
pause
exit /b 1

:python_ok
%PY% installer_joueur.py
