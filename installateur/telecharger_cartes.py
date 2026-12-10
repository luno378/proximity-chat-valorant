"""Prépare les références des cartes (logiciel/cartes/<nom>/sol.png + cartes.json).

    .venv\\Scripts\\python.exe installateur\\telecharger_cartes.py

Source : valorant-api.com (projet communautaire), qui donne pour chaque carte l'image de sa
minimap et son échelle (xMultiplier : unités du jeu, en centimètres, vers l'image).
On ne garde PAS l'image : seulement la forme du sol (blanc = on peut marcher, noir = vide),
réduite à TAILLE pixels. C'est tout ce dont le logiciel a besoin pour reconnaître la carte
sur la minimap et convertir une position en mètres. Rien n'est téléchargé par le logiciel
des joueurs : les références sont livrées avec lui.
"""

import json
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

API = "https://valorant-api.com/v1/maps"
TAILLE = 717                       # côté de la référence (px) : précis et rapide à comparer
DOSSIER = Path(__file__).resolve().parents[1] / "logiciel" / "cartes"


def lire_web(url: str) -> bytes:
    requete = urllib.request.Request(url, headers={"User-Agent": "ProximityChat-cartes"})
    with urllib.request.urlopen(requete, timeout=30) as r:
        return r.read()


def sol_depuis_minimap(png: bytes) -> np.ndarray:
    """Forme du sol : les pixels non transparents de l'image de la minimap."""
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        raise ValueError("image de minimap sans transparence")
    sol = (image[..., 3] > 128).astype(np.float32)
    sol = cv2.resize(sol, (TAILLE, TAILLE), interpolation=cv2.INTER_AREA)
    return (sol * 255).round().astype(np.uint8)


def main():
    cartes = json.loads(lire_web(API))["data"]
    infos = {}
    for c in cartes:
        # seulement les vraies cartes (avec une échelle) : pas le stand de tir ni les cartes de mêlée
        if not c.get("displayIcon") or not c.get("xMultiplier"):
            continue
        nom = c["displayName"].strip().lower().replace(" ", "-")
        sol = sol_depuis_minimap(lire_web(c["displayIcon"]))
        (DOSSIER / nom).mkdir(parents=True, exist_ok=True)
        cv2.imencode(".png", sol)[1].tofile(str(DOSSIER / nom / "sol.png"))
        # image entière = 1 / xMultiplier unités du jeu (centimètres)
        infos[nom] = {"largeur_m": round(1.0 / abs(c["xMultiplier"]) / 100.0, 2)}
        print(f"{nom:10s} {infos[nom]['largeur_m']} m")
    if not infos:
        sys.exit("aucune carte trouvée")
    (DOSSIER / "cartes.json").write_text(json.dumps(infos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(infos)} cartes écrites dans {DOSSIER}")


if __name__ == "__main__":
    main()
