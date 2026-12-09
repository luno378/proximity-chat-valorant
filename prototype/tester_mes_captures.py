"""Tester le recalage sur TES captures (minimap « centrée sur le joueur »).

    python -m prototype.tester_mes_captures --map breeze --image data\\screenshots_centre
    python -m prototype.tester_mes_captures --map breeze --image data\\screenshots_centre --rotation

1. Sur la première capture, entoure la minimap à la souris puis ENTRÉE (retenu ensuite).
2. Le programme cherche l'échelle (une fois), puis la position de chaque capture.
3. Pour chaque capture, il enregistre dans prototype/resultats/ la carte de référence avec
   la position trouvée (point rouge) et la zone que montrait la minimap (cercle).
   Regarde si le point est bien là où tu étais.

« marge » : plus elle est grande, plus le programme est sûr de lui (moins de 0,05 : douteux).
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from proximite.capture import ecrire_image, lire_image
from proximite.config import DOSSIER_DATA, ecrire_atomique
from logiciel.recalage import Recaleur, angles_complets, decouper_disque, sol_signe

SORTIE = Path(__file__).resolve().parent / "resultats"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
CARTE_M = 120.0


def fichier_reglage(nom_map):
    return DOSSIER_DATA / "maps" / nom_map / "minimap_centree.json"


def choisir_zone(image):
    h, l = image.shape[:2]
    e = min(1.0, 1600 / l, 900 / h)
    vue = cv2.resize(image, None, fx=e, fy=e) if e < 1 else image
    x, y, lz, hz = cv2.selectROI("Entoure la minimap puis ENTREE", vue, showCrosshair=True)
    cv2.destroyAllWindows()
    if not lz or not hz:
        raise SystemExit("Annulé.")
    return {"x": round(x / e), "y": round(y / e), "largeur": round(lz / e), "hauteur": round(hz / e)}


def disque_minimap(image, zone):
    cote = min(zone["largeur"], zone["hauteur"])
    cx = zone["x"] + zone["largeur"] / 2 - 0.5
    cy = zone["y"] + zone["hauteur"] / 2 - 0.5
    return decouper_disque(sol_signe(image), cx, cy, cote), cote


def recaler(freq, fen, cote, echelle, rotation):
    rec = Recaleur(freq, echelle, cote)
    if not rotation:
        return rec.recaler(fen, (0.0,))
    r = rec.recaler(fen, angles_complets(5.0))
    r2 = rec.recaler(fen, tuple(r["angle"] + d for d in range(-4, 5)))
    return r2 if r2["score"] >= r["score"] else r


def chercher_echelle(freq, fen, cote, rotation):
    """Essaie des échelles de 0,25 à 1,6 (la part de carte visible dépend du zoom de la minimap)."""
    meilleur = None
    for echelle in np.geomspace(0.25, 1.6, 34):
        r = recaler(freq, fen, cote, float(echelle), rotation)
        if meilleur is None or r["score"] > meilleur[1]["score"]:
            meilleur = (float(echelle), r)
    e0 = meilleur[0]
    for echelle in np.linspace(e0 * 0.95, e0 * 1.05, 11):
        r = recaler(freq, fen, cote, float(echelle), rotation)
        if r["score"] > meilleur[1]["score"]:
            meilleur = (float(echelle), r)
    return meilleur


def dessiner(freq, r, cote, echelle, nom):
    vue = cv2.cvtColor((freq * 180 + 40).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    centre = (int(r["x"]), int(r["y"]))
    cv2.circle(vue, centre, int(cote / 2 / echelle), (0, 200, 255), 2)
    cv2.circle(vue, centre, 6, (40, 40, 230), -1)
    texte = f"score {r['score']:.2f}  marge {r['marge']:.2f}"
    cv2.putText(vue, texte, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 3)
    cv2.putText(vue, texte, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
    ecrire_image(SORTIE / f"position_{nom}.png", vue)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--map", required=True)
    p.add_argument("--image", required=True, help="une capture ou un dossier de captures")
    p.add_argument("--rotation", action="store_true", help="minimap qui tourne (angle inconnu)")
    p.add_argument("--rechercher-echelle", action="store_true", help="refaire la recherche d'échelle")
    p.add_argument("--nouvelle-zone", action="store_true", help="réentourer la minimap")
    args = p.parse_args()

    nom_map = args.map.lower()
    freq_png = DOSSIER_DATA / "maps" / nom_map / "sol_grande_carte.png"
    if not freq_png.exists():
        raise SystemExit(f"Pas de référence {freq_png} : il faut d'abord des images de la grande carte.")
    freq = lire_image(freq_png)[:, :, 0].astype(np.float32) / 255.0

    chemin = Path(args.image)
    fichiers = sorted(f for f in chemin.iterdir() if f.suffix.lower() in EXTENSIONS) \
        if chemin.is_dir() else [chemin]
    if not fichiers:
        raise SystemExit(f"Aucune image dans {chemin}")

    reglage_f = fichier_reglage(nom_map)
    reglage = json.loads(reglage_f.read_text(encoding="utf-8")) if reglage_f.exists() else {}
    premiere = lire_image(fichiers[0])
    if args.nouvelle_zone or "zone" not in reglage:
        reglage["zone"] = choisir_zone(premiere)
    if args.rechercher_echelle or "echelle" not in reglage:
        fen, cote = disque_minimap(premiere, reglage["zone"])
        print("Recherche de l'échelle (une fois)...")
        reglage["echelle"], r = chercher_echelle(freq, fen, cote, args.rotation)
        print(f"  échelle {reglage['echelle']:.3f} : la minimap montre "
              f"{100 * cote / reglage['echelle'] / freq.shape[1]:.0f} % de la largeur de la carte")
    ecrire_atomique(reglage_f, json.dumps(reglage, indent=2))

    for f in fichiers:
        fen, cote = disque_minimap(lire_image(f), reglage["zone"])
        r = recaler(freq, fen, cote, reglage["echelle"], args.rotation)
        m_px = CARTE_M / freq.shape[1]
        doute = "  (DOUTEUX)" if r["marge"] < 0.05 else ""
        print(f"{f.name} : x={r['x'] * m_px:5.1f} m  y={r['y'] * m_px:5.1f} m  angle {r['angle']:5.1f}°  "
              f"score {r['score']:.2f}  marge {r['marge']:.2f}{doute}")
        dessiner(freq, r, cote, reglage["echelle"], f.stem)
    print(f"Images enregistrées dans {SORTIE}")


if __name__ == "__main__":
    main()
