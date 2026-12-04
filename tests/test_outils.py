"""Tests du simulateur, du réglage des couleurs et de la classification par couleur.

    python -m unittest discover tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import proximite.config as config  # noqa: E402
from proximite.detection import ModeleSol, detecter_joueurs  # noqa: E402
from regler_couleurs import echantillonner, plages_autour, teinte_mediane  # noqa: E402
from simulateur import TAILLE, Simulateur, fabriquer_fond  # noqa: E402
from test_proximite import fausse_minimap  # noqa: E402


def icone(image, x, y, teinte_anneau, portrait_bgr=(60, 90, 170)):
    """Comme une vraie icône : un GRAND portrait et un anneau d'équipe FIN autour."""
    couleur = cv2.cvtColor(np.uint8([[[teinte_anneau, 230, 230]]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
    cv2.circle(image, (x, y), 10, couleur, 2)
    cv2.circle(image, (x, y), 8, portrait_bgr, -1)


class TestCouleurs(unittest.TestCase):
    def setUp(self):
        self.carte = fausse_minimap(300)
        self.modele = ModeleSol(300, 300)
        self.modele.ajouter(self.carte)

    def test_portrait_ne_change_pas_l_equipe(self):
        for anneau, portrait, attendu in ((95, (30, 30, 220), "cyan"), (2, (220, 220, 30), "rouge")):
            with self.subTest(attendu=attendu):
                image = self.carte.copy()
                icone(image, 120, 65, anneau, portrait)
                self.assertEqual([d.couleur for d in detecter_joueurs(image, self.modele)], [attendu])

    def test_couleurs_personnalisees(self):
        image = self.carte.copy()
        icone(image, 70, 65, 60)     # vert
        icone(image, 190, 175, 140)  # violet
        couleurs = {"vert": plages_autour(teinte_mediane(echantillonner(image, 70, 65))),
                    "violet": plages_autour(teinte_mediane(echantillonner(image, 190, 175)))}
        detections = detecter_joueurs(image, self.modele, couleurs, list(couleurs))
        self.assertEqual(sorted(d.couleur for d in detections), ["vert", "violet"])

    def test_teinte_mediane_circulaire(self):
        self.assertAlmostEqual(teinte_mediane(np.array([60, 61, 59, 60, 120])), 60, delta=1)
        # Du rouge des deux côtés de 0/180 : la moyenne naïve donnerait ~90 (cyan !)
        rouge = teinte_mediane(np.array([1, 2, 178, 179, 0, 177, 3]))
        self.assertTrue(rouge <= 4 or rouge >= 176, rouge)

    def test_plages(self):
        self.assertEqual(plages_autour(60, 8), [(52, 68)])
        self.assertEqual(plages_autour(3, 8), [(0, 11), (175, 180)])
        self.assertEqual(plages_autour(176, 8), [(0, 4), (168, 180)])

    def test_sauver_charger(self):
        ancien = (config.DOSSIER_CONFIG, config.FICHIER_COULEURS)
        with tempfile.TemporaryDirectory() as dossier:
            config.DOSSIER_CONFIG = Path(dossier)
            config.FICHIER_COULEURS = Path(dossier) / "couleurs.json"
            try:
                self.assertEqual(config.charger_couleurs(), (None, None))
                config.sauver_couleurs({"rouge": [(0, 8), (172, 180)], "jaune": [(20, 35)]}, ["rouge"])
                self.assertEqual(config.charger_couleurs(),
                                 ({"rouge": [(0, 8), (172, 180)], "jaune": [(20, 35)]}, ["rouge"]))
            finally:
                config.DOSSIER_CONFIG, config.FICHIER_COULEURS = ancien


class TestSimulateur(unittest.TestCase):
    def setUp(self):
        self.sim = Simulateur(["Alice", "Bob"], fabriquer_fond(None), (6, 24), 120)

    def test_glisser(self):
        ax, ay = self.sim.positions["Alice"]
        self.sim.souris(cv2.EVENT_LBUTTONDOWN, int(ax * TAILLE), int(ay * TAILLE), 0, None)
        self.sim.souris(cv2.EVENT_MOUSEMOVE, 300, 150, 0, None)
        self.sim.souris(cv2.EVENT_LBUTTONUP, 0, 0, 0, None)
        self.assertEqual(self.sim.positions["Alice"], (0.5, 0.25))
        self.sim.souris(cv2.EVENT_MOUSEMOVE, 10, 10, 0, None)  # relâché : ne bouge plus
        self.assertEqual(self.sim.positions["Alice"], (0.5, 0.25))

    def test_cacher(self):
        bx, by = self.sim.positions["Bob"]
        self.sim.souris(cv2.EVENT_RBUTTONDOWN, int(bx * TAILLE), int(by * TAILLE), 0, None)
        self.assertEqual(set(self.sim.visibles()), {"Alice"})
        self.sim.souris(cv2.EVENT_RBUTTONDOWN, int(bx * TAILLE), int(by * TAILLE), 0, None)
        self.assertEqual(set(self.sim.visibles()), {"Alice", "Bob"})

    def test_balade_reste_sur_la_carte(self):
        self.sim.balade = True
        for _ in range(2000):
            self.sim.avancer(0.1)
        for x, y in self.sim.positions.values():
            self.assertTrue(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0)

    def test_dessin(self):
        vue = self.sim.dessiner(2)
        self.assertEqual(vue.shape, (TAILLE, TAILLE, 3))


if __name__ == "__main__":
    unittest.main()
