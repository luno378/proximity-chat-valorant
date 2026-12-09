"""Prototype : retrouver SA position quand la minimap est « centrée sur le joueur ».

Avec l'option Valorant « Garder le joueur au centre », la minimap ne montre qu'un morceau
de la carte, autour du joueur. Son icône est toujours au milieu. Pour savoir où il est,
on cherche où ce morceau se place sur une image de référence de toute la carte
(recalage : position, et si besoin rotation).

Comment :
  1. On transforme chaque image en « sol signé » : +1 là où c'est du sol de carte (gris
     neutre, ou teinté par un cône de vision), -1 ailleurs (murs, vide, décor).
  2. La référence vient de la grande carte (touche M) : la fréquence du sol sur beaucoup
     d'images, ce qui efface le décor 3D vu par transparence. 2*fréquence-1 donne aussi
     +1 / -1, et environ 0 là où on ne sait pas (noms des lieux, sites A/B colorés).
  3. Le morceau de minimap est découpé en disque (une rotation ne change pas sa forme), on
     ignore le centre (notre propre icône), puis on fait glisser ce disque sur la
     référence : la meilleure superposition donne la position du joueur.
  4. « marge » = écart entre la meilleure place et la 2e meilleure place ailleurs.
     Une petite marge veut dire « deux endroits de la carte se ressemblent » : on ne
     fait alors pas confiance au résultat.

Les échelles : `echelle` = pixels de minimap par pixel de la référence (réglé une fois).
"""

import cv2
import numpy as np

from proximite.detection import masque_gris
from proximite.grande_carte import masque_cone


def sol_signe(image_bgr: np.ndarray) -> np.ndarray:
    """+1 sur le sol de la carte, -1 ailleurs."""
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    sol = masque_gris(hsv) | masque_cone(hsv)
    return np.where(sol, 1.0, -1.0).astype(np.float32)


def frequence_sol(images, gabarit=None, part_min: float = 0.6) -> np.ndarray:
    """Fréquence du sol (0 à 1) sur des images de la grande carte, toutes au même cadrage.

    gabarit : masque booléen du sol attendu ; les images qui n'en recouvrent pas au moins
    `part_min` (menus, écran de chargement) sont ignorées.
    """
    somme, nombre = None, 0
    for image in images:
        sol = sol_signe(image) > 0
        if gabarit is not None and (sol & gabarit).sum() < part_min * gabarit.sum():
            continue
        somme = sol.astype(np.float64) if somme is None else somme + sol
        nombre += 1
    if not nombre:
        raise ValueError("Aucune image utilisable pour la référence.")
    return (somme / nombre).astype(np.float32)


class Recaleur:
    """Place un disque de minimap (centré sur le joueur) sur la carte de référence."""

    def __init__(self, frequence: np.ndarray, echelle: float, cote: int, rayon_icone: float = 0.09):
        """frequence : fréquence du sol de la référence (0 à 1).
        echelle : pixels de minimap par pixel de référence.
        cote : taille (pixels) du morceau de minimap analysé (carré, on garde le disque).
        rayon_icone : part du côté ignorée au centre (notre icône).
        """
        self.echelle = echelle
        self.cote = cote
        reference = np.clip(2.0 * frequence - 1.0, -1.0, 1.0)
        petite = cv2.resize(reference, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)
        self.pad = cote // 2 + 2
        # Hors de la carte : « pas du sol » (-1), pour accepter un joueur au bord
        self.ref = cv2.copyMakeBorder(petite, self.pad, self.pad, self.pad, self.pad,
                                      cv2.BORDER_CONSTANT, value=-1.0)
        yy, xx = np.mgrid[0:cote, 0:cote]
        r = np.hypot(xx - (cote - 1) / 2, yy - (cote - 1) / 2)
        self.poids = ((r <= cote / 2 - 1) & (r >= rayon_icone * cote)).astype(np.float32)

    def recaler(self, fenetre_signee: np.ndarray, angles=(0.0,), autour=None, rayon=None) -> dict:
        """fenetre_signee : morceau de minimap (cote x cote) passé par sol_signe, centré sur le joueur.
        angles : rotations à essayer (degrés). (0,) si la minimap est en orientation fixe.
        autour, rayon : position précédente et rayon de recherche, en pixels de référence
                        (suivi : on ne cherche que près de l'endroit précédent).
        Renvoie {"x", "y" (pixels de référence), "angle", "score", "marge"}.
        """
        c = self.cote
        base = fenetre_signee * self.poids
        x0 = y0 = 0
        ref = self.ref
        if autour is not None:
            # Rectangle de recherche dans la référence agrandie (coordonnées du coin du modèle)
            cx, cy = autour[0] * self.echelle, autour[1] * self.echelle
            r = rayon * self.echelle
            x0 = int(max(0, cx - r)); y0 = int(max(0, cy - r))
            x1 = int(min(ref.shape[1] - c, cx + r)); y1 = int(min(ref.shape[0] - c, cy + r))
            ref = ref[y0:y1 + c, x0:x1 + c]
        meilleurs = []   # (score, x, y, angle)
        for angle in angles:
            if angle:
                rotation = cv2.getRotationMatrix2D(((c - 1) / 2, (c - 1) / 2), float(angle), 1.0)
                modele = cv2.warpAffine(base, rotation, (c, c), flags=cv2.INTER_LINEAR,
                                        borderValue=0.0)
            else:
                modele = base
            norme = float(np.abs(modele).sum()) or 1.0
            res = cv2.matchTemplate(ref, modele, cv2.TM_CCORR) / norme
            _, s1, _, (x, y) = cv2.minMaxLoc(res)
            meilleurs.append((s1, x, y, float(angle), res))
        meilleurs.sort(key=lambda m: -m[0])
        score, x, y, angle, res = meilleurs[0]
        # 2e meilleure place, loin de la 1re (plus d'un quart du disque), tous angles confondus
        exclusion = c / 4
        second = -1.0
        for s, xa, ya, _, r_a in meilleurs[:8]:
            copie = r_a.copy()
            cv2.circle(copie, (x, y), int(exclusion), -2.0, -1)
            second = max(second, float(copie.max()))
        centre_x = (x0 + x + (c - 1) / 2 - self.pad) / self.echelle
        centre_y = (y0 + y + (c - 1) / 2 - self.pad) / self.echelle
        return {"x": centre_x, "y": centre_y, "angle": angle, "score": float(score),
                "marge": float(score - second)}


def decouper_disque(image_signee: np.ndarray, cx: float, cy: float, cote: int) -> np.ndarray:
    """Carré cote x cote centré sur (cx, cy) ; ce qui dépasse de l'image vaut 0 (inconnu)."""
    sortie = np.zeros((cote, cote), np.float32)
    x0 = int(round(cx - (cote - 1) / 2)); y0 = int(round(cy - (cote - 1) / 2))
    h, l = image_signee.shape[:2]
    gx0, gy0 = max(0, x0), max(0, y0)
    gx1, gy1 = min(l, x0 + cote), min(h, y0 + cote)
    if gx1 > gx0 and gy1 > gy0:
        sortie[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0] = image_signee[gy0:gy1, gx0:gx1]
    return sortie


def angles_complets(pas: float = 5.0):
    return tuple(np.arange(0.0, 360.0, pas))
