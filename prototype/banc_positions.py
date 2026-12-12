"""Banc d'essai du moteur de position (minimap « carte entière »), sur de VRAIES images de Breeze.

On part d'une vraie minimap capturée (fond, murs, feuillage vu par transparence, interface), on
efface la vraie icône, puis on fait jouer une partie simulée : on recolle la vraie icône du joueur
là où il est, et des icônes de coéquipiers (cyan) autour. Situations piégeuses incluses :
longer les murs, coéquipier collé puis qui s'éloigne, mort (icône disparue) pendant qu'un coéquipier
passe à côté, menu d'achat (minimap cachée), nouvelle manche (téléportation), repère du spike.

    .venv\\Scripts\\python.exe -m prototype.banc_positions [graine]

Mesures : erreur de position, temps « ok », et surtout les FAUSSES PROXIMITÉS : le moteur nous
place à moins de 4 m d'un coéquipier alors qu'on en est à plus de 10 m (on l'entendrait à fond).
"""

import sys
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from logiciel import minimap
from logiciel.position import MoteurIcone

RACINE = Path(__file__).resolve().parents[1]
CAPTURES = sorted((RACINE / "data" / "screenshots").glob("*.webp"))
ICONES = (("capture2.webp", (160, 235)), ("capture3.webp", (171, 239)), ("capture1.webp", (183, 227)))
DT = 0.25
VITESSE = 6.75


def lire(p, mode=cv2.IMREAD_COLOR):
    return cv2.imdecode(np.fromfile(str(p), np.uint8), mode)


def coin_de(capture):
    im = lire(capture)
    x, y, l, h = minimap.zone_coin(im.shape[1], im.shape[0])
    return minimap.normaliser(im[y:y + h, x:x + l], min(im.shape[0], round(im.shape[1] * 9 / 16)))


def sprite(image, cx, cy, rayon):
    """Découpe une icône (pixels non gris autour du centre) : (bgr, alpha)."""
    r = int(rayon) + 3
    p = image[cy - r:cy + r + 1, cx - r:cx + r + 1].astype(np.float32)
    ecart = np.abs(p - p.mean(axis=2, keepdims=True)).max(axis=2) + np.abs(p.mean(axis=2) - 128)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    alpha = ((ecart > 25) & (np.hypot(xx, yy) <= rayon)).astype(np.float32)
    return p.astype(np.uint8), alpha


def coller(image, bgr, alpha, x, y):
    h, l = alpha.shape
    x0, y0 = int(round(x)) - l // 2, int(round(y)) - h // 2
    if x0 < 0 or y0 < 0 or x0 + l > image.shape[1] or y0 + h > image.shape[0]:
        return
    zone = image[y0:y0 + h, x0:x0 + l].astype(np.float32)
    a = alpha[..., None]
    image[y0:y0 + h, x0:x0 + l] = (zone * (1 - a) + bgr * a).astype(np.uint8)


def effacer(image, cx, cy, rayon=11):
    masque = np.zeros(image.shape[:2], np.uint8)
    cv2.circle(masque, (cx, cy), rayon, 255, -1)
    return cv2.inpaint(image, masque, 5, cv2.INPAINT_TELEA)


def sprite_coequipier(rayon_cible):
    im = lire(RACINE / "tests" / "donnees" / "icone_skye.png")
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    cyan = (hsv[..., 0] >= 76) & (hsv[..., 0] <= 94) & (hsv[..., 1] >= 110)
    ys, xs = np.nonzero(cyan)
    cx, cy = int(xs.mean()), int(ys.mean())
    bgr, alpha = sprite(cv2.copyMakeBorder(im, 20, 20, 20, 20, cv2.BORDER_REPLICATE), cx + 20, cy + 20, 12)
    f = rayon_cible / 10.0
    return (cv2.resize(bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA),
            cv2.resize(alpha, None, fx=f, fy=f, interpolation=cv2.INTER_AREA))


@dataclass
class Scene:
    fond: np.ndarray
    calage: minimap.Calage
    sol: np.ndarray          # où l'on peut marcher, sur l'image (sans marge)
    moi: tuple
    pote: tuple


def preparer():
    cartes = minimap.charger_cartes(RACINE / "logiciel" / "cartes")
    breeze = [c for c in cartes if c.nom == "breeze"]
    scenes = []
    nom_moi, (mx, my) = ICONES[0]
    image_moi = coin_de(RACINE / "data" / "screenshots" / nom_moi)
    moi = sprite(image_moi, mx, my, 8.6)
    pote = sprite_coequipier(7.5)
    coins = [coin_de(RACINE / "data" / "screenshots" / nom) for nom, _ in ICONES]
    h = min(c.shape[0] for c in coins)
    l = min(c.shape[1] for c in coins)            # même taille partout, comme dans une vraie partie
    for (nom, (cx, cy)), coin in zip(ICONES, coins):
        coin = np.ascontiguousarray(coin[:h, :l])
        fond = effacer(coin, cx, cy)
        calage = minimap.caler([minimap.signer(fond)], breeze)
        sol = cv2.warpAffine((calage.carte.frequence > 0.5).astype(np.uint8),
                             cv2.invertAffineTransform(calage.vers_reference), calage.taille, flags=cv2.INTER_NEAREST)
        scenes.append(Scene(fond, calage, sol, moi, pote))
    return cartes, scenes


def marcheur(sol, rng, n, depart=None, colle_aux_murs=False):
    """Trajet sur le sol (pixels de l'image), vitesse de course au plus."""
    pts = np.argwhere(cv2.erode(sol, np.ones((3, 3), np.uint8)) > 0)
    if colle_aux_murs:
        bord = sol - cv2.erode(sol, np.ones((7, 7), np.uint8))
        pts_bord = np.argwhere(bord > 0)
        pts = pts_bord if len(pts_bord) else pts
    y, x = (depart if depart is not None else pts[rng.integers(len(pts))])
    cible = pts[rng.integers(len(pts))]
    for _ in range(n):
        if np.hypot(*(cible - (y, x))) < 2:
            cible = pts[rng.integers(len(pts))]
        yield float(x), float(y)
        d = cible - (y, x)
        pas = min(1.0, 2.2 / max(1e-6, np.hypot(*d)))       # ~2,2 px par image ≈ course
        ny, nx = y + d[0] * pas, x + d[1] * pas
        if sol[int(round(ny)), int(round(nx))]:
            y, x = ny, nx
        else:
            cible = pts[rng.integers(len(pts))]


def jouer(graine=1, secondes=600):
    rng = np.random.default_rng(graine)
    cartes, scenes = preparer()
    moteur = MoteurIcone(cartes)
    erreurs, fausses, ok, total, faux_loin = [], 0, 0, 0, 0
    par_sit = {}
    import time as _t
    duree = 0.0
    n = int(secondes / DT)
    sc = scenes[0]
    px_par_m = 1.0 / (sc.calage.carte.metres_par_px / sc.calage.echelle)
    moi_traj = marcheur(sc.sol, rng, n)
    pote_traj = marcheur(sc.sol, rng, n)
    situation, fin_situation = "normal", 0
    ancre = None
    for i, ((mx, my), (tx, ty)) in enumerate(zip(moi_traj, pote_traj)):
        t = i * DT
        if i >= fin_situation:
            situation = rng.choice(["normal", "colle", "mort_pote_passe", "menu", "mur", "spike"],
                                   p=[0.35, 0.2, 0.15, 0.1, 0.1, 0.1])
            fin_situation = i + int(rng.integers(12, 60))
            ancre = (mx, my)
        sc = scenes[0]                                  # une seule minimap (elle ne bouge pas en jeu)
        image = sc.fond.copy()
        vrai_moi = (mx, my)
        if situation == "colle":
            tx, ty = mx + rng.normal(0, 0.6), my + rng.normal(0, 0.6)    # le pote est SUR nous
        if situation == "mort_pote_passe":
            vrai_moi = ancre                              # mort : on ne bouge plus, icône disparue
            k = (i % 40) / 40
            tx, ty = ancre[0] + (k - 0.5) * 60, ancre[1] + 6             # le pote passe tout près
        visible_moi = situation != "mort_pote_passe"
        if situation != "menu":
            if visible_moi:
                coller(image, *sc.moi, *vrai_moi)
            coller(image, *sc.pote, tx, ty)               # le pote est dessiné PAR-DESSUS
            if situation == "spike" and visible_moi:
                cv2.drawMarker(image, (int(vrai_moi[0]) + 3, int(vrai_moi[1]) + 7), (40, 230, 240),
                               cv2.MARKER_TRIANGLE_DOWN, 8, 2)
            image = cv2.GaussianBlur(image, (3, 3), 0.4)   # un peu de flou (compression du jeu)
        else:
            image = np.full_like(image, 35)
            image[::9] = 128
        _d = _t.perf_counter()
        r = moteur.traiter(image, t)
        duree += _t.perf_counter() - _d
        s = par_sit.setdefault(situation, {'n': 0, 'ok': 0, 'err': [], 'etats': {}})
        s['n'] += 1
        s['etats'][r.etat + ':' + (r.message or '')[:25]] = s['etats'].get(r.etat + ':' + (r.message or '')[:25], 0) + 1
        if situation == "mort_pote_passe":
            vrai = sc.calage.en_metres(*ancre)
        else:
            vrai = sc.calage.en_metres(*vrai_moi)
        pote_m = sc.calage.en_metres(tx, ty)
        total += 1
        if r.x is not None and r.etat in ("ok", "douteux", "fige"):
            err = float(np.hypot(r.x - vrai[0], r.y - vrai[1]))
            if r.etat == "ok":
                ok += 1
                erreurs.append(err)
                s['ok'] += 1
                s['err'].append(err)
            vraie_dist = float(np.hypot(vrai[0] - pote_m[0], vrai[1] - pote_m[1]))
            dist_moteur = float(np.hypot(r.x - pote_m[0], r.y - pote_m[1]))
            if vraie_dist > 10 and dist_moteur < 4:
                fausses += 1
            if err > 8:
                faux_loin += 1
    e = np.array(erreurs) if erreurs else np.array([0.0])
    for nom, s in par_sit.items():
        e2 = np.array(s['err']) if s['err'] else np.array([0.0])
        print(f"{nom:16s} n={s['n']:4d} ok={s['ok']/s['n']:.2f} err95={np.percentile(e2,95):.1f}", sorted(s['etats'].items(), key=lambda kv: -kv[1])[:4])
    print(f"temps moyen par image : {1000*duree/total:.0f} ms")
    return {"ok": ok / total, "erreur_mediane": float(np.median(e)), "erreur_95": float(np.percentile(e, 95)),
            "grosses_erreurs": faux_loin / total, "fausses_proximites": fausses / total, "images": total}


if __name__ == "__main__":
    g = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    print(jouer(g))
