"""Régler les couleurs d'équipe à partir d'une capture (utile en mode observateur).

Exemple :
    python regler_couleurs.py --image data/screenshots/observateur1.png

Dans la fenêtre :
  1. clic gauche sur une icône de joueur (n'importe où dessus)
  2. touche pour nommer cette couleur :
       R rouge   C cyan   B bleu   V vert   O orange   J jaune   P violet
  3. recommencer pour l'autre équipe, puis S pour enregistrer (config/couleurs.json)
  Z : tout effacer      Q / Échap : quitter sans enregistrer
Les couleurs enregistrées servent ensuite à observateur.py et tester_detection.py.
"""

import argparse

import cv2
import numpy as np

from proximite.capture import lire_image
from proximite.config import FICHIER_COULEURS, charger_couleurs, sauver_couleurs
from proximite.detection import _teintes_contour

FENETRE = "Couleurs d'equipe (S = enregistrer, Q = quitter)"
TAILLE_MAX = (1600, 900)
RAYON = 14           # pixels (de l'image d'origine) autour du clic : toute l'icône
TOLERANCE = 8        # teinte : +/- autour de la teinte mesurée (sur 180)
TOUCHES = {"r": "rouge", "c": "cyan", "b": "bleu", "v": "vert", "o": "orange", "j": "jaune", "p": "violet"}


def teinte_mediane(teintes: np.ndarray) -> float:
    """Médiane "circulaire" (0 et 180 sont voisins : le rouge est des deux côtés)."""
    angles = teintes.astype(np.float64) * (2 * np.pi / 180.0)
    moyenne = np.arctan2(np.sin(angles).mean(), np.cos(angles).mean())
    # On "déroule" autour de la moyenne puis on prend la médiane (robuste aux pixels parasites)
    ecarts = (teintes.astype(np.float64) - moyenne * 180 / (2 * np.pi) + 90) % 180 - 90
    return float((moyenne * 180 / (2 * np.pi) + np.median(ecarts)) % 180)


def plages_autour(teinte: float, tolerance: float = TOLERANCE) -> list[tuple[int, int]]:
    """Plage(s) [min, max] de teinte autour de `teinte`, coupée en deux si elle passe par 0/180."""
    bas, haut = teinte - tolerance, teinte + tolerance
    if bas < 0:
        return [(0, int(round(haut))), (int(round(180 + bas)), 180)]
    if haut > 180:
        return [(0, int(round(haut - 180))), (int(round(bas)), 180)]
    return [(int(round(bas)), int(round(haut)))]


def echantillonner(image: np.ndarray, x: int, y: int, rayon: int = RAYON):
    """Teintes du contour coloré de l'icône sous le clic (sans le portrait du centre).

    On prend les pixels bien colorés autour du clic, on calcule le centre de l'icône,
    puis on ne garde que l'anneau extérieur : on peut cliquer n'importe où sur l'icône.
    """
    h, l = image.shape[:2]
    x0, x1, y0, y1 = max(0, x - rayon), min(l, x + rayon + 1), max(0, y - rayon), min(h, y + rayon + 1)
    hsv = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    colores = (hsv[:, :, 1] >= 100) & (hsv[:, :, 2] >= 90)
    if colores.sum() < 5:
        return hsv[:, :, 0][colores]
    ys, xs = np.nonzero(colores)
    return _teintes_contour(hsv[:, :, 0], colores, float(xs.mean()), float(ys.mean()))


def main():
    parser = argparse.ArgumentParser(description="Régler les couleurs d'équipe au clic")
    parser.add_argument("--image", required=True, help="capture d'écran (mode observateur)")
    args = parser.parse_args()

    image = lire_image(args.image)
    hauteur, largeur = image.shape[:2]
    echelle = min(1.0, TAILLE_MAX[0] / largeur, TAILLE_MAX[1] / hauteur)
    affichage = cv2.resize(image, None, fx=echelle, fy=echelle) if echelle < 1 else image.copy()

    deja, _ = charger_couleurs()
    couleurs = dict(deja) if deja else {}
    etat = {"teinte": None, "point": None}

    def souris(evenement, x, y, flags, param):
        if evenement != cv2.EVENT_LBUTTONDOWN:
            return
        ox, oy = round(x / echelle), round(y / echelle)
        teintes = echantillonner(image, ox, oy)
        if teintes.size < 5:
            print("Pas assez de pixels colorés ici : clique sur une icône de joueur.")
            return
        etat["teinte"], etat["point"] = teinte_mediane(teintes), (x, y)
        print(f"Teinte mesurée : {etat['teinte']:.0f} (sur {teintes.size} pixels). "
              f"Appuie sur une lettre pour la nommer : "
              + ", ".join(f"{k.upper()}={v}" for k, v in TOUCHES.items()))

    cv2.namedWindow(FENETRE)
    cv2.setMouseCallback(FENETRE, souris)
    print(__doc__)
    if couleurs:
        print(f"Couleurs déjà réglées : {couleurs}")
    while True:
        vue = affichage.copy()
        if etat["point"]:
            cv2.circle(vue, etat["point"], max(4, round(RAYON * echelle)), (255, 255, 255), 1)
        lignes = [f"{nom}: {plages}" for nom, plages in couleurs.items()] or ["(aucune couleur)"]
        for i, ligne in enumerate(lignes):
            cv2.putText(vue, ligne, (10, 25 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)
            cv2.putText(vue, ligne, (10, 25 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)
        cv2.imshow(FENETRE, vue)
        touche = cv2.waitKey(30) & 0xFF
        if touche in (ord("q"), ord("Q"), 27):
            print("Quitté sans enregistrer.")
            break
        lettre = chr(touche).lower() if touche < 128 else ""
        if lettre in TOUCHES and etat["teinte"] is not None:
            nom = TOUCHES[lettre]
            couleurs[nom] = plages_autour(etat["teinte"])
            print(f"{nom} = {couleurs[nom]}")
            etat["teinte"] = None
        elif lettre == "z":
            couleurs.clear()
            print("Couleurs effacées.")
        elif lettre == "s":
            if not couleurs:
                print("Rien à enregistrer.")
                continue
            # Le jaune ressemble au feuillage : on ne s'en sert pour chercher les icônes
            # que s'il est la seule couleur réglée.
            detectees = [nom for nom in couleurs if nom != "jaune"] or list(couleurs)
            sauver_couleurs(couleurs, detectees)
            print(f"Enregistré dans {FICHIER_COULEURS} : {couleurs} (recherche : {detectees})")
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
