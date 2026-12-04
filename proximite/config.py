"""Lecture / écriture des réglages enregistrés (ici : la zone de la minimap par map)."""

import json
from pathlib import Path

# Dossier racine du projet (le dossier qui contient "proximite/")
RACINE = Path(__file__).resolve().parent.parent
DOSSIER_CONFIG = RACINE / "config"
DOSSIER_DATA = RACINE / "data"
FICHIER_CALIBRATION = DOSSIER_CONFIG / "calibration.json"


def fichier_reference(nom_map: str) -> Path:
    """Image de la minimap enregistrée à la calibration (sert à la retrouver automatiquement)."""
    return DOSSIER_DATA / "maps" / nom_map.lower() / "reference_minimap.png"


def charger_calibrations() -> dict:
    """Renvoie toutes les zones enregistrées : {"ascent": {...}, "bind": {...}}."""
    if not FICHIER_CALIBRATION.exists():
        return {}
    return json.loads(FICHIER_CALIBRATION.read_text(encoding="utf-8"))


def sauver_calibration(nom_map: str, zone: dict) -> None:
    """Enregistre (ou remplace) la zone de la minimap pour une map."""
    calibrations = charger_calibrations()
    calibrations[nom_map.lower()] = zone
    DOSSIER_CONFIG.mkdir(parents=True, exist_ok=True)
    FICHIER_CALIBRATION.write_text(
        json.dumps(calibrations, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def zone_pour_map(nom_map: str) -> dict:
    """Renvoie la zone d'une map, ou explique quoi faire si elle n'existe pas."""
    calibrations = charger_calibrations()
    zone = calibrations.get(nom_map.lower())
    if zone is None:
        connues = ", ".join(calibrations) or "aucune"
        raise SystemExit(
            f"Pas de calibration pour la map '{nom_map}' (maps calibrées : {connues}).\n"
            f"Lance d'abord : python calibrer.py --map {nom_map}"
        )
    return zone


def fichier_modele_sol(nom_map: str) -> Path:
    """Modèle de sol appris pour une map (voir proximite/detection.py)."""
    return DOSSIER_DATA / "maps" / nom_map.lower() / "modele_sol.npz"


FICHIER_COULEURS = DOSSIER_CONFIG / "couleurs.json"


def charger_couleurs():
    """Couleurs d'équipe réglées avec regler_couleurs.py : (couleurs, detectees), ou (None, None)."""
    if not FICHIER_COULEURS.exists():
        return None, None
    donnees = json.loads(FICHIER_COULEURS.read_text(encoding="utf-8"))
    couleurs = {nom: [tuple(plage) for plage in plages] for nom, plages in donnees["couleurs"].items()}
    return couleurs, list(donnees.get("detectees", couleurs))


def sauver_couleurs(couleurs: dict, detectees) -> None:
    DOSSIER_CONFIG.mkdir(parents=True, exist_ok=True)
    FICHIER_COULEURS.write_text(json.dumps(
        {"couleurs": {nom: [list(p) for p in plages] for nom, plages in couleurs.items()},
         "detectees": list(detectees)}, indent=2, ensure_ascii=False), encoding="utf-8")
