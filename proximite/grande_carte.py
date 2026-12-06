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
Réglé sur 8 vraies captures en mode observateur (Breeze, 1920x1200).
"""

import cv2
import numpy as np

from proximite.detection import Detection, ModeleSol, masque_gris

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
SOL_MIN = 0.05             # un joueur est sur le sol gris de la carte (hors carte : ~0 %, joueurs : 8 % et plus)
# Dans un cône de vision (ou sur le spawn), le sol n'est plus gris mais teinté, clair :
# turquoise mesuré teinte 83, saturation 55 à 95, luminosité 185 à 250 ; rouge : teinte 0,
# saturation 100, luminosité 195. Il compte aussi comme sol. (Un mur orangé du jeu vu à
# travers la carte : teinte 5, saturation 147, luminosité 155 : refusé.)
TEINTES_CONE = ((75, 95), (0, 3), (170, 180))   # cône turquoise, cône rouge
CONE_SATURATION = (30, 125)
CONE_LUMINOSITE_MIN = 170
# Teintes OpenCV (0 à 180). Le jaune n'est pas une équipe : c'est l'anneau du joueur
# que l'observateur suit, ou le spike. Il ne compte que s'il n'y a aucune couleur d'équipe.
COULEURS_GRANDE_CARTE = {
    "rouge": ((0, 9), (165, 180)),
    "cyan": ((70, 110),),       # sur la grande carte, l'équipe « cyan » tire vers le turquoise
    "jaune": ((15, 35),),
}
PIXELS_EQUIPE_MIN = 3

# Direction du regard : chaque icône a une pointe claire, de la couleur de l'équipe, qui sort
# du cercle du côté où le joueur regarde (le cône de vision, plus pâle, part de là aussi).
# On cherche ces pixels juste autour du cercle, et on fait la moyenne de leurs directions.
TEINTES_POINTE = {"rouge": ((0, 12), (160, 180)), "cyan": ((35, 110),)}   # cyan : pointe jaune-turquoise
POINTE_SATURATION = 30
POINTE_LUMINOSITE = 150    # la pointe est claire ; le sol de la carte est gris moyen (~120)
POINTE_PIXELS_MIN = 4
POINTE_CONCENTRATION = 0.7  # 1 = tous les pixels du même côté ; plus bas = pas une pointe nette
POINTE_CONCENTRATION_VOISIN = 0.85   # plus exigeant quand une autre icône est collée

# Icône du spike (triangle jaune) : elle cache une partie du cercle de celui qui le porte.
# Autour d'elle, on cherche un cercle avec une exigence plus faible.
SEUIL_PRES_DU_SPIKE = 1.0
SPIKE_TAILLE = (0.012, 0.035)   # largeur de l'icône / largeur de la carte
PORTRAIT_VISIBLE_MIN = 0.35     # moins d'un tiers du portrait visible (spike dessus) : on ne juge pas

# Zone de la carte apprise sur les captures (voir zone_carte). Tailles en fraction de largeur.
ZONE_CAPTURES_MIN = 20      # avant ça, on ne filtre pas
ZONE_SEUIL = 0.5            # pixel gris dans au moins la moitié des captures = sol de la carte
ZONE_FERMETURE = 0.042      # bouche les murs, labels et icônes (~31 px pour 730 px)
ZONE_MARGE = 0.034          # élargit la zone (~25 px) : un joueur au bord reste dedans
ZONE_MORCEAU_MIN = 0.01     # morceaux de moins de 1 % de l'image : du bruit

# Croix des joueurs morts : bleue pour l'équipe cyan, rouge pour l'équipe rouge
TEINTES_CROIX = {"cyan": ((95, 125),), "rouge": ((0, 9), (165, 180))}
CROIX_TAILLE = (0.014, 0.035)   # largeur de la croix / largeur de la carte (~15 px pour 665 px)


def masque_cone(hsv: np.ndarray) -> np.ndarray:
    """Sol teinté par un cône de vision ou un spawn (turquoise ou rouge, clair)."""
    t, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    teinte = np.zeros(t.shape, bool)
    for bas, haut in TEINTES_CONE:
        teinte |= (t >= bas) & (t <= haut)
    return teinte & (s >= CONE_SATURATION[0]) & (s <= CONE_SATURATION[1]) & (v >= CONE_LUMINOSITE_MIN)


class SolGrandeCarte(ModeleSol):
    """Modèle de sol de la grande carte : le sol gris ET le sol teinté par les cônes de vision.

    Sinon un spawn où les joueurs restent longtemps (donc turquoise) sortirait de la carte.
    """

    def ajouter(self, minimap: np.ndarray) -> None:
        hsv = cv2.cvtColor(self._au_format(minimap), cv2.COLOR_BGR2HSV)
        self.compte += masque_gris(hsv) | masque_cone(hsv)
        self.nombre += 1


def zone_carte(modele, seuil: float = ZONE_SEUIL) -> np.ndarray | None:
    """Où est la carte elle-même (booléen), apprise sur les captures : None si pas encore assez vu.

    La grande carte est transparente : le jeu se voit autour et à travers (fleurs roses, arme,
    décor). Le sol gris de la carte, lui, est toujours au même endroit. On garde les pixels
    souvent gris (modèle de sol), on bouche les trous (murs, labels, icônes, cônes de vision),
    on remplit le contour de la carte et on l'élargit un peu : tout ce qui est dehors est
    forcément le jeu vu à travers, jamais un joueur.
    """
    if modele is None or modele.nombre < ZONE_CAPTURES_MIN:
        return None
    largeur = modele.compte.shape[1]
    noyau = lambda taille: cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (max(3, round(taille * largeur)) | 1,) * 2)
    z = ((modele.compte / modele.nombre) >= seuil).astype(np.uint8) * 255
    z = cv2.morphologyEx(z, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))   # pixels gris isolés du jeu
    z = cv2.morphologyEx(z, cv2.MORPH_CLOSE, noyau(ZONE_FERMETURE))      # murs et labels
    contours, _ = cv2.findContours(z, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    plein = np.zeros_like(z)
    for c in contours:
        if cv2.contourArea(c) > ZONE_MORCEAU_MIN * z.size:
            cv2.drawContours(plein, [c], -1, 255, -1)
    if not plein.any():
        return None   # rien de net (carte pas encore vue) : on ne filtre pas
    return cv2.dilate(plein, noyau(ZONE_MARGE)) > 0


def zone_depuis_reference(reference: np.ndarray, largeur: int, hauteur: int) -> np.ndarray | None:
    """Où est la carte, calculé sur l'image de référence (la grande carte ouverte, capturée à la
    calibration). Ne bouge jamais.

    Avant, la zone était apprise pendant la partie, sur TOUTES les captures : aussi quand la
    carte était fermée (on voit le jeu). Partie après partie, elle rétrécissait (14 % de la
    carte au lieu de 70 %) et les icônes hors de la zone étaient jetées : joueurs qui
    disparaissent, « pas d'icône à cet endroit ».
    """
    if reference is None or reference.size == 0:
        return None
    sol = SolGrandeCarte(largeur, hauteur)
    sol.ajouter(reference)
    sol.compte = sol.compte * ZONE_CAPTURES_MIN
    sol.nombre = ZONE_CAPTURES_MIN
    return zone_carte(sol)


def detecter_cercles(carte: np.ndarray, couleurs: dict | None = None,
                     zone: np.ndarray | None = None) -> list[Detection]:
    """Icônes de joueurs vivants sur la grande carte (déjà découpée selon la calibration).

    zone : où est la carte (voir zone_carte) ; les cercles en dehors sont ignorés.
    """
    couleurs = couleurs or COULEURS_GRANDE_CARTE
    hauteur, largeur = carte.shape[:2]
    r_min = max(4, round(RAYON_MIN * largeur))
    r_max = max(r_min + 1, round(RAYON_MAX * largeur))
    gris = cv2.GaussianBlur(cv2.cvtColor(carte, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    hsv = cv2.cvtColor(carte, cv2.COLOR_BGR2HSV)
    spike = masque_spike(hsv)   # le spike est dessiné sur le portrait de celui qui le porte

    detections = []
    for x, y, r in _cercles(gris, r_min, r_max, SEUIL_CERCLE):
        icone = _verifier(hsv, gris, x, y, r, couleurs, largeur, hauteur, spike)
        if icone:
            detections.append(icone)

    # Deuxième passage près de l'icône du spike : celui qui le porte est en partie caché
    for sx, sy in _icones_spike(hsv, largeur):
        marge = 3 * r_max
        x0, y0 = max(0, int(sx) - marge), max(0, int(sy) - marge)
        morceau = gris[y0:int(sy) + marge, x0:int(sx) + marge]
        trouves = []
        for x, y, r in _cercles(morceau, r_min, r_max, SEUIL_PRES_DU_SPIKE):
            x, y = x + x0, y + y0
            if any(np.hypot(x - d.x, y - d.y) < 2 * r_min for d in detections):
                continue  # déjà trouvé
            icone = _verifier(hsv, gris, x, y, r, couleurs, largeur, hauteur, spike)
            if icone and icone.couleur not in ("jaune", "inconnue"):
                trouves.append((np.hypot(x - sx, y - sy), icone))
        if trouves:
            detections.append(min(trouves, key=lambda t: t[0])[1])   # le plus proche du spike

    if zone is not None and zone.shape == (hauteur, largeur):
        detections = [d for d in detections
                      if zone[min(hauteur - 1, max(0, round(d.y))), min(largeur - 1, max(0, round(d.x)))]]

    # Direction du regard, une fois toutes les icônes connues (pour ignorer les voisines)
    cercles = [(d.x, d.y, np.sqrt(d.aire / np.pi)) for d in detections]
    for k, d in enumerate(detections):
        d.direction = direction_regard(hsv, *cercles[k], d.couleur, cercles[:k] + cercles[k + 1:])
    return detections


def _cercles(gris: np.ndarray, r_min: int, r_max: int, seuil: float):
    """Cercles de la taille d'une icône (transformée de Hough)."""
    if gris.shape[0] < 2 * r_min or gris.shape[1] < 2 * r_min:
        return []
    cercles = cv2.HoughCircles(gris, cv2.HOUGH_GRADIENT, dp=1, minDist=1.5 * r_min,
                               param1=CONTRASTE, param2=seuil * r_min,
                               minRadius=r_min, maxRadius=r_max)
    return [] if cercles is None else cercles[0]


def _verifier(hsv, gris, x, y, r, couleurs, largeur, hauteur, exclu=None) -> Detection | None:
    """Le cercle est-il une icône de joueur ? (sinon None)"""
    teintes, part_vive = _contour_vif(hsv, x, y, r)
    if part_vive < PART_VIVE_MIN:
        return None  # cercle du décor
    if _anneau_blanc(hsv, x, y, r) > BLANC_MAX:
        return None  # cercle du décor (anneau blanc), avec le jeu visible à travers
    if _texture_interieure(gris, x, y, r) < TEXTURE_MIN:
        return None  # bord de cône de vision ou aplat coloré : pas de portrait dedans
    if _sol_autour(hsv, x, y, r) < SOL_MIN:
        return None  # hors de la carte (le jeu vu à travers : mains, arme, décor)
    return Detection(x=float(x), y=float(y), nx=float(x) / largeur, ny=float(y) / hauteur,
                     aire=round(np.pi * r * r), couleur=couleur_equipe(teintes, couleurs), indices="cercle",
                     portrait=empreinte_portrait(hsv, x, y, r, exclu))


def empreinte_portrait(hsv: np.ndarray, x: float, y: float, r: float, exclu=None) -> np.ndarray | None:
    """Les couleurs du portrait de l'agent (dans le cercle), en petit histogramme normalisé.

    exclu : masque (0/1, taille de la carte) des pixels à ignorer : l'icône du spike, dessinée
    par-dessus le portrait de celui qui le porte (vu en vraie partie : la Clove qui portait le
    spike passait de 0,25 à 0,62 et n'était plus reconnue ; sans le spike, 0,25 à 0,31). None si
    le portrait est presque entièrement caché (on ne juge pas).

    Mesuré sur les captures : même agent d'une capture à l'autre, écart 0,21 à 0,47 ;
    agents différents, 0,66 à 0,84 (voir suivi.ecart_portraits).
    """
    rayon = r * 0.75   # sans le contour coloré
    x0, y0 = max(0, int(x - rayon)), max(0, int(y - rayon))
    morceau = hsv[y0:int(y + rayon) + 1, x0:int(x + rayon) + 1]
    yy, xx = np.mgrid[:morceau.shape[0], :morceau.shape[1]]
    masque = (np.hypot(xx + x0 - x, yy + y0 - y) < rayon).astype(np.uint8)
    if exclu is not None:
        visible = masque & (1 - exclu[y0:y0 + masque.shape[0], x0:x0 + masque.shape[1]])
        if visible.sum() < PORTRAIT_VISIBLE_MIN * masque.sum():
            return None
        masque = visible
    histo = cv2.calcHist([morceau], [0, 1, 2], masque, [12, 3, 3], [0, 180, 0, 256, 0, 256]).flatten()
    total = histo.sum()
    return histo / total if total else histo


def direction_regard(hsv: np.ndarray, x: float, y: float, r: float, couleur: str,
                     autres=()) -> float | None:
    """Où regarde le joueur (degrés, 0 = haut de la carte, sens horaire), ou None si pas sûr.

    autres : [(x, y, r)] des autres icônes : leurs pixels (et leur pointe) ne comptent pas.
    """
    plages = TEINTES_POINTE.get(couleur)
    if not plages:
        return None
    marge = int(r * 2)
    x0, y0 = max(0, int(x) - marge), max(0, int(y) - marge)
    morceau = hsv[y0:int(y) + marge + 1, x0:int(x) + marge + 1]
    yy, xx = np.mgrid[:morceau.shape[0], :morceau.shape[1]]
    dx, dy = xx + x0 - x, yy + y0 - y
    distance = np.hypot(dx, dy)
    teinte = morceau[..., 0]
    bonne_teinte = np.zeros(teinte.shape, bool)
    for bas, haut in plages:
        bonne_teinte |= (teinte >= bas) & (teinte <= haut)
    pointe = ((distance > r + 1.5) & (distance < r * 1.75) & bonne_teinte
              & (morceau[..., 1] > POINTE_SATURATION) & (morceau[..., 2] > POINTE_LUMINOSITE))
    exigence = POINTE_CONCENTRATION
    for ax, ay, ar in autres:
        ecart = np.hypot(ax - x, ay - y)
        if ecart > r * 1.75 + ar * 1.75:
            continue   # trop loin pour gêner
        # Ni l'autre icône, ni sa pointe (qui peut dépasser jusqu'à ~1,75 fois son rayon) ;
        # mais on garde ce qui est plus près de notre centre que du sien
        da = np.hypot(xx + x0 - ax, yy + y0 - ay)
        pointe &= ~((da < ar * 1.75) & (da < distance))
        exigence = POINTE_CONCENTRATION_VOISIN
    n = int(pointe.sum())
    if n < POINTE_PIXELS_MIN:
        return None   # pointe cachée (autre icône, spike) ou pas vue
    vx, vy = float((dx[pointe] / distance[pointe]).sum()), float((dy[pointe] / distance[pointe]).sum())
    if np.hypot(vx, vy) / n < exigence:
        return None   # pixels de tous les côtés : pas une pointe
    return float(np.degrees(np.arctan2(vx, -vy)) % 360)


def masque_spike(hsv: np.ndarray) -> np.ndarray:
    """Pixels des icônes du spike (le losange jaune ET le dessin sombre dedans), en 0/1."""
    jaune = ((hsv[..., 0] >= 18) & (hsv[..., 0] <= 35) & (hsv[..., 1] > 120)
             & (hsv[..., 2] > 150)).astype(np.uint8)
    t_min, t_max = (round(f * hsv.shape[1]) for f in SPIKE_TAILLE)
    n, etiquettes, stats, _ = cv2.connectedComponentsWithStats(jaune, connectivity=8)
    masque = np.zeros_like(jaune)
    for i in range(1, n):
        if t_min <= stats[i][2] <= t_max and t_min <= stats[i][3] <= t_max:
            cv2.fillConvexPoly(masque, cv2.convexHull(cv2.findNonZero((etiquettes == i).astype(np.uint8))), 1)
    return cv2.dilate(masque, np.ones((3, 3), np.uint8))


def _icones_spike(hsv: np.ndarray, largeur: int) -> list[tuple[float, float]]:
    """Centres des icônes jaunes de la taille du spike."""
    jaune = ((hsv[..., 0] >= 18) & (hsv[..., 0] <= 35) & (hsv[..., 1] > 120)
             & (hsv[..., 2] > 150)).astype(np.uint8)
    t_min, t_max = (round(f * largeur) for f in SPIKE_TAILLE)
    n, _, stats, centres = cv2.connectedComponentsWithStats(jaune, connectivity=8)
    return [tuple(centres[i]) for i in range(1, n)
            if t_min <= stats[i][2] <= t_max and t_min <= stats[i][3] <= t_max]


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


def _sol_autour(hsv: np.ndarray, x: float, y: float, r: float) -> float:
    """Part de sol de la carte (gris, ou teinté par un cône de vision) juste autour de l'icône
    (anneau de r+3 à r+9)."""
    marge = int(r + 10)
    x0, y0 = max(0, int(x) - marge), max(0, int(y) - marge)
    morceau = hsv[y0:int(y) + marge + 1, x0:int(x) + marge + 1]
    yy, xx = np.ogrid[:morceau.shape[0], :morceau.shape[1]]
    distance = np.hypot(xx + x0 - x, yy + y0 - y)
    autour = (distance >= r + 3) & (distance <= r + 9)
    if not autour.any():
        return 0.0
    s, v = morceau[..., 1][autour], morceau[..., 2][autour]
    gris = (s < 35) & (v > 95) & (v < 150)
    return float((gris | masque_cone(morceau)[autour]).mean())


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
