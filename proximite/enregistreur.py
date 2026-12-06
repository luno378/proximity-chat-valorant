"""Enregistre la partie (grande carte brute + ce que le suivi en a fait) pour corriger les bugs.

Option --enregistrer de l'observateur. Seulement quand la carte est ouverte (des icônes sont
vues). Chaque partie va dans data/enregistrements/<date-heure>/ :
  - f000123.jpg : la carte telle que capturée (sans rien dessiné dessus) ;
  - journal.jsonl : une ligne par image (icônes détectées, joueurs vus et estimés, morts,
    agents, messages de la console).
Rien n'est envoyé nulle part : c'est un dossier sur ce PC. On garde les 3 dernières parties
(les plus anciennes sont effacées) et au plus MAX_IMAGES images par partie.
"""

import json
import re
import shutil
import time
from pathlib import Path

import cv2

DOSSIER = Path(__file__).resolve().parent.parent / "data" / "enregistrements"
MAX_IMAGES = 15000        # ~1 h de carte ouverte à 4 images/s (~1 Go)
GARDER = 3                # parties gardées
QUALITE_JPEG = 92
NOM_PARTIE = re.compile(r"\d{8}-\d{6}")


class Enregistreur:
    def __init__(self, dossier: Path = DOSSIER, max_images: int = MAX_IMAGES, garder: int = GARDER):
        dossier.mkdir(parents=True, exist_ok=True)
        anciennes = sorted(d for d in dossier.iterdir() if d.is_dir() and NOM_PARTIE.fullmatch(d.name))
        for vieille in anciennes[:max(0, len(anciennes) - (garder - 1))]:
            shutil.rmtree(vieille, ignore_errors=True)   # seulement nos propres dossiers « date-heure »
        self.dossier = dossier / time.strftime("%Y%m%d-%H%M%S")
        self.dossier.mkdir()
        self.journal = open(self.dossier / "journal.jsonl", "a", encoding="utf-8")
        self.nombre, self.max_images, self.dernier_message = 0, max_images, 0.0

    def ajouter(self, carte, detections, vus: dict, estimees: dict, etat: dict, evenements=()) -> None:
        """Une capture. Ne fait rien si la carte est fermée (aucune icône) ou si c'est plein."""
        if not detections or self.nombre >= self.max_images:
            return
        nom = f"f{self.nombre:06d}.jpg"
        ok, donnees = cv2.imencode(".jpg", carte, [cv2.IMWRITE_JPEG_QUALITY, QUALITE_JPEG])
        if not ok:
            return
        (self.dossier / nom).write_bytes(donnees.tobytes())
        messages = [e["texte"] for e in evenements if e.get("t", 0) > self.dernier_message]
        if messages:
            self.dernier_message = max(e.get("t", 0) for e in evenements)
        ligne = {
            "n": self.nombre, "t": round(time.time(), 2), "image": nom,
            "detections": [[round(d.nx, 4), round(d.ny, 4), d.couleur] for d in detections],
            "vus": {n: [round(x, 4), round(y, 4)] for n, (x, y) in vus.items()},
            "estimees": {n: [round(x, 4), round(y, 4)] for n, (x, y) in estimees.items()},
            "etats": etat.get("etats", {}), "agents": etat.get("agents", {}), "messages": messages,
        }
        self.journal.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        self.journal.flush()
        self.nombre += 1

    def fermer(self) -> None:
        self.journal.close()
