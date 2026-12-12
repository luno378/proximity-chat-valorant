"""Lire SA position sur SA minimap (réglage : rotation fixe, joueur non centré, carte entière).

La carte ne bouge pas dans la minimap ; c'est l'icône du joueur (anneau jaune) qui bouge.
1. Calage : on retrouve où est la carte dans la minimap (échelle, décalage) en recalant le sol
   gris de plusieurs captures sur la référence de la carte. Fait une fois, revérifié souvent.
2. À chaque capture : on cherche l'anneau jaune sur le sol de la carte, on en déduit la position.

Tout se passe dans une image « normalisée » : le coin de l'écran remis à l'échelle d'un jeu en
1080 pixels de haut (l'interface de Valorant grandit avec la hauteur de l'image).
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from logiciel.recalage import sol_signe

HAUTEUR_JEU = 1080            # hauteur de référence de l'image du jeu (voir plus haut)
RAYONS = (6, 7, 8, 9, 10, 11, 12)   # rayons possibles de l'anneau de l'icône (px, image normalisée)
SCORE_ICONE = 0.30            # part minimale de l'anneau couverte de jaune
SCORE_CALAGE = 0.70           # ressemblance qui suffit, seule, pour accepter un calage
SCORE_CALAGE_MIN = 0.55       # ... ou au moins ça, si la carte est nettement devant toutes les autres :
MARGE_CALAGE = 0.08           #     (décor très chargé derrière la minimap transparente : vu 0,64 sur Breeze)
SCORE_VISIBLE = 0.55          # en dessous : la minimap n'est pas affichée (menu, carte M, alt-tab...)
MARGE_SOL = 11                # px : le centre de l'icône peut déborder du sol (joueur qui longe un mur :
                              #      mesuré jusqu'à 8 px sur de vraies captures)
# Le jeu n'affiche pas toujours la minimap dans le sens de l'image de référence : selon la carte, elle
# peut être tournée d'un quart de tour, et l'option « orientation selon le camp » la retourne en
# défense. Chaque carte est donc essayée dans les 4 sens ; les positions sont toujours rendues dans
# le sens de la référence, pour que deux joueurs qui la voient différemment parlent du même endroit.
QUARTS = (0, 1, 2, 3)         # quarts de tour essayés (np.rot90, sens inverse des aiguilles)
GROSSIER = 0.35               # 1re passe de calage sur des images réduites (13 cartes × 4 sens)


# --- l'icône du joueur ------------------------------------------------------------------------

def masque_jaune(image_bgr) -> np.ndarray:
    """Jaune de l'anneau du joueur (teinte 18-34, saturation ≥ 44, valeur ≥ 175, mesurées),
    jaune vif du repère « porte le spike » compris (il recouvre parfois le bas de l'anneau)."""
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h >= 16) & (h <= 36) & (s >= 35) & (v >= 165)).astype(np.float32)


def masque_cyan(image_bgr) -> np.ndarray:
    """Cyan des icônes des coéquipiers (teinte ≈ 83, saturation ≈ 155, mesurées). Sert quand un
    coéquipier se tient sur nous : son icône est dessinée par-dessus la nôtre et cache notre anneau."""
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h >= 76) & (h <= 94) & (s >= 110) & (v >= 160)).astype(np.float32)


@lru_cache(maxsize=None)
def gabarit_anneau(r: float, epaisseur: float = 1.6) -> np.ndarray:
    """Gabarit signé : anneau jaune (+), mais PAS de jaune au milieu (le portrait) ni tout autour
    (sauf en bas, où est la pointe). Une grande tache jaune (bois, feuilles derrière la minimap
    transparente) est rejetée : elle est jaune partout, pas seulement sur l'anneau."""
    exterieur = r + 6
    cote = int(2 * exterieur + 3) | 1
    c = (cote - 1) / 2
    yy, xx = np.mgrid[:cote, :cote]
    d = np.hypot(xx - c, yy - c)
    angle_bas = np.degrees(np.abs(np.arctan2(xx - c, yy - c)))   # 0° = tout droit vers le bas
    anneau = np.abs(d - r) <= epaisseur
    milieu = d <= r - 3.5
    autour = (d >= r + 3.5) & (d <= exterieur) & (angle_bas > 40)
    g = np.zeros((cote, cote), np.float32)
    g[anneau] = 1.0 / anneau.sum()
    g[milieu] = -0.5 / milieu.sum()
    g[autour] = -0.5 / autour.sum()
    return g


def trouver_icone(image_bgr, rayon: float = 8, centres_possibles=None, jaune=None):
    """Centre de l'anneau jaune le plus net : (x, y, score, score du 2e candidat).
    centres_possibles : masque des endroits où le joueur peut se tenir (le sol de la carte)."""
    if jaune is None:
        jaune = masque_jaune(image_bgr)
    gabarit = gabarit_anneau(float(rayon))
    if jaune.shape[0] < gabarit.shape[0] or jaune.shape[1] < gabarit.shape[1]:
        return 0.0, 0.0, 0.0, 0.0
    res = cv2.matchTemplate(jaune, gabarit, cv2.TM_CCORR)
    k = (gabarit.shape[0] - 1) // 2
    if centres_possibles is not None:
        res = np.where(centres_possibles[k:k + res.shape[0], k:k + res.shape[1]] > 0, res, -1.0)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    autre = res.copy()
    cv2.circle(autre, (x, y), int(3 * rayon), -1.0, -1)
    second = float(autre.max())
    # Centre plus fin : barycentre du score autour du pic
    y0, y1, x0, x1 = max(0, y - 2), y + 3, max(0, x - 2), x + 3
    fen = np.clip(res[y0:y1, x0:x1] - 0.5 * score, 0, None)
    if fen.sum() > 0:
        yy, xx = np.mgrid[y0:y0 + fen.shape[0], x0:x0 + fen.shape[1]]
        fx, fy = (xx * fen).sum() / fen.sum(), (yy * fen).sum() / fen.sum()
    else:
        fx, fy = x, y
    return float(fx + k), float(fy + k), float(score), second


def couverture_anneau(masque, x: float, y: float, rayon: float, secteurs: int = 24) -> float:
    """Part du tour de l'anneau réellement colorée (0 à 1), secteur par secteur. Notre icône a un
    anneau presque complet ; une feuille jaune, un trait de l'interface ou un bout d'arc n'en
    couvrent qu'une petite partie, même quand le gabarit leur donne un bon score."""
    h, l = masque.shape
    pleins = 0
    for k in range(secteurs):
        a = 2 * np.pi * (k + 0.5) / secteurs
        trouve = False
        for dr in (-1.0, 0.0, 1.0):
            px = int(round(x + (rayon + dr) * np.cos(a)))
            py = int(round(y + (rayon + dr) * np.sin(a)))
            if 0 <= px < l and 0 <= py < h and masque[py, px] > 0:
                trouve = True
                break
        pleins += trouve
    return pleins / secteurs


def candidats_icone(image_bgr, rayons, centres_possibles=None, masque=None, n: int = 6):
    """Les n meilleurs endroits qui ressemblent à une icône (tous rayons), séparés d'au moins un
    diamètre : [(x, y, score, rayon, couverture)], du meilleur au moins bon."""
    if masque is None:
        masque = masque_jaune(image_bgr)
    trouves = []
    for r in rayons:
        g = gabarit_anneau(float(r))
        if masque.shape[0] < g.shape[0] or masque.shape[1] < g.shape[1]:
            continue
        res = cv2.matchTemplate(masque, g, cv2.TM_CCORR)
        k = (g.shape[0] - 1) // 2
        if centres_possibles is not None:
            res = np.where(centres_possibles[k:k + res.shape[0], k:k + res.shape[1]] > 0, res, -1.0)
        for _ in range(n):
            _, score, _, (x, y) = cv2.minMaxLoc(res)
            if score <= 0.05:
                break
            y0, y1, x0, x1 = max(0, y - 2), y + 3, max(0, x - 2), x + 3
            fen = np.clip(res[y0:y1, x0:x1] - 0.5 * score, 0, None)
            if fen.sum() > 0:
                yy, xx = np.mgrid[y0:y0 + fen.shape[0], x0:x0 + fen.shape[1]]
                fx, fy = (xx * fen).sum() / fen.sum(), (yy * fen).sum() / fen.sum()
            else:
                fx, fy = float(x), float(y)
            cx, cy = float(fx + k), float(fy + k)
            trouves.append((cx, cy, float(score), float(r), couverture_anneau(masque, cx, cy, r)))
            cv2.circle(res, (x, y), int(2 * r), -1.0, -1)
    # un même endroit trouvé à plusieurs rayons : on garde le meilleur
    trouves.sort(key=lambda c: c[2] * (0.5 + 0.5 * c[4]), reverse=True)
    garde = []
    for c in trouves:
        if all(np.hypot(c[0] - g[0], c[1] - g[1]) > 1.5 * max(c[3], g[3]) for g in garde):
            garde.append(c)
        if len(garde) >= n:
            break
    return garde


def trouver_icone_tous_rayons(image_bgr, centres_possibles=None):
    """Essaie toutes les tailles d'icône (taille de minimap inconnue). Rend (x, y, score, second, rayon)."""
    jaune = masque_jaune(image_bgr)
    meilleur = (0.0, 0.0, -1.0, 0.0, RAYONS[0])
    for r in RAYONS:
        x, y, s, second = trouver_icone(image_bgr, r, centres_possibles, jaune)
        if s > meilleur[2]:
            meilleur = (x, y, s, second, r)
    return meilleur


# --- les cartes (références) ------------------------------------------------------------------

@dataclass
class Carte:
    nom: str
    frequence: np.ndarray      # 0..1 : à quel point chaque pixel est du sol (tournée de `quarts`)
    largeur_m: float           # largeur de la référence en mètres
    quarts: int = 0            # quarts de tour appliqués à la référence (np.rot90)

    @property
    def metres_par_px(self) -> float:
        largeur_origine = self.frequence.shape[0 if self.quarts % 2 else 1]   # avant le quart de tour
        return self.largeur_m / largeur_origine

    def vers_origine(self, x: float, y: float) -> tuple[float, float]:
        """Pixel de la référence tournée -> pixel de la référence dans son sens d'origine."""
        h, l = self.frequence.shape          # dimensions de la référence TOURNÉE
        q = self.quarts % 4
        if q == 1:                           # np.rot90 ×1 : origine (x, y) -> (y, L - x)
            return h - y, x
        if q == 2:
            return l - x, h - y
        if q == 3:                           # np.rot90 ×3 : origine (x, y) -> (H - y, x)
            return y, l - x
        return x, y

    def tournee(self, quarts: int) -> "Carte":
        return Carte(self.nom, np.ascontiguousarray(np.rot90(self.frequence, quarts)), self.largeur_m, quarts)


def charger_cartes(dossier: Path) -> list[Carte]:
    """dossier/<nom>/sol.png + dossier/cartes.json {"nom": {"largeur_m": 120}}"""
    infos = json.loads((dossier / "cartes.json").read_text(encoding="utf-8"))
    cartes = []
    for nom, info in sorted(infos.items()):
        fichier = dossier / nom / "sol.png"
        if not fichier.exists():
            continue
        image = cv2.imdecode(np.fromfile(fichier, np.uint8), cv2.IMREAD_GRAYSCALE)
        carte = Carte(nom, image.astype(np.float32) / 255, float(info.get("largeur_m", 120)))
        cartes.extend(carte.tournee(q) for q in QUARTS)
    return cartes


# --- calage de la minimap ----------------------------------------------------------------------

@dataclass
class Calage:
    carte: Carte
    score: float
    echelle: float
    vers_reference: np.ndarray      # 2×3 : image normalisée -> pixels de la référence
    taille: tuple[int, int]         # (largeur, hauteur) de l'image normalisée
    reference_ecran: np.ndarray = None   # référence ±1 ramenée sur l'image (contrôle rapide)
    marge: float = 1.0                   # avance sur la meilleure AUTRE carte (même mesure)
    sol_ecran: np.ndarray = None         # où le joueur peut se tenir, sur l'image

    def __post_init__(self):
        l, h = self.taille
        vers_ecran = cv2.invertAffineTransform(self.vers_reference)
        ref = np.clip(2 * self.carte.frequence - 1, -1, 1).astype(np.float32)
        dedans = cv2.warpAffine(np.ones_like(ref), vers_ecran, (l, h), flags=cv2.INTER_NEAREST)
        self.reference_ecran = cv2.warpAffine(ref, vers_ecran, (l, h), flags=cv2.INTER_LINEAR) * dedans
        sol = cv2.warpAffine((self.carte.frequence > 0.5).astype(np.uint8), vers_ecran, (l, h), flags=cv2.INTER_NEAREST)
        self.sol_ecran = cv2.dilate(sol, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * MARGE_SOL + 1,) * 2))
        self._norme = float(np.abs(self.reference_ecran).sum()) or 1.0

    def visibilite(self, signee: np.ndarray) -> float:
        """Ressemblance entre le sol vu maintenant et la carte à sa place (≈ 0.9 si la minimap est là)."""
        if signee.shape != self.reference_ecran.shape:
            return 0.0
        return float((self.reference_ecran * signee).sum()) / self._norme

    def en_metres(self, x: float, y: float) -> tuple[float, float]:
        q = self.vers_reference @ np.array([x, y, 1.0])
        ox, oy = self.carte.vers_origine(float(q[0]), float(q[1]))
        return float(ox * self.carte.metres_par_px), float(oy * self.carte.metres_par_px)


def caler(signees: list[np.ndarray], cartes: list[Carte], echelles=None) -> Calage | None:
    """Recale la minimap (moyenne de plusieurs captures : le décor derrière la minimap
    transparente change, la carte non) sur chaque carte connue ; garde la meilleure.
    Orientation fixe : pas de rotation cherchée."""
    if not signees or not cartes:
        return None
    moyenne = np.mean(signees, axis=0).astype(np.float32)
    h, l = moyenne.shape
    petite = cv2.resize(moyenne, None, fx=GROSSIER, fy=GROSSIER, interpolation=cv2.INTER_AREA)

    def essai(image, ref, liste, minimum=40):
        hh, ll = image.shape
        choix = (-9.0, None)
        for s in liste:
            rs = cv2.resize(ref, None, fx=float(s), fy=float(s), interpolation=cv2.INTER_AREA)
            if rs.shape[0] >= hh or rs.shape[1] >= ll or min(rs.shape) < minimum:
                continue
            res = cv2.matchTemplate(image, rs, cv2.TM_CCORR) / float(np.abs(rs).sum())
            _, sc, _, (x, y) = cv2.minMaxLoc(res)
            if sc > choix[0]:
                choix = (float(sc), (float(s), x, y))
        return choix

    refs = [np.clip(2 * c.frequence - 1, -1, 1).astype(np.float32) for c in cartes]
    if echelles is None and len(cartes) > 2:
        # 1re passe grossière (images réduites, pas de 0,02) : on ne garde que les 3 cartes les plus
        # ressemblantes, puis on cherche finement autour de l'échelle trouvée
        grossier = []
        for i, ref in enumerate(refs):
            sc, trouve = essai(petite, ref, np.arange(0.20, 0.95, 0.02) * GROSSIER, minimum=20)
            if trouve is not None:
                grossier.append((sc, i, trouve[0] / GROSSIER))
        grossier.sort(reverse=True)
        candidats = [(i, np.arange(s - 0.03, s + 0.0301, 0.01)) for _, i, s in grossier[:3]]
        if grossier:
            premier = cartes[grossier[0][1]].nom
            autres = [sc for sc, i, _ in grossier if cartes[i].nom != premier]
            marge_grossiere = grossier[0][0] - (autres[0] if autres else 0.0)
    else:
        liste = np.arange(0.20, 0.95, 0.01) if echelles is None else echelles
        candidats = [(i, liste) for i in range(len(cartes))]

    meilleur = None
    par_nom = {}
    for i, liste in candidats:
        carte, ref = cartes[i], refs[i]
        sc, trouve = essai(moyenne, ref, liste)
        if trouve is None:
            continue
        s = trouve[0]
        sc, (s, x, y) = essai(moyenne, ref, np.arange(s - 0.01, s + 0.0101, 0.001))
        par_nom[carte.nom] = max(par_nom.get(carte.nom, -9.0), sc)
        if meilleur is None or sc > meilleur[0]:
            vers_ref = np.array([[1 / s, 0, -x / s], [0, 1 / s, -y / s]], np.float64)
            meilleur = (sc, carte, s, vers_ref)
    if meilleur is None:
        return None
    sc, carte, s, vers_ref = meilleur
    if echelles is None and len(cartes) > 2:
        marge = marge_grossiere if grossier else 0.0
    else:
        autres = [v for nom, v in par_nom.items() if nom != carte.nom]
        marge = sc - max(autres) if autres else 1.0
    return Calage(carte, sc, s, vers_ref, (l, h), marge=float(marge))


def calage_sur(calage) -> bool:
    """Calage assez sûr pour être utilisé : très ressemblant, ou ressemblant ET loin devant les autres cartes."""
    return calage is not None and (calage.score >= SCORE_CALAGE
                                   or (calage.score >= SCORE_CALAGE_MIN and calage.marge >= MARGE_CALAGE))


# --- découpe du coin de l'écran -----------------------------------------------------------------

def zone_coin(largeur: int, hauteur: int) -> tuple[int, int, int, int]:
    """Coin haut-gauche de l'image du jeu où se trouve la minimap : (x, y, largeur, hauteur).
    Gère les bandes noires (jeu en 16:9 sur un écran 16:10)."""
    jeu_h = min(hauteur, round(largeur * 9 / 16))
    y0 = (hauteur - jeu_h) // 2
    jeu_l = min(largeur, round(jeu_h * 16 / 9))
    x0 = (largeur - jeu_l) // 2
    return x0, y0, round(jeu_l * 0.34), round(jeu_h * 0.56)


def normaliser(coin_bgr: np.ndarray, hauteur_jeu: int) -> np.ndarray:
    """Remet le coin capturé à l'échelle d'un jeu de HAUTEUR_JEU pixels de haut."""
    f = HAUTEUR_JEU / float(hauteur_jeu)
    if abs(f - 1) < 0.01:
        return coin_bgr
    return cv2.resize(coin_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)


def signer(coin_normalise: np.ndarray) -> np.ndarray:
    return sol_signe(coin_normalise)
