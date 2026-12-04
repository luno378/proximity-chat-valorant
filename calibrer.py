"""Calibration : indiquer à la souris où se trouve la minimap. À faire une fois par map.

Exemples :
    python calibrer.py --map ascent --image data/screenshots/ascent.png   (sur une capture)
    python calibrer.py --map ascent                                        (sur l'écran en direct)

Dans la fenêtre : clique-glisse un rectangle autour de la minimap, puis ENTRÉE (ou ESPACE).
Touche C pour annuler.
"""

import argparse
import time

import cv2

from proximite.capture import SourceImage, decouper, ecrire_image, source_jeu
from proximite.config import FICHIER_CALIBRATION, fichier_reference, sauver_calibration
from proximite.localisation import LocalisateurMinimap

TAILLE_MAX_AFFICHAGE = (1600, 900)  # pour que la fenêtre tienne sur l'écran


def main():
    parser = argparse.ArgumentParser(description="Calibrer la zone de la minimap")
    parser.add_argument("--map", required=True, help="nom de la map, ex : ascent")
    parser.add_argument("--image", help="capture d'écran à utiliser (sinon : écran en direct)")
    parser.add_argument("--ecran", type=int, default=1, help="numéro de l'écran (1 = principal)")
    parser.add_argument("--delai", type=int, default=5, help="secondes avant la capture en direct")
    parser.add_argument("--ecran-entier", action="store_true",
                        help="capturer tout l'écran au lieu de la seule fenêtre Valorant")
    args = parser.parse_args()

    # 1) Récupérer une image complète de l'écran
    if args.image:
        source = SourceImage(args.image)
    else:
        source = source_jeu(args.ecran, ecran_entier=args.ecran_entier)
        print(f"Capture dans {args.delai} s : ouvre la carte dans Valorant (touche M, ou minimap visible) !")
        for reste in range(args.delai, 0, -1):
            print(f"  {reste}...")
            time.sleep(1)
    image = source.image_complete()
    hauteur, largeur = image.shape[:2]

    # 2) Réduire l'image pour l'affichage si elle est trop grande
    echelle = min(1.0, TAILLE_MAX_AFFICHAGE[0] / largeur, TAILLE_MAX_AFFICHAGE[1] / hauteur)
    affichage = cv2.resize(image, None, fx=echelle, fy=echelle) if echelle < 1 else image

    # 3) Laisser l'utilisateur dessiner le rectangle
    titre = f"Calibration {args.map} : entoure la minimap puis ENTREE"
    x, y, l, h = cv2.selectROI(titre, affichage, showCrosshair=True, fromCenter=False)
    cv2.destroyAllWindows()
    if l == 0 or h == 0:
        print("Calibration annulée.")
        return

    # 4) Revenir aux vraies coordonnées (avant réduction)
    zone = {
        "x": round(x / echelle),
        "y": round(y / echelle),
        "largeur": round(l / echelle),
        "hauteur": round(h / echelle),
        "resolution": [largeur, hauteur],
        "ecran": args.ecran,
    }
    sauver_calibration(args.map, zone)
    print(f"Zone enregistrée pour '{args.map}' dans {FICHIER_CALIBRATION} :")
    print(f"  x={zone['x']} y={zone['y']} largeur={zone['largeur']} hauteur={zone['hauteur']}")
    if abs(zone["largeur"] - zone["hauteur"]) > 0.1 * max(zone["largeur"], zone["hauteur"]):
        print("  Remarque : la zone n'est pas carrée. La minimap l'est normalement, vérifie ton cadrage.")

    # 5) Garder l'image de la minimap comme "référence" : elle servira à retrouver
    #    la carte automatiquement à chaque capture (voir proximite/localisation.py)
    minimap = decouper(image, zone)
    ecrire_image(fichier_reference(args.map), minimap)
    print(f"  Référence enregistrée : {fichier_reference(args.map)}")
    try:
        LocalisateurMinimap(minimap, zone)
    except ValueError as erreur:
        print(f"  ATTENTION : {erreur}")

    # 6) Montrer le résultat découpé pour vérification
    cv2.imshow("Resultat (une touche pour fermer)", minimap)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
