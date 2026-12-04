"""Régler Mumble tout seul (plugin Link + audio positionnel), et retenir les réglages du joueur.

Mumble 1.5 garde ses réglages dans un fichier JSON :
    %LOCALAPPDATA%\\Mumble\\Mumble\\mumble_settings.json
Les noms des réglages viennent du code source de Mumble 1.5 (SettingsKeys.h, JSONSerialization.cpp).
Un plugin y est repéré par l'empreinte SHA-1 de son chemin complet (écrit avec des « / »).

On ne modifie que ce dont on a besoin : tous les autres réglages de Mumble sont gardés.
"""

import hashlib
import json
import os
import shutil
import sys
import urllib.parse
from pathlib import Path

from proximite.config import RACINE, ecrire_atomique

# Réglages conseillés (voir la doc : 6 m = 5 % de la largeur de la carte)
DISTANCE_MIN = 2.0
DISTANCE_MAX = 6.0
VOLUME_MIN = 0.0
PORT_MUMBLE = 64738

FICHIER_JOUEUR = RACINE / "joueur_reglages.json"


def fichier_reglages_mumble() -> Path:
    """Où Mumble 1.5 range ses réglages sur ce PC."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) \
            / "Mumble" / "Mumble" / "mumble_settings.json"
    return Path.home() / ".config" / "Mumble" / "Mumble" / "mumble_settings.json"


def dossiers_mumble() -> list[Path]:
    """Dossiers où Mumble est installé d'habitude."""
    racines = [os.environ.get("ProgramFiles", r"C:\Program Files"),
               os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
    return [Path(r) / "Mumble" / "client" for r in racines] + [Path(r) / "Mumble" for r in racines]


def trouver_mumble() -> Path | None:
    """Chemin de mumble.exe, ou None s'il n'est pas installé."""
    for dossier in dossiers_mumble():
        if (dossier / "mumble.exe").exists():
            return dossier / "mumble.exe"
    trouve = shutil.which("mumble")
    return Path(trouve) if trouve else None


def cle_plugin(chemin: str) -> str:
    """Mumble repère un plugin par le SHA-1 de son chemin (en UTF-8, avec des « / »)."""
    return hashlib.sha1(chemin.encode("utf-8")).hexdigest()


def configurer_mumble(fichier: Path | None = None, mumble: Path | None = None) -> list[str]:
    """Active Link et l'audio positionnel. Renvoie la liste de ce qui a été fait.

    Mumble doit être FERMÉ : il réécrit ses réglages en quittant et effacerait les nôtres.
    """
    fichier = Path(fichier) if fichier else fichier_reglages_mumble()
    mumble = mumble or trouver_mumble()
    fait = []

    reglages = {}
    if fichier.exists():
        try:
            reglages = json.loads(fichier.read_text(encoding="utf-8"))
            if not isinstance(reglages, dict):
                raise ValueError("pas un objet JSON")
        except ValueError:
            sauvegarde = fichier.with_name(fichier.name + ".abime")
            shutil.copyfile(fichier, sauvegarde)
            fait.append(f"ancien fichier de réglages illisible : copié dans {sauvegarde.name}")
            reglages = {}
    reglages.setdefault("settings_version", 1)

    position = reglages.setdefault("positional_audio", {})
    position.update({
        "enable_positional_audio": True,     # Sortie audio > Audio positionnel
        "use_headphone_mode": True,          # gauche / droite pour un casque
        "minimum_distance": DISTANCE_MIN,
        "maximum_distance": DISTANCE_MAX,
        "minimum_volume": VOLUME_MIN,
        "transmit_position": True,           # Plugins > Lier au jeu et transmettre la position
    })
    fait.append(f"audio positionnel activé ({DISTANCE_MIN:g} m / {DISTANCE_MAX:g} m / {VOLUME_MIN:.0%})")

    if mumble is not None:
        link = mumble.parent / "plugins" / "link.dll"
        chemin = link.as_posix()
        plugins = reglages.setdefault("plugins", {})
        plugins[cle_plugin(chemin)] = {
            "path": chemin, "enabled": True, "positional_data_enabled": True,
            "keyboard_monitoring_allowed": False,
        }
        fait.append("plugin Link activé" + ("" if link.exists() else " (link.dll introuvable : à vérifier)"))
    else:
        fait.append("Mumble introuvable : plugin Link à activer à la main")

    ecrire_atomique(fichier, json.dumps(reglages, indent=4, ensure_ascii=False))
    return fait


def adresse_mumble(nom: str, serveur: str) -> str:
    """Lien qui ouvre Mumble directement connecté : mumble://Nom@192.168.1.20:64738/"""
    hote, _, port = serveur.strip().partition(":")
    return f"mumble://{urllib.parse.quote(nom.strip())}@{hote}:{port or PORT_MUMBLE}/"


def charger_joueur(fichier: Path = FICHIER_JOUEUR) -> dict:
    """Réglages retenus par INSTALLER_JOUEUR.bat ({} s'il n'y en a pas)."""
    try:
        reglages = json.loads(Path(fichier).read_text(encoding="utf-8"))
        return reglages if isinstance(reglages, dict) else {}
    except (OSError, ValueError):
        return {}


def sauver_joueur(reglages: dict, fichier: Path = FICHIER_JOUEUR) -> None:
    ecrire_atomique(Path(fichier), json.dumps(reglages, indent=2, ensure_ascii=False))
