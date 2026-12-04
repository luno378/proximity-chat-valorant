"""Repérer les joueurs sur la GRANDE carte (touche M) au lieu de la minimap.

La grande carte est différente de la minimap :
  - elle ne bouge pas et ne tourne pas : pas besoin de la rechercher à chaque capture ;
  - elle est pleine de traits colorés fixes (portes rouges, barrières turquoise) et le jeu se
    voit à travers ses trous : la méthode « ce qui cache le sol » se trompe beaucoup ;
  - les cônes de vision des joueurs colorent de grandes zones du sol.

Ici on cherche donc des CERCLES de la taille d'une icône (transformée de Hough), puis on
garde ceux dont le contour contient de la couleur d'équipe vive. Les cercles du décor
(cercle de pose du spike, piliers...) ont un contour gris ou blanc : ils sont écartés.

Toutes les tailles sont relatives à la largeur de la carte : ça marche à toute résolution.
Réglé sur des captures en mode joueur (Ascent, 1920x1200) ; à vérifier en mode observateur.
"""

import cv2
import numpy as np

from proximite.detection import Detection, _couleur_dominante

# Rayon d'une icône, en fraction de la largeur de la carte (~11 px pour 665 px)
RAYON_MIN = 0.012
RAYON_MAX = 0.020
SEUIL_CERCLE = 18          # exigence de la transformée de Hough (plus bas = plus de cercles)
CONTRASTE = 80             # seuil des contours pour Hough
# Contour coloré : pixels vifs autour du cercle (anneau + pointe de direction)
SATURATION_VIVE = 90
LUMINOSITE_VIVE = 120
PART_VIVE_MIN = 0.04       # au moins 4 % du contour en couleur vive (décor : 0 %)
TEXTURE_MIN = 25.0         # dedans, un portrait (contrasté) et pas un aplat (cône de vision : ~10)
COULEURS_GRANDE_CARTE = {
    "rouge": ((0, 12), (168, 180)),
    "cyan": ((70, 110),),       # sur la grande carte, l'équipe « cyan » tire vers le turquoise
    "jaune": ((18, 35),),
}


def detecter_cercles(carte: np.ndarray, couleurs: dict | None = None) -> list[Detection]:
    """Icônes de joueurs sur la grande carte (déjà découpée selon la calibration)."""
    couleurs = couleurs or COULEURS_GRANDE_CARTE
    hauteur, largeur = carte.shape[:2]
    r_min = max(4, round(RAYON_MIN * largeur))
    r_max = max(r_min + 1, round(RAYON_MAX * largeur))
    gris = cv2.GaussianBlur(cv2.cvtColor(carte, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    cercles = cv2.HoughCircles(gris, cv2.HOUGH_GRADIENT, dp=1, minDist=1.5 * r_min,
                               param1=CONTRASTE, param2=SEUIL_CERCLE,
                               minRadius=r_min, maxRadius=r_max)
    if cercles is None:
        return []
    hsv = cv2.cvtColor(carte, cv2.COLOR_BGR2HSV)
    detections = []
    for x, y, r in cercles[0]:
        teintes, part_vive = _contour_vif(hsv, x, y, r)
        if part_vive < PART_VIVE_MIN:
            continue  # cercle du décor
        if _texture_interieure(gris, x, y, r) < TEXTURE_MIN:
            continue  # bord de cône de vision ou aplat coloré : pas de portrait dedans
        detections.append(Detection(
            x=float(x), y=float(y), nx=float(x) / largeur, ny=float(y) / hauteur,
            aire=round(np.pi * r * r), couleur=_couleur_dominante(teintes, couleurs),
            indices="cercle"))
    return detections


def _texture_interieure(gris: np.ndarray, x: float, y: float, r: float) -> float:
    """Écart-type de la luminosité à l'intérieur du cercle (un portrait d'agent est contrasté)."""
    marge = int(r)
    x0, y0 = max(0, int(x) - marge), max(0, int(y) - marge)
    morceau = gris[y0:int(y) + marge + 1, x0:int(x) + marge + 1].astype(np.float32)
    yy, xx = np.ogrid[:morceau.shape[0], :morceau.shape[1]]
    dedans = np.hypot(xx + x0 - x, yy + y0 - y) < max(2.0, r - 3)
    return float(morceau[dedans].std()) if dedans.any() else 0.0


def _contour_vif(hsv: np.ndarray, x: float, y: float, r: float):
    """(teintes des pixels vifs du contour, part de pixels vifs dans le contour)."""
    marge = int(r + 6)
    x0, y0 = max(0, int(x) - marge), max(0, int(y) - marge)
    morceau = hsv[y0:int(y) + marge + 1, x0:int(x) + marge + 1]
    yy, xx = np.ogrid[:morceau.shape[0], :morceau.shape[1]]
    distance = np.hypot(xx + x0 - x, yy + y0 - y)
    contour = (distance >= r - 2.5) & (distance <= r + 1.5)
    if not contour.any():
        return np.array([], np.uint8), 0.0
    t, s, v = morceau[..., 0][contour], morceau[..., 1][contour], morceau[..., 2][contour]
    vif = (s > SATURATION_VIVE) & (v > LUMINOSITE_VIVE)
    return t[vif], float(vif.mean())
