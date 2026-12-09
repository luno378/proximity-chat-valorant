"""Simule une partie avec le moteur de position, sur l'enregistrement de la grande carte (Breeze).

Un joueur virtuel marche sur le sol (0 à 6,75 m/s, 4 captures par seconde) et réapparaît
ailleurs à chaque « manche ». À chaque pas, on découpe autour de lui un disque dans l'image
enregistrée suivante (vraies icônes, cônes, décor... et vrais menus quand la carte n'est pas
affichée), réduit à la taille d'une minimap centrée. Le moteur ne connaît pas la vraie position.

    python -m logiciel.simuler_partie
"""

import random
from collections import Counter

import cv2
import numpy as np

from logiciel.moteur import MoteurPosition
from logiciel.recalage import Recaleur, decouper_disque, sol_signe
from proximite.capture import lire_image
from proximite.config import DOSSIER_DATA

CARTE_M = 120.0
DT = 0.25
VITESSE = 6.75
MANCHE = 120          # pas (30 s) entre deux réapparitions
PART_VISIBLE = 0.45   # part de la largeur de la carte visible dans la minimap
COTE = 200
FAUX = 5.0


def trajet(freq, n, rng):
    sol = freq > 0.6
    points = np.argwhere(freq > 0.75)
    mpp = CARTE_M / freq.shape[1]
    y, x = points[rng.randrange(len(points))]
    direction, vitesse = rng.uniform(0, 2 * np.pi), rng.uniform(0, VITESSE)
    for i in range(n):
        saut = i > 0 and i % MANCHE == 0
        if saut:
            y, x = points[rng.randrange(len(points))]
        else:
            if rng.random() < 0.15:
                vitesse = rng.choice([0.0, rng.uniform(2, VITESSE), VITESSE])
            direction += rng.gauss(0, 0.4)
            for _ in range(12):
                nx = x + np.cos(direction) * vitesse * DT / mpp
                ny = y + np.sin(direction) * vitesse * DT / mpp
                if 0 <= int(ny) < sol.shape[0] and 0 <= int(nx) < sol.shape[1] and sol[int(ny), int(nx)]:
                    x, y = nx, ny
                    break
                direction = rng.uniform(0, 2 * np.pi)
        yield float(x), float(y), saut


def disque(image, x, y, echelle):
    cote_ref = COTE / echelle
    grand = int(cote_ref) + 3
    x0, y0 = int(round(x - grand / 2)), int(round(y - grand / 2))
    morceau = np.zeros((grand, grand, 3), np.uint8)
    h, l = image.shape[:2]
    gx0, gy0, gx1, gy1 = max(0, x0), max(0, y0), min(l, x0 + grand), min(h, y0 + grand)
    morceau[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0] = image[gy0:gy1, gx0:gx1]
    petit = cv2.resize(morceau, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)
    cx = (x - x0) * echelle - 0.5
    cy = (y - y0) * echelle - 0.5
    return decouper_disque(sol_signe(petit), cx, cy, COTE)


def main(graine=5, pas_images=1):
    rng = random.Random(graine)
    freq = lire_image(DOSSIER_DATA / "maps/breeze/sol_grande_carte.png")[:, :, 0].astype(np.float32) / 255
    mpp = CARTE_M / freq.shape[1]
    echelle = COTE / (PART_VISIBLE * freq.shape[1])
    gabarit = freq > 0.5
    fichiers = sorted((DOSSIER_DATA / "enregistrements/20261208-142348").glob("*.jpg"))[::pas_images]
    moteur = MoteurPosition(Recaleur(freq, echelle, COTE), mpp)

    lignes = []
    for i, (f, (x, y, saut)) in enumerate(zip(fichiers, trajet(freq, len(fichiers), rng))):
        image = lire_image(f)
        visible = ((sol_signe(image) > 0) & gabarit).sum() >= 0.6 * gabarit.sum()
        r = moteur.traiter(disque(image, x, y, echelle), t=i * DT)
        erreur = None if r.x is None else float(np.hypot(r.x - x * mpp, r.y - y * mpp))
        lignes.append((visible, saut, r, erreur))

    vis = [l for l in lignes if l[0]]
    invis = [l for l in lignes if not l[0]]
    ok = [l for l in vis if l[2].etat == "ok"]
    erreurs = np.array([l[3] for l in ok])
    print(f"{len(lignes)} captures ({len(vis)} avec la carte, {len(invis)} sans : menus, chargement...)")
    print(f"Avec la carte : états {dict(Counter(l[2].etat for l in vis))}")
    print(f"  « ok » : {100 * len(ok) / len(vis):.1f} % des captures, erreur médiane {np.median(erreurs):.2f} m, "
          f"95 % sous {np.percentile(erreurs, 95):.2f} m, max {erreurs.max():.2f} m, "
          f"« ok » faux (> {FAUX:g} m) : {int((erreurs > FAUX).sum())}")
    depuis = 0
    exemples = []
    for k, (v, saut, r, e) in enumerate(lignes):
        depuis = 0 if saut else depuis + 1
        if v and r.etat == "ok" and e is not None and e > FAUX and len(exemples) < 8:
            exemples.append(f"pas {k} ({depuis} après réapparition) : {e:.1f} m, score {r.score:.2f}, "
                            f"marge {r.marge:.2f} {r.message}")
    for ex in exemples:
        print("    faux :", ex)
    print(f"Sans la carte : états {dict(Counter(l[2].etat for l in invis))}, "
          f"« ok » à tort : {sum(l[2].etat == 'ok' for l in invis)}")
    # Délai pour retrouver le joueur après une réapparition
    delais, i = [], 0
    while i < len(lignes):
        if lignes[i][1]:
            j = i
            while j < len(lignes) and not (lignes[j][2].etat == "ok" and lignes[j][3] is not None
                                           and lignes[j][3] < FAUX):
                j += 1
            if j < len(lignes) and all(l[0] for l in lignes[i:j + 1]):
                delais.append((j - i) * DT)
        i += 1
    if delais:
        print(f"Après une réapparition (carte visible) : retrouvé en {np.median(delais):.2f} s "
              f"(médiane), {max(delais):.2f} s au pire, sur {len(delais)} manches")
    s_vis = [l[2].score for l in ok]
    s_inv = [l[2].score for l in invis]
    if s_inv:
        print(f"Scores : carte visible (ok) 5e centile {np.percentile(s_vis, 5):.2f} ; "
              f"sans carte max {max(s_inv):.2f}, 99e centile {np.percentile(s_inv, 99):.2f}")


if __name__ == "__main__":
    main()
