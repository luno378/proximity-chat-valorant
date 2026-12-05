"""Lecture / écriture des réglages enregistrés (ici : la zone de la minimap par map)."""

import json
import os
from pathlib import Path

# Dossier racine du projet (le dossier qui contient "proximite/")
RACINE = Path(__file__).resolve().parent.parent
DOSSIER_CONFIG = RACINE / "config"
DOSSIER_DATA = RACINE / "data"
FICHIER_CALIBRATION = DOSSIER_CONFIG / "calibration.json"
FICHIER_SON = DOSSIER_CONFIG / "reglages_son.json"
FICHIER_SALON = DOSSIER_CONFIG / "salon.json"   # code du salon vocal (géré dans le panneau)
FICHIER_TURN = DOSSIER_CONFIG / "turn.json"     # serveur relais du salon vocal (facultatif, voir relais.py)


def fichier_reference(nom_map: str) -> Path:
    """Image de la minimap enregistrée à la calibration (sert à la retrouver automatiquement)."""
    return DOSSIER_DATA / "maps" / nom_map.lower() / "reference_minimap.png"


def charger_calibrations() -> dict:
    """Renvoie toutes les zones enregistrées : {"ascent": {...}, "bind": {...}}."""
    if not FICHIER_CALIBRATION.exists():
        return {}
    try:
        return json.loads(FICHIER_CALIBRATION.read_text(encoding="utf-8"))
    except ValueError as erreur:
        raise SystemExit(f"{FICHIER_CALIBRATION} est abîmé ({erreur}). "
                         "Supprime-le et refais la calibration.")


def sauver_calibration(nom_map: str, zone: dict) -> None:
    """Enregistre (ou remplace) la zone de la minimap pour une map."""
    calibrations = charger_calibrations()
    calibrations[nom_map.lower()] = zone
    ecrire_atomique(FICHIER_CALIBRATION, json.dumps(calibrations, indent=2, ensure_ascii=False))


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


def fichier_zone_grande_carte(nom_map: str) -> Path:
    """Sol de la GRANDE carte appris en partie : sert à savoir où est la carte (grande_carte.zone_carte)."""
    return DOSSIER_DATA / "maps" / nom_map.lower() / "zone_grande_carte_v2.npz"


FICHIER_COULEURS = DOSSIER_CONFIG / "couleurs.json"


_derniere_couleurs = (None, None)  # dernière lecture réussie (si le fichier devient illisible)
_erreur_signalee = None


def charger_couleurs():
    """Couleurs d'équipe réglées avec regler_couleurs.py : (couleurs, detectees), ou (None, None).

    Lu à chaque capture par l'observateur : un fichier illisible (en cours d'écriture, modifié
    à la main...) ne doit pas l'arrêter. On garde alors la dernière version valide.
    """
    global _derniere_couleurs, _erreur_signalee
    if not FICHIER_COULEURS.exists():
        _derniere_couleurs = (None, None)
        return _derniere_couleurs
    try:
        donnees = json.loads(FICHIER_COULEURS.read_text(encoding="utf-8"))
        couleurs = {str(nom): [(int(p[0]), int(p[1])) for p in plages]
                    for nom, plages in donnees["couleurs"].items()}
        detectees = [str(nom) for nom in donnees.get("detectees", couleurs) if nom in couleurs]
        _derniere_couleurs, _erreur_signalee = (couleurs, detectees), None
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as erreur:
        if _erreur_signalee != str(erreur):
            print(f"ATTENTION : {FICHIER_COULEURS.name} illisible ({erreur}). "
                  "On garde les couleurs précédentes.")
            _erreur_signalee = str(erreur)
    return _derniere_couleurs


def ecrire_atomique(chemin: Path, texte: str) -> None:
    """Écrit d'un coup : un lecteur voit l'ancien fichier ou le nouveau, jamais un morceau."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    provisoire = chemin.with_name(chemin.name + ".tmp")
    provisoire.write_text(texte, encoding="utf-8")
    os.replace(provisoire, chemin)


def sauver_couleurs(couleurs: dict, detectees) -> None:
    ecrire_atomique(FICHIER_COULEURS, json.dumps(
        {"couleurs": {nom: [list(p) for p in plages] for nom, plages in couleurs.items()},
         "detectees": list(detectees)}, indent=2, ensure_ascii=False))
