"""Capture de la seule fenêtre Valorant (avec un faux Windows : pas besoin du jeu)."""

import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.capture import SourceFenetre  # noqa: E402


class FauxWindows:
    def __init__(self, image=None, reduite=False, presente=True):
        self.image, self.est_reduite, self.presente = image, reduite, presente
        self.recherches = 0

    def taille_ecran(self):
        return (1920, 1200)

    def chercher(self, titre):
        self.recherches += 1
        return 42 if self.presente else None

    def existe(self, fenetre):
        return self.presente

    def reduite(self, fenetre):
        return self.est_reduite

    def capturer(self, fenetre):
        return self.image


class TestSourceFenetre(unittest.TestCase):
    def test_capture_et_zone(self):
        image = np.zeros((1200, 1920, 3), np.uint8)
        image[275:915, 620:1285] = 200                     # la carte
        source = SourceFenetre(api=FauxWindows(image))
        self.assertEqual(source.resolution(), (1920, 1200))
        carte = source.minimap({"x": 620, "y": 275, "largeur": 665, "hauteur": 640})
        self.assertEqual(carte.shape, (640, 665, 3))
        self.assertTrue((carte == 200).all())

    def test_fenetre_plus_petite_remise_a_la_taille_de_calibration(self):
        image = np.full((600, 960, 3), 90, np.uint8)       # jeu en fenêtre, moitié de l'écran
        source = SourceFenetre((1920, 1200), api=FauxWindows(image))
        self.assertEqual(source.image_complete().shape, (1200, 1920, 3))

    def test_jeu_reduit_image_noire_et_un_seul_message(self):
        source = SourceFenetre(api=FauxWindows(np.ones((1200, 1920, 3), np.uint8), reduite=True))
        with redirect_stdout(io.StringIO()) as sortie:
            for _ in range(5):
                image = source.image_complete()
        self.assertEqual(image.max(), 0)
        self.assertEqual(sortie.getvalue().count("réduit"), 1)

    def test_jeu_absent_puis_lance(self):
        api = FauxWindows(np.full((1200, 1920, 3), 7, np.uint8), presente=False)
        source = SourceFenetre(api=api)
        with redirect_stdout(io.StringIO()) as sortie:
            self.assertEqual(source.image_complete().max(), 0)
            api.presente = True                             # le joueur lance Valorant
            self.assertEqual(source.image_complete().max(), 7)
        self.assertIn("introuvable", sortie.getvalue())
        self.assertIn("retrouvée", sortie.getvalue())


@unittest.skipUnless(sys.platform == "win32", "Windows seulement")
class TestVraiWindows(unittest.TestCase):
    def test_appels_windows_sans_erreur(self):
        source = SourceFenetre(titre="fenetre-qui-n-existe-pas-1234")
        with redirect_stdout(io.StringIO()):
            image = source.image_complete()
        self.assertEqual(image.shape[2], 3)
        self.assertEqual(image.max(), 0)


class TestJeuPasEncoreLance(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows seulement")
    def test_on_attend_la_fenetre_au_lieu_de_l_ecran(self):
        import io
        from contextlib import redirect_stdout
        from proximite.capture import SourceFenetre, source_jeu
        with redirect_stdout(io.StringIO()):
            source = source_jeu()
        self.assertIsInstance(source, SourceFenetre)   # jamais l'écran entier par défaut


if __name__ == "__main__":
    unittest.main()
