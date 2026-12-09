"""Prototype « minimap centrée sur le joueur » : le recaleur retrouve la position."""

import unittest

import cv2
import numpy as np

from logiciel.recalage import Recaleur, decouper_disque


def fausse_carte(graine=3, taille=400):
    """Carte de test : couloirs et salles (sol = 1) sur fond vide (0), sans symétrie."""
    rng = np.random.default_rng(graine)
    carte = np.zeros((taille, taille), np.float32)
    for _ in range(30):
        x, y = rng.integers(20, taille - 80, 2)
        l, h = rng.integers(15, 90, 2)
        carte[y:y + h, x:x + l] = 1.0
    return carte


class TestRecalageCentre(unittest.TestCase):
    def setUp(self):
        self.freq = fausse_carte()
        self.signee = np.where(self.freq > 0.5, 1.0, -1.0).astype(np.float32)

    def fenetre(self, x, y, cote_ref, echelle, angle=0.0):
        grand = int(cote_ref * 1.5) | 1
        morceau = decouper_disque(self.signee, x, y, grand)
        morceau[morceau == 0] = -1.0           # hors carte : pas du sol
        if angle:
            rot = cv2.getRotationMatrix2D(((grand - 1) / 2, (grand - 1) / 2), angle, 1.0)
            morceau = cv2.warpAffine(morceau, rot, (grand, grand), borderValue=-1.0)
        petit = cv2.resize(morceau, None, fx=echelle, fy=echelle, interpolation=cv2.INTER_AREA)
        cote = int(cote_ref * echelle)
        return decouper_disque(petit, (petit.shape[1] - 1) / 2, (petit.shape[0] - 1) / 2, cote), cote

    def test_position_sans_a_priori(self):
        for x, y in ((120, 150), (250, 220), (90, 300)):
            fen, cote = self.fenetre(x, y, 160, 0.75)
            r = Recaleur(self.freq, 0.75, cote).recaler(fen)
            self.assertLess(np.hypot(r["x"] - x, r["y"] - y), 3.0, (x, y, r))
            self.assertGreater(r["marge"], 0.05)

    def test_rotation(self):
        fen, cote = self.fenetre(200, 180, 160, 0.75, angle=40)
        r = Recaleur(self.freq, 0.75, cote).recaler(fen, angles=tuple(range(-60, 0, 2)))
        self.assertLess(np.hypot(r["x"] - 200, r["y"] - 180), 3.0, r)
        self.assertAlmostEqual(r["angle"], -40, delta=2)

    def test_suivi_reste_pres(self):
        fen, cote = self.fenetre(250, 220, 160, 0.75)
        r = Recaleur(self.freq, 0.75, cote).recaler(fen, autour=(240, 230), rayon=30)
        self.assertLess(np.hypot(r["x"] - 250, r["y"] - 220), 3.0, r)

    def test_morceau_vide_marge_nulle(self):
        """Écran sans carte (menu) : pas de place nettement meilleure qu'une autre."""
        vide = -np.ones((120, 120), np.float32)
        r = Recaleur(self.freq, 0.75, 120).recaler(vide)
        self.assertLess(r["marge"], 0.05, r)


if __name__ == "__main__":
    unittest.main()
