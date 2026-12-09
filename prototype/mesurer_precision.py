"""Mesure la précision du recalage « minimap centrée sur le joueur » (prototype).

Deux jeux de données réelles (Breeze) :
  A. L'enregistrement de la grande carte (data/enregistrements/...) : de vraies images avec
     icônes, cônes de vision et décor 3D. On y découpe des disques autour de points pris au
     hasard sur le sol, réduits à la taille d'une minimap. Position exacte connue.
  B. Tes 3 vraies minimaps (data/screenshots/capture*.webp) : le vrai rendu de la petite
     minimap, comparé à la référence tirée de la grande carte. La position exacte de chaque
     point vient du recalage de la minimap entière (toute la carte est visible).

Taille du morceau visible : on ne connaît pas encore le zoom de la minimap centrée, on teste
donc 30 %, 45 % et 60 % de la largeur de la carte.

    python -m prototype.mesurer_precision
"""

import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from proximite.capture import ecrire_image, lire_image
from proximite.config import DOSSIER_DATA
from logiciel.recalage import Recaleur, angles_complets, decouper_disque, frequence_sol, sol_signe

CARTE_M = 120.0                      # largeur de la carte en mètres (comme mumble_link)
DOSSIER = DOSSIER_DATA / "maps" / "breeze"
FICHIER_SOL = DOSSIER / "sol_grande_carte.png"
ENREGISTREMENT = DOSSIER_DATA / "enregistrements" / "20261208-142348"
SORTIE = Path(__file__).resolve().parent / "resultats"
PARTS = (0.30, 0.45, 0.60)           # part de la largeur de la carte visible dans la minimap
COTE_A = 200                         # pixels du disque analysé (jeu A)
FAUX = 5.0                           # mètres : au-delà, le joueur est placé au mauvais endroit
PRECIS = 2.0
PAS_SUIVI = 2.5                      # m : décalage max de la position précédente (0,25 s de course)
RAYON_SUIVI = 8.0                    # m : rayon de recherche en suivi


def reference() -> np.ndarray:
    if FICHIER_SOL.exists():
        return lire_image(FICHIER_SOL)[:, :, 0].astype(np.float32) / 255.0
    print("Fabrication de la référence depuis l'enregistrement...")
    gabarit = sol_signe(lire_image(DOSSIER / "reference_minimap.png")) > 0
    images = (lire_image(f) for f in sorted(ENREGISTREMENT.glob("*.jpg"))[::20])
    freq = frequence_sol(images, gabarit)
    ecrire_image(FICHIER_SOL, cv2.cvtColor((freq * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR))
    return freq


def recaler_rotation(rec: Recaleur, fen, autour=None, rayon=None):
    """Angle inconnu : tous les 5°, puis on affine au degré près."""
    r = rec.recaler(fen, angles_complets(5.0), autour, rayon)
    fin = tuple(r["angle"] + d for d in range(-4, 5))
    r2 = rec.recaler(fen, fin, autour, rayon)
    return r2 if r2["score"] >= r["score"] else r


def bilan(nom, erreurs, marges, durees):
    e = np.array(erreurs); m = np.array(marges)
    ligne = (f"{nom:<44} n={len(e):4d}  médiane {np.median(e):5.2f} m  "
             f"<{PRECIS:g} m {100 * np.mean(e < PRECIS):5.1f} %  >{FAUX:g} m {100 * np.mean(e > FAUX):5.1f} %  "
             f"{1000 * np.mean(durees):6.1f} ms")
    for seuil in (0.05, 0.10):
        ok = m > seuil
        if ok.any():
            ligne += f" | marge>{seuil:.2f}: gardés {100 * ok.mean():5.1f} %, faux {100 * np.mean(e[ok] > FAUX):4.1f} %"
    print(ligne)
    sys.stdout.flush()
    return {"nom": nom, "erreurs": e, "marges": m}


def jeu_A(freq, n=240, graine=1):
    """Disques découpés dans les images de la grande carte."""
    rng = random.Random(graine)
    fichiers = sorted(ENREGISTREMENT.glob("*.jpg"))[::10]
    gabarit = freq > 0.5
    images = []
    for f in fichiers:
        im = lire_image(f)
        if ((sol_signe(im) > 0) & gabarit).sum() >= 0.6 * gabarit.sum():
            images.append(im)
    points = np.argwhere(freq > 0.7)   # (y, x)
    px_m = CARTE_M / freq.shape[1]
    resultats = []
    for part in PARTS:
        cote_ref = part * freq.shape[1]
        echelle = COTE_A / cote_ref
        rec = Recaleur(freq, echelle, COTE_A)
        tirages = [(rng.choice(images), points[rng.randrange(len(points))], rng.uniform(0, 360),
                    rng.uniform(0, 2 * np.pi), rng.uniform(0, PAS_SUIVI)) for _ in range(n)]
        for scenario in ("fixe", "rotation"):
            for suivi in (False, True):
                if scenario == "rotation" and not suivi:
                    lot = tirages[: n // 3]   # recherche complète lente : moins d'essais
                else:
                    lot = tirages
                erreurs, marges, durees = [], [], []
                for image, (py, px), alpha, direction, pas in lot:
                    a = alpha if scenario == "rotation" else 0.0
                    grand = int(cote_ref * 1.5) | 1
                    morceau = decouper_bgr(image, px, py, grand)
                    if a:
                        rot = cv2.getRotationMatrix2D(((grand - 1) / 2, (grand - 1) / 2), a, 1.0)
                        morceau = cv2.warpAffine(morceau, rot, (grand, grand))
                    petit = cv2.resize(morceau, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)
                    fen = decouper_disque(sol_signe(petit), (petit.shape[1] - 1) / 2, (petit.shape[0] - 1) / 2, COTE_A)
                    autour = rayon = None
                    if suivi:
                        d = pas / px_m
                        autour = (px + d * np.cos(direction), py + d * np.sin(direction))
                        rayon = RAYON_SUIVI / px_m
                    t = time.perf_counter()
                    if scenario == "fixe":
                        r = rec.recaler(fen, (0.0,), autour, rayon)
                    elif suivi:
                        # en suivi, l'angle précédent est connu à quelques degrés près
                        r = rec.recaler(fen, tuple(-a + k for k in range(-4, 5)), autour, rayon)
                    else:
                        r = recaler_rotation(rec, fen)
                    durees.append(time.perf_counter() - t)
                    erreurs.append(np.hypot(r["x"] - px, r["y"] - py) * px_m)
                    marges.append(r["marge"])
                nom = f"A {int(part * 100)}% {scenario:<8} {'suivi' if suivi else 'sans a priori'}"
                resultats.append(bilan(nom, erreurs, marges, durees) | {"points": lot})
    return resultats


def decouper_bgr(image, cx, cy, cote):
    sortie = np.zeros((cote, cote, 3), np.uint8)
    x0 = int(round(cx - (cote - 1) / 2)); y0 = int(round(cy - (cote - 1) / 2))
    h, l = image.shape[:2]
    gx0, gy0, gx1, gy1 = max(0, x0), max(0, y0), min(l, x0 + cote), min(h, y0 + cote)
    if gx1 > gx0 and gy1 > gy0:
        sortie[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0] = image[gy0:gy1, gx0:gx1]
    return sortie


def aligner_minimap(region_signee, freq):
    """Recale une minimap ENTIÈRE sur la référence : échelle, angle, position (vérité terrain)."""
    ref = np.clip(2 * freq - 1, -1, 1)
    h, l = region_signee.shape
    centre = ((l - 1) / 2, (h - 1) / 2)

    def essai(echelles, angles):
        best = (-9, None)
        for s in echelles:
            rs = cv2.resize(ref, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            norme = float(np.abs(rs).sum())
            for a in angles:
                M = cv2.getRotationMatrix2D(centre, float(a), 1.0)
                g = cv2.warpAffine(region_signee, M, (l, h), borderValue=0.0)
                res = cv2.matchTemplate(g, rs, cv2.TM_CCORR) / norme
                _, sc, _, (x, y) = cv2.minMaxLoc(res)
                if sc > best[0]:
                    best = (sc, (float(s), float(a), x, y, M))
        return best

    sc, (s, a, x, y, M) = essai(np.arange(0.38, 0.505, 0.01), np.arange(0, 360, 3))
    sc, (s, a, x, y, M) = essai(np.arange(s - 0.01, s + 0.0101, 0.0025), np.arange(a - 3, a + 3.01, 0.5))
    return sc, s, a, x, y, M


def jeu_B(freq, n=120, graine=2):
    rng = random.Random(graine)
    px_m = CARTE_M / freq.shape[1]
    points_ref = np.argwhere(freq > 0.7)
    resultats = {}
    for f in sorted((DOSSIER_DATA / "screenshots").glob("capture*.webp")):
        region = sol_signe(lire_image(f)[0:520, 0:520])
        sc, s, a, x, y, M = aligner_minimap(region, freq)
        inverse = cv2.invertAffineTransform(M)
        print(f"{f.name} : minimap entière recalée (ressemblance {sc:.2f}, échelle {s:.3f}, angle {a:.1f}°)")
        for part in PARTS:
            cote = int(round(part * freq.shape[1] * s))
            rec = Recaleur(freq, s, cote)
            for scenario in ("fixe", "rotation"):
                cle = (int(part * 100), scenario)
                acc = resultats.setdefault(cle, ([], [], []))
                k = n if scenario == "fixe" else n // 4
                for _ in range(k):
                    qy, qx = points_ref[rng.randrange(len(points_ref))]
                    p = inverse @ np.array([qx * s + x, qy * s + y, 1.0])   # point sur l'écran
                    fen = decouper_disque(region, p[0], p[1], cote)
                    t = time.perf_counter()
                    if scenario == "fixe":
                        r = rec.recaler(fen, (a,))
                    else:
                        r = recaler_rotation(rec, fen)
                    acc[2].append(time.perf_counter() - t)
                    acc[0].append(np.hypot(r["x"] - qx, r["y"] - qy) * px_m)
                    acc[1].append(r["marge"])
    sortie = []
    for (part, scenario), (e, m, d) in sorted(resultats.items()):
        sortie.append(bilan(f"B {part}% {scenario:<8} sans a priori (vraie minimap)", e, m, d))
    return sortie


def carte_des_erreurs(freq, resultat, nom):
    """Points testés sur la référence : vert = juste (< 2 m), orange = approximatif, rouge = faux (> 5 m)."""
    vue = cv2.cvtColor((freq * 180 + 40).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    for (image, (py, px), *_), e in zip(resultat["points"], resultat["erreurs"]):
        couleur = (60, 180, 60) if e < PRECIS else (0, 160, 255) if e < FAUX else (40, 40, 230)
        cv2.circle(vue, (int(px), int(py)), 5 if e > FAUX else 3, couleur, -1)
    ecrire_image(SORTIE / nom, vue)


def main():
    freq = reference()
    print(f"Référence : {freq.shape[1]}x{freq.shape[0]} px ({CARTE_M / freq.shape[1]:.3f} m/px)\n")
    print("Jeu A : grande carte enregistrée (vraies icônes, cônes, décor), disque de 200 px")
    a = jeu_A(freq)
    print("\nJeu B : tes 3 vraies minimaps (rendu de la petite minimap)")
    jeu_B(freq)
    for r in a:
        if r["nom"].startswith("A 45% fixe") and "sans" in r["nom"]:
            carte_des_erreurs(freq, r, "erreurs_45_fixe_sans_a_priori.png")
        if r["nom"].startswith("A 30% fixe") and "sans" in r["nom"]:
            carte_des_erreurs(freq, r, "erreurs_30_fixe_sans_a_priori.png")


if __name__ == "__main__":
    main()
