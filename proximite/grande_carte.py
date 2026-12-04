"""Repérer les joueurs sur la GRANDE carte (touche M) au lieu de la minimap.

La grande carte est différente de la minimap :
  - elle ne bouge pas et ne tourne pas : pas besoin de la rechercher à chaque capture ;
  - elle est pleine de traits colorés fixes (portes rouges, barrières turquoise) et le jeu se
    voit à travers ses trous : la méthode « ce qui cache le sol » se trompe beaucoup ;
  - les cônes de vision des joueurs colorent de grandes zones du sol.

Ici on cherche donc des CERCLES de la taille d'une icône (transformée de Hough), puis on
garde ceux qui ressemblent à une icône de joueur :
  - leur contour contient de la couleur d'équipe vive ;
  - ce contour n'est PAS blanc : les cercles du décor (Mid Pillar, cercle du site B...) ont un
    anneau blanc, et le jeu peut se voir à travers (donc de la couleur dedans) ;
  - il y a un portrait contrasté dedans (un bord de cône de vision est un aplat).

Les joueurs morts sont marqués d'une croix (bleue ou rouge) : detecter_morts() les trouve.

Toutes les tailles sont relatives à la largeur de la carte : ça marche à toute résolution.
Réglé sur des captures en mode joueur (Breeze, 1920x1200) ; à vérifier en mode observateur.
"""

import cv2
import numpy as np

from proximite.detection import Detection

# Rayon d'une icône, en fraction de la largeur de la carte (~11 px pour 665 px)
RAYON_MIN = 0.012
RAYON_MAX = 0.020
SEUIL_CERCLE = 1.8         # exigence de Hough, par pixel de rayon (plus bas = plus de cercles)
CONTRASTE = 80             # seuil des contours pour Hough
# Contour coloré : pixels vifs autour du cercle (anneau + pointe de direction)
SATURATION_VIVE = 90
LUMINOSITE_VIVE = 120
PART_VIVE_MIN = 0.04       # au moins 4 % du contour en couleur vive (décor : 0 %)
BLANC_MAX = 0.24           # anneau blanc = décor (mesuré : décor 31 à 55 %, icônes 16 % au plus)
TEXTURE_MIN = 25.0         # dedans, un portrait (contrasté) et pas un aplat (cône de vision : ~10)
# Teintes OpenCV (0 à 180). Le jaune n'est pas une équipe : c'est l'anneau de TON icône
# (vue joueur) ou le spike. Il ne compte que s'il n'y a aucune couleur d'équipe.
COULEURS_GRANDE_CARTE = {
    "rouge": ((0, 9), (165, 180)),
    "cyan": ((70, 110),),       # sur la grande carte, l'équipe « cyan » tire vers le turquoise
    "jaune": ((15, 35),),
}
PIXELS_EQUIPE_MIN = 3

# Croix des joueurs morts : bleue pour l'équipe cyan, rouge pour l'équipe rouge
TEINTES_CROIX = {"cyan": ((95, 125),), "rouge": ((0, 9), (165, 180))}
CROIX_TAILLE = (0.014, 0.035)   # largeur de la croix / largeur de la carte (~15 px pour 665 px)


def detecter_cercles(carte: np.ndarray, couleurs: dict | None = None) -> list[Detection]:
    """Icônes de joueurs vivants sur la grande carte (déjà découpée selon la calibration)."""
    couleurs = couleurs or COULEURS_GRANDE_CARTE
    hauteur, largeur = carte.shape[:2]
    r_min = max(4, round(RAYON_MIN * largeur))
    r_max = max(r_min + 1, round(RAYON_MAX * largeur))
    gris = cv2.GaussianBlur(cv2.cvtColor(carte, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    cercles = cv2.HoughCircles(gris, cv2.HOUGH_GRADIENT, dp=1, minDist=1.5 * r_min,
                               param1=CONTRASTE, param2=SEUIL_CERCLE * r_min,
                               minRadius=r_min, maxRadius=r_max)
    if cercles is None:
        return []
    hsv = cv2.cvtColor(carte, cv2.COLOR_BGR2HSV)
    detections = []
    for x, y, r in cercles[0]:
        teintes, part_vive = _contour_vif(hsv, x, y, r)
        if part_vive < PART_VIVE_MIN:
            continue  # cercle du décor
        if _anneau_blanc(hsv, x, y, r) > BLANC_MAX:
            continue  # cercle du décor (anneau blanc), avec le jeu visible à travers
        if _texture_interieure(gris, x, y, r) < TEXTURE_MIN:
            continue  # bord de cône de vision ou aplat coloré : pas de portrait dedans
        detections.append(Detection(
            x=float(x), y=float(y), nx=float(x) / largeur, ny=float(y) / hauteur,
            aire=round(np.pi * r * r), couleur=couleur_equipe(teintes, couleurs),
            indices="cercle"))
    return detections


def couleur_equipe(teintes: np.ndarray, couleurs: dict = COULEURS_GRANDE_CARTE) -> str:
    """La couleur d'équipe la plus présente. Le jaune (ton anneau, le spike) passe après."""
    comptes = {nom: sum(int(((teintes >= a) & (teintes <= b)).sum()) for a, b in plages)
               for nom, plages in couleurs.items()}
    equipes = {nom: n for nom, n in comptes.items() if nom != "jaune" and n >= PIXELS_EQUIPE_MIN}
    if equipes:
        return max(equipes, key=equipes.get)
    return "jaune" if comptes.get("jaune", 0) >= PIXELS_EQUIPE_MIN else "inconnue"


def detecter_morts(carte: np.ndarray) -> list[Detection]:
    """Croix des joueurs morts (bleue = équipe cyan, rouge = équipe rouge)."""
    hauteur, largeur = carte.shape[:2]
    hsv = cv2.cvtColor(carte, cv2.COLOR_BGR2HSV)
    vif = (hsv[..., 1] > 100) & (hsv[..., 2] > 100)
    t_min, t_max = (round(f * largeur) for f in CROIX_TAILLE)
    morts = []
    for equipe, plages in TEINTES_CROIX.items():
        dans = np.zeros(vif.shape, bool)
        for a, b in plages:
            dans |= (hsv[..., 0] >= a) & (hsv[..., 0] <= b)
        masque = (vif & dans).astype(np.uint8)
        n, _, stats, _ = cv2.connectedComponentsWithStats(masque, connectivity=8)
        for i in range(1, n):
            x0, y0, w, h, aire = stats[i]
            if not (t_min <= w <= t_max and t_min <= h <= t_max and 0.7 <= w / h <= 1.4):
                continue
            if _forme_de_croix(masque[y0:y0 + h, x0:x0 + w], aire):
                cx, cy = x0 + w / 2, y0 + h / 2
                morts.append(Detection(x=cx, y=cy, nx=cx / largeur, ny=cy / hauteur,
                                       aire=int(aire), couleur=equipe, indices="mort"))
    return morts


def _forme_de_croix(m: np.ndarray, aire: int) -> bool:
    """Un X : centre plein, quatre coins pleins, milieux des bords vides."""
    h, w = m.shape
    if not 0.30 <= aire / (w * h) <= 0.75:
        return False
    k = max(2, min(w, h) // 5)          # taille des petites fenêtres testées

    def rempli(cy, cx):
        y0, x0 = max(0, cy - k // 2), max(0, cx - k // 2)
        return m[y0:y0 + k, x0:x0 + k].mean()

    centre = rempli(h // 2, w // 2)
    coins = [rempli(k // 2, k // 2), rempli(k // 2, w - 1 - k // 2),
             rempli(h - 1 - k // 2, k // 2), rempli(h - 1 - k // 2, w - 1 - k // 2)]
    bords = [rempli(k // 2, w // 2), rempli(h - 1 - k // 2, w // 2),
             rempli(h // 2, k // 2), rempli(h // 2, w - 1 - k // 2)]
    return centre > 0.6 and min(coins) > 0.25 and max(bords) < 0.35


def _anneau_blanc(hsv: np.ndarray, x: float, y: float, r: float) -> float:
    """Part de pixels blancs (peu saturés, lumineux) sur l'anneau du cercle."""
    marge = int(r + 4)
    x0, y0 = max(0, int(x) - marge), max(0, int(y) - marge)
    morceau = hsv[y0:int(y) + marge + 1, x0:int(x) + marge + 1]
    yy, xx = np.ogrid[:morceau.shape[0], :morceau.shape[1]]
    distance = np.hypot(xx + x0 - x, yy + y0 - y)
    anneau = (distance >= r - 1) & (distance <= r + 2)
    if not anneau.any():
        return 0.0
    s, v = morceau[..., 1][anneau], morceau[..., 2][anneau]
    return float(((s < 50) & (v > 190)).mean())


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
