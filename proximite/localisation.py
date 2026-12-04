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
PAS_GROSSIER = 5.0  # degrés : premier passage de la recherche de rotation complète
PAS_FIN = 0.25  # degrés : précision finale de l'angle
PART_GRIS_MIN = 0.5  # une position doit contenir au moins la moitié du gris du modèle
ETENDUE_SUIVI = 6.0  # degrés : de combien la minimap peut tourner entre deux captures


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
                  echelles=ECHELLES_TEST, angles=None):
        """Cherche la carte autour de `zone_approx`.

        marge : jusqu'où chercher, en fraction de la taille de la minimap (0.3 = 30 %).
        angles : rotations à essayer, en degrés (par défaut : l'angle de `zone_approx`,
                 0 s'il n'en a pas). Voir aussi `suivre_rotation` et `chercher_rotation`.
        Renvoie (zone, score) : la zone qui suit la carte, et une ressemblance de 0 à 1.
        La zone contient "angle" : de combien tourner l'écran pour remettre la carte droite.
        """
        if angles is None:
            angles = (float(zone_approx.get("angle", 0.0)),)
        h_img, l_img = image.shape[:2]
        mx = int(zone_approx["largeur"] * marge)
        my = int(zone_approx["hauteur"] * marge)
        x0, y0 = max(0, zone_approx["x"] - mx), max(0, zone_approx["y"] - my)
        x1 = min(l_img, zone_approx["x"] + zone_approx["largeur"] + mx)
        y1 = min(h_img, zone_approx["y"] + zone_approx["hauteur"] + my)
        masque = masque_carte(image[y0:y1, x0:x1])
        h_m, l_m = masque.shape[:2]
        centre_masque = (l_m / 2, h_m / 2)

        # Les modèles redimensionnés ne dépendent pas de l'angle : on les prépare une fois
        modeles = []
        for echelle in echelles:
            modele = self.modele if echelle == 1.0 else cv2.resize(
                self.modele, None, fx=echelle, fy=echelle)
            if modele.shape[0] <= h_m and modele.shape[1] <= l_m:
                modeles.append((echelle, modele))

        # (score, x, y, echelle, angle, matrice de rotation, taille du modèle utilisé)
        meilleur = (-1.0, 0, 0, 1.0, 0.0, cv2.getRotationMatrix2D(centre_masque, 0.0, 1.0),
                    self.modele.shape)
        for angle in angles:
            # On tourne l'image (pas le modèle) pour remettre la carte dans le sens de la référence
            rotation = cv2.getRotationMatrix2D(centre_masque, float(angle), 1.0)
            tourne = masque if angle == 0 else cv2.warpAffine(masque, rotation, (l_m, h_m))
            for echelle, modele in modeles:
                resultat = comparer(tourne, modele)
                _, score, _, (x, y) = cv2.minMaxLoc(resultat)
                if score > meilleur[0]:
                    meilleur = (score, x, y, echelle, float(angle), rotation, modele.shape)

        score, x, y, echelle, angle, rotation, (h_trouve, l_trouve) = meilleur
        # Centre du modèle trouvé (dans l'image tournée), ramené dans l'image d'origine
        h_mod, l_mod = self.modele.shape[:2]
        inverse = cv2.invertAffineTransform(rotation)
        centre_modele = inverse @ np.array([x + l_trouve / 2, y + h_trouve / 2, 1.0])
        # Vecteur "centre du modèle -> centre de la zone", mesuré sur la référence, puis tourné
        vecteur = np.array([
            self.zone_reference["largeur"] / 2 - (self.decalage[0] + l_mod / 2),
            self.zone_reference["hauteur"] / 2 - (self.decalage[1] + h_mod / 2),
        ]) * echelle
        cx, cy = centre_modele + inverse[:, :2] @ vecteur
        largeur = round(self.zone_reference["largeur"] * echelle)
        hauteur = round(self.zone_reference["hauteur"] * echelle)
        zone = dict(self.zone_reference)
        zone.update({
            "x": round(x0 + cx - largeur / 2),
            "y": round(y0 + cy - hauteur / 2),
            "largeur": largeur,
            "hauteur": hauteur,
            "resolution": [l_img, h_img],
            "angle": normaliser_angle(angle),
        })
        return zone, float(score)

    def chercher_rotation(self, image: np.ndarray, zone_approx: dict, marge: float = 0.3,
                          echelles=ECHELLE_DIRECT):
        """Retrouve la carte quel que soit son angle (minimap qui tourne avec le joueur).

        Lent (quelques centaines de ms) : à utiliser au démarrage ou quand on a perdu la carte.
        D'abord tous les 5 degrés, puis on affine autour du meilleur angle.
        """
        # Passe grossière : une échelle sur trois suffit pour trouver l'angle approximatif
        echelles = tuple(echelles)
        grossieres = echelles[len(echelles) % 3 // 2::3] or echelles
        zone, score = self.localiser(image, zone_approx, marge, grossieres,
                                     angles=np.arange(0.0, 360.0, PAS_GROSSIER))
        # Puis toutes les échelles, mais seulement autour de cet angle
        zone, score = self.localiser(image, zone, marge, echelles,
                                     angles=angles_autour(zone["angle"], PAS_GROSSIER, PAS_GROSSIER / 2))
        return self._affiner(image, zone, marge, echelles, PAS_GROSSIER / 2, (zone, score))

    def suivre_rotation(self, image: np.ndarray, zone_precedente: dict, marge: float = 0.15,
                        echelles=ECHELLE_DIRECT, etendue: float = ETENDUE_SUIVI):
        """Retrouve la carte en supposant qu'elle a peu tourné depuis la capture précédente.

        Rapide : on n'essaie que les angles proches. Si la ressemblance est trop faible,
        on relance une recherche complète (chercher_rotation).
        """
        angle = float(zone_precedente.get("angle", 0.0))
        zone, score = self.localiser(image, zone_precedente, marge, echelles,
                                     angles=angles_autour(angle, etendue, 1.0))
        zone, score = self._affiner(image, zone, marge, echelles, 1.0, (zone, score))
        if score < SCORE_MINIMUM:
            return self.chercher_rotation(image, zone_precedente, max(marge, 0.3), echelles)
        return zone, score

    def _affiner(self, image, zone, marge, echelles, pas_precedent, meilleur):
        """Affine l'angle de `zone` avec des pas de plus en plus fins."""
        pas = pas_precedent / 2
        while pas >= PAS_FIN:
            candidat = self.localiser(image, zone, marge, echelles,
                                      angles=angles_autour(zone["angle"], pas_precedent, pas))
            if candidat[1] >= meilleur[1]:
                meilleur = candidat
            zone = meilleur[0]
            pas_precedent, pas = pas, pas / 2
        return meilleur


def comparer(masque: np.ndarray, modele: np.ndarray) -> np.ndarray:
    """Ressemblance du modèle à chaque position du masque (de -1 à 1).

    TM_CCOEFF_NORMED divise par la variation de l'image sous le modèle : sur une zone
    uniforme (vide, ou le noir ajouté par une rotation) ça donne des scores absurdes,
    parfois 1.0. On écarte donc les positions où il y a trop peu de "gris de carte".
    """
    resultat = cv2.matchTemplate(masque, modele, cv2.TM_CCOEFF_NORMED)
    h, l = modele.shape[:2]
    integrale = cv2.integral(masque.astype(np.float32), sdepth=cv2.CV_64F)
    sommes = (integrale[h:, l:] - integrale[:-h, l:] - integrale[h:, :-l] + integrale[:-h, :-l])
    invalide = (sommes < PART_GRIS_MIN * float(modele.sum())) | ~np.isfinite(resultat)
    resultat[invalide] = -1.0
    return resultat


def normaliser_angle(angle: float) -> float:
    """Ramène un angle entre -180 et 180 degrés."""
    return float((angle + 180.0) % 360.0 - 180.0)


def angles_autour(centre: float, etendue: float, pas: float):
    """Angles de centre-etendue à centre+etendue (inclus), tous les `pas` degrés."""
    nombre = int(round(etendue / pas))
    return [centre + k * pas for k in range(-nombre, nombre + 1)]
