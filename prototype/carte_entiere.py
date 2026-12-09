"""Prototype « minimap entière fixe » : la carte ne bouge pas, c'est l'icône du joueur qui bouge.

C'est ce que montrent les captures de décembre (rotation fixe, joueur NON centré, zoom où toute
la carte tient dans la minimap). Deux étapes :

1. Calage (une fois par partie) : on retrouve où est la carte dans la minimap (échelle, décalage)
   en recalant la minimap entière sur la référence. On fait la moyenne de plusieurs captures :
   la minimap est transparente, le décor 3D derrière change d'une capture à l'autre, la carte non.
2. À chaque capture : on cherche SON icône, reconnaissable à son anneau jaune pâle
   (les coéquipiers ont un anneau d'une autre couleur), et on en déduit la position.

    python -m prototype.carte_entiere --map breeze --image "<dossier de captures>"
"""

import argparse
import re
from pathlib import Path

import cv2
import numpy as np

from logiciel.recalage import sol_signe
from proximite.capture import ecrire_image, lire_image
from proximite.config import DOSSIER_DATA

CARTE_M = 120.0
ZONE = (0, 60, 470, 470)          # x, y, largeur, hauteur : coin de l'écran où est la minimap
RAYON_ANNEAU = 8.0                # px (écran 1920×1200) : rayon de l'anneau de l'icône
SCORE_ICONE = 0.30                # part minimale de l'anneau couverte de jaune
SORTIE = Path(__file__).parent / "resultats"


def masque_jaune(image_bgr) -> np.ndarray:
    """Jaune de l'anneau du joueur (mesuré : teinte 18-34, saturation 44-106, valeur ≥ 175),
    plus le jaune vif du repère « porte le spike » qui recouvre parfois le bas de l'anneau."""
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return ((h >= 16) & (h <= 36) & (s >= 35) & (v >= 165)).astype(np.float32)


def gabarit_anneau(r=RAYON_ANNEAU, epaisseur=1.6):
    """Gabarit signé : anneau jaune (+), mais PAS de jaune au milieu (le portrait) ni tout autour
    (sauf en bas, où est la pointe). Une grande tache jaune (bois, feuilles, derrière la minimap
    transparente) est ainsi rejetée : elle est jaune partout, pas seulement sur l'anneau."""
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


ANNEAU = gabarit_anneau()


def trouver_icone(image_bgr, centres_possibles=None):
    """Centre de l'anneau jaune le plus net : (x, y, score, score du 2e candidat).
    centres_possibles : masque (taille de l'image) des endroits où le joueur peut se tenir,
    c'est-à-dire le sol de la carte. Là, la minimap est presque opaque : le décor jaune
    (bois, feuilles) vu par transparence ne gêne qu'en dehors."""
    jaune = masque_jaune(image_bgr)
    res = cv2.matchTemplate(jaune, ANNEAU, cv2.TM_CCORR)
    k = (ANNEAU.shape[0] - 1) // 2
    if centres_possibles is not None:
        res = np.where(centres_possibles[k:k + res.shape[0], k:k + res.shape[1]] > 0, res, -1.0)
    _, score, _, (x, y) = cv2.minMaxLoc(res)
    autre = res.copy()
    cv2.circle(autre, (x, y), int(3 * RAYON_ANNEAU), -1.0, -1)
    second = float(autre.max())
    # Centre plus fin : barycentre du score autour du pic
    y0, y1, x0, x1 = max(0, y - 2), y + 3, max(0, x - 2), x + 3
    fen = np.clip(res[y0:y1, x0:x1] - 0.5 * score, 0, None)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    if fen.sum() > 0:
        fx, fy = (xx * fen).sum() / fen.sum(), (yy * fen).sum() / fen.sum()
    else:
        fx, fy = x, y
    return fx + k, fy + k, float(score), second


def caler(regions_signees, freq):
    """Recale la minimap entière (moyenne des captures) sur la référence, rotation fixe.
    Rend (score, échelle, angle, matrice écran→référence 2×3)."""
    moyenne = np.mean(regions_signees, axis=0).astype(np.float32)
    ref = np.clip(2 * freq - 1, -1, 1).astype(np.float32)
    h, l = moyenne.shape
    centre = ((l - 1) / 2, (h - 1) / 2)

    def essai(echelles, angles):
        meilleur = (-9.0, None)
        for s in echelles:
            rs = cv2.resize(ref, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            if rs.shape[0] >= h or rs.shape[1] >= l:
                continue
            norme = float(np.abs(rs).sum())
            for a in angles:
                M = cv2.getRotationMatrix2D(centre, float(a), 1.0)
                g = cv2.warpAffine(moyenne, M, (l, h), borderValue=0.0)
                res = cv2.matchTemplate(g, rs, cv2.TM_CCORR) / norme
                _, sc, _, (x, y) = cv2.minMaxLoc(res)
                if sc > meilleur[0]:
                    meilleur = (sc, (float(s), float(a), x, y, M))
        return meilleur

    sc, (s, a, x, y, M) = essai(np.arange(0.30, 0.70, 0.01), np.arange(-4, 4.1, 1.0))
    sc, (s, a, x, y, M) = essai(np.arange(s - 0.01, s + 0.0101, 0.001), np.arange(a - 1, a + 1.01, 0.25))
    # écran (zone) → tourné (M) → référence : q = (M·p - (x, y)) / s
    A = np.vstack([M, [0, 0, 1]])
    T = np.array([[1 / s, 0, -x / s], [0, 1 / s, -y / s], [0, 0, 1]])
    return sc, s, a, (T @ A)[:2]


def numero(f: Path) -> int:
    m = re.search(r"\((\d+)\)", f.name)
    return int(m.group(1)) if m else 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--map", default="breeze")
    p.add_argument("--image", required=True)
    args = p.parse_args()

    freq = lire_image(DOSSIER_DATA / f"maps/{args.map}/sol_grande_carte.png")[:, :, 0].astype(np.float32) / 255
    mpp = CARTE_M / freq.shape[1]
    fichiers = sorted(Path(args.image).glob("*.png"), key=numero)
    x0, y0, l, h = ZONE
    images = [lire_image(f) for f in fichiers]
    regions = [im[y0:y0 + h, x0:x0 + l] for im in images]
    signees = [sol_signe(r) for r in regions]

    sc, s, a, E2R = caler(signees, freq)
    print(f"Calage (moyenne de {len(regions)} captures) : ressemblance {sc:.2f}, échelle {s:.3f} "
          f"(carte de {freq.shape[1] * s:.0f} px à l'écran, {CARTE_M / (freq.shape[1] * s):.2f} m/px), angle {a:.2f}°")
    # Calage capture par capture : stabilité
    ecarts = []
    for sg in signees:
        sc1, s1, a1, M1 = caler([sg], freq)
        coin = np.array([100.0, 100.0, 1.0])
        ecarts.append((sc1, s1, a1, float(np.hypot(*(M1 @ coin - E2R @ coin))) * mpp))
    e = np.array([x[3] for x in ecarts])
    print(f"Calage sur UNE seule capture : ressemblance {min(x[0] for x in ecarts):.2f} à "
          f"{max(x[0] for x in ecarts):.2f}, écart avec le calage moyen : médiane {np.median(e):.2f} m, max {e.max():.2f} m")

    # Où le joueur peut se tenir : le sol de la référence ramené à l'écran (+ 2 px de tolérance)
    R2E = cv2.invertAffineTransform(E2R)
    zone_carte = cv2.warpAffine((freq > 0.5).astype(np.uint8), R2E, (l, h), flags=cv2.INTER_NEAREST)
    zone_carte = cv2.dilate(zone_carte, np.ones((5, 5), np.uint8))

    vue = cv2.cvtColor((freq * 180 + 40).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    vue = cv2.resize(vue, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    vignettes = []
    print(f"\n{'capture':>8}  {'x (m)':>6} {'y (m)':>6}  anneau  2e candidat")
    for f, region in zip(fichiers, regions):
        ix, iy, score, second = trouver_icone(region, zone_carte)
        n = numero(f)
        if score < SCORE_ICONE:
            print(f"{n:>8}  icône non trouvée (score {score:.2f})")
            continue
        q = E2R @ np.array([ix, iy, 1.0])
        doute = "  DOUTEUX" if second > 0.8 * score else ""
        print(f"{n:>8}  {q[0] * mpp:6.1f} {q[1] * mpp:6.1f}  {score:6.2f}  {second:6.2f}{doute}")
        cv2.circle(vue, (int(q[0] * 2), int(q[1] * 2)), 6, (40, 40, 230), -1)
        cv2.putText(vue, str(n), (int(q[0] * 2) + 8, int(q[1] * 2) + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                    (40, 40, 230), 2)
        v = region[max(0, int(iy) - 30):int(iy) + 30, max(0, int(ix) - 30):int(ix) + 30].copy()
        v = cv2.resize(v, (180, 180), interpolation=cv2.INTER_NEAREST)
        cx = (ix - max(0, int(iy) * 0 + int(ix) - 30)) * 3
        cy = (iy - max(0, int(iy) - 30)) * 3
        cv2.drawMarker(v, (int(cx), int(cy)), (255, 0, 255), cv2.MARKER_CROSS, 14, 1)
        cv2.putText(v, str(n), (4, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        vignettes.append(v)
    SORTIE.mkdir(exist_ok=True)
    ecrire_image(SORTIE / "carte_entiere_positions.png", vue)
    while len(vignettes) % 7:
        vignettes.append(np.zeros_like(vignettes[0]))
    ecrire_image(SORTIE / "carte_entiere_icones.png",
                 np.vstack([np.hstack(vignettes[i:i + 7]) for i in range(0, len(vignettes), 7)]))
    # Superposition du calage : contours de la référence dessinés sur une capture
    sup = regions[0].copy()
    bords = cv2.warpAffine(cv2.Canny((freq > 0.5).astype(np.uint8) * 255, 50, 150), R2E, (l, h))
    sup[bords > 0] = (255, 0, 255)
    ecrire_image(SORTIE / "carte_entiere_calage.png", sup)


if __name__ == "__main__":
    main()
