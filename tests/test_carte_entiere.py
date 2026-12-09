"""Prototype « minimap entière fixe » : retrouver SON icône (anneau jaune) sur la minimap."""

import unittest

import cv2
import numpy as np

from prototype.carte_entiere import trouver_icone


def couleur_hsv(h, s, v):
    return tuple(int(c) for c in cv2.cvtColor(np.uint8([[[h, s, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


JAUNE_PALE = couleur_hsv(30, 91, 225)      # anneau mesuré sur les vraies captures
SOL = (128, 128, 128)


def fausse_minimap(icone=(120, 80), tache=None):
    image = np.full((200, 200, 3), SOL, np.uint8)
    if tache is not None:                   # décor jaune vu par transparence (bois, feuilles)
        cv2.circle(image, tache, 30, couleur_hsv(32, 140, 210), -1)
    if icone is not None:
        cv2.circle(image, icone, 8, JAUNE_PALE, 2)
        cv2.circle(image, icone, 6, (40, 60, 150), -1)        # le portrait
    return image


class TestIconeJoueur(unittest.TestCase):
    def test_trouve_le_centre(self):
        x, y, score, second = trouver_icone(fausse_minimap())
        self.assertLess(np.hypot(x - 120, y - 80), 1.0)
        self.assertGreater(score, 0.5)
        self.assertLess(second, 0.1)

    def test_grande_tache_jaune_pas_prise_pour_l_icone(self):
        x, y, score, second = trouver_icone(fausse_minimap(tache=(50, 150)))
        self.assertLess(np.hypot(x - 120, y - 80), 1.0)
        self.assertLess(second, 0.5 * score)

    def test_pas_d_icone(self):
        _, _, score, _ = trouver_icone(fausse_minimap(icone=None, tache=(50, 150)))
        self.assertLess(score, 0.30)

    def test_icone_hors_du_sol_ignoree(self):
        sol = np.ones((200, 200), np.uint8)
        sol[50:110, 90:150] = 0                 # l'icône n'est pas sur un endroit où l'on peut marcher
        _, _, score, _ = trouver_icone(fausse_minimap(), centres_possibles=sol)
        self.assertLess(score, 0.30)


if __name__ == "__main__":
    unittest.main()
