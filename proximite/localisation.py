"""Retrouver la carte de la minimap automatiquement, à chaque capture.

Pourquoi ? On a constaté que la carte peut se décaler de quelques pixels
à l'intérieur de la minimap (elle suit un peu le joueur). Si on gardait
un rectangle fixe, les positions des joueurs seraient faussées.

Comment ?
  1. Le sol de la minimap est d'un gris parfaitement neutre (aucune couleur).
     On fabrique un "masque" : blanc là où le pixel est gris neutre, noir ailleurs.
  2. À la calibration, on garde la forme grise de la carte comme "modèle".
  3. À chaque capture, on cherche où ce modèle se trouve (autour de sa
     dernière position), et la zone de la minimap suit la carte.

Ainsi les positions normalisées (0 à 1) restent attachées à la carte elle-même.
"""

import cv2
import numpy as np

SCORE_MINIMUM = 0.5  # en dessous, on considère que la carte n'a pas été trouvée
ECHELLES_TEST = tuple(np.arange(0.90, 1.101, 0.02))  # captures de test (taille variable)
ECHELLE_DIRECT = (1.0,)  # écran en direct : même résolution que la calibration


def masque_carte(image: np.ndarray) -> np.ndarray:
    """Blanc (1) là où le pixel est gris neutre (le sol de la minimap), noir (0) ailleurs."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    saturation, luminosite = hsv[:, :, 1], hsv[:, :, 2]
    masque = (saturation <= 15) & (luminosite >= 100) & (luminosite <= 185)
    # Léger flou : tolère les petits écarts d'un pixel ou deux
    return cv2.GaussianBlur(masque.astype(np.float32), (5, 5), 0)


class LocalisateurMinimap:
    """Retrouve la carte grise de la minimap dans une image."""

    def __init__(self, reference: np.ndarray, zone_reference: dict):
        self.zone_reference = zone_reference

        # La forme de la carte = la plus grande tache grise de la référence.
        # (On ignore ainsi les petits bouts gris du décor 3D autour de la minimap.)
        binaire = (masque_carte(reference) > 0.5).astype(np.uint8)
        nombre, etiquettes, stats, _ = cv2.connectedComponentsWithStats(binaire)
        if nombre < 2:
            raise ValueError("Aucune zone grise trouvée dans la référence : recalibre la map.")
        plus_grande = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        x, y, l, h, aire = stats[plus_grande]
        if aire < 0.15 * reference.shape[0] * reference.shape[1]:
            print("ATTENTION : la carte grise occupe peu de place dans la zone calibrée. "
                  "Vérifie que tu as bien entouré la minimap.")

        marge = 6
        x0, y0 = max(0, x - marge), max(0, y - marge)
        x1 = min(reference.shape[1], x + l + marge)
        y1 = min(reference.shape[0], y + h + marge)
        forme = (etiquettes[y0:y1, x0:x1] == plus_grande).astype(np.float32)
        self.modele = cv2.GaussianBlur(forme, (5, 5), 0)
        self.decalage = (x0, y0)  # où commence le modèle à l'intérieur de la zone calibrée

    def localiser(self, image: np.ndarray, zone_approx: dict, marge: float = 0.3,
                  echelles=ECHELLES_TEST):
        """Cherche la carte autour de `zone_approx`.

        marge : jusqu'où chercher, en fraction de la taille de la minimap (0.3 = 30 %).
        Renvoie (zone, score) : la zone qui suit la carte, et une ressemblance de 0 à 1.
        """
        h_img, l_img = image.shape[:2]
        mx = int(zone_approx["largeur"] * marge)
        my = int(zone_approx["hauteur"] * marge)
        x0, y0 = max(0, zone_approx["x"] - mx), max(0, zone_approx["y"] - my)
        x1 = min(l_img, zone_approx["x"] + zone_approx["largeur"] + mx)
        y1 = min(h_img, zone_approx["y"] + zone_approx["hauteur"] + my)
        masque = masque_carte(image[y0:y1, x0:x1])

        meilleur = (-1.0, 0, 0, 1.0)  # (score, x, y, echelle)
        for echelle in echelles:
            modele = self.modele if echelle == 1.0 else cv2.resize(
                self.modele, None, fx=echelle, fy=echelle)
            if modele.shape[0] > masque.shape[0] or modele.shape[1] > masque.shape[1]:
                continue
            resultat = cv2.matchTemplate(masque, modele, cv2.TM_CCOEFF_NORMED)
            _, score, _, (x, y) = cv2.minMaxLoc(resultat)
            if score > meilleur[0]:
                meilleur = (score, x, y, echelle)

        score, x, y, echelle = meilleur
        zone = dict(self.zone_reference)
        zone.update({
            "x": x0 + x - round(self.decalage[0] * echelle),
            "y": y0 + y - round(self.decalage[1] * echelle),
            "largeur": round(self.zone_reference["largeur"] * echelle),
            "hauteur": round(self.zone_reference["hauteur"] * echelle),
            "resolution": [l_img, h_img],
        })
        return zone, float(score)
