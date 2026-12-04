"""Détection sur la grande carte (touche M), à partir de 3 vraies captures (Breeze, 1920x1200).

    python -m unittest discover tests -v
"""

import sys
import unittest
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.capture import decouper, lire_image  # noqa: E402
from proximite.detection import ModeleSol, detecter_joueurs  # noqa: E402
from proximite.grande_carte import detecter_cercles  # noqa: E402

CAPTURES = Path(__file__).resolve().parent / "captures"
ZONE = {"x": 620, "y": 275, "largeur": 665, "hauteur": 640}
# (fichier, position de l'icône dans la carte découpée, couleur d'équipe)
VERITE = [("breeze_grande_carte_1.webp", (402, 34), "cyan"),
          ("breeze_grande_carte_2.webp", (112, 226), "cyan"),
          ("breeze_grande_carte_3.webp", (310, 344), "rouge")]   # après « changer d'équipe »


@unittest.skipUnless((CAPTURES / "breeze_grande_carte_1.webp").exists(), "captures absentes")
class TestVraiesCaptures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cartes = [decouper(lire_image(CAPTURES / f), ZONE) for f, _, _ in VERITE]

    def verifier(self, carte, attendu, couleur, echelle=1.0):
        detections = detecter_cercles(carte)
        self.assertEqual(len(detections), 1, [(d.x / echelle, d.y / echelle) for d in detections])
        d = detections[0]
        self.assertLess(np.hypot(d.x / echelle - attendu[0], d.y / echelle - attendu[1]), 4)
        self.assertEqual(d.couleur, couleur)

    def test_une_icone_par_capture(self):
        """Les cercles du décor (pose du spike, pilier) et les portes colorées sont ignorés."""
        for carte, (fichier, attendu, couleur) in zip(self.cartes, VERITE):
            with self.subTest(fichier=fichier):
                self.verifier(carte, attendu, couleur)

    def test_autres_resolutions(self):
        """Écran plus petit ou plus grand : les tailles sont relatives à la carte."""
        for echelle in (0.75, 1.33, 2.0):
            for carte, (fichier, attendu, couleur) in zip(self.cartes, VERITE):
                with self.subTest(echelle=echelle, fichier=fichier):
                    agrandie = cv2.resize(carte, None, fx=echelle, fy=echelle,
                                          interpolation=cv2.INTER_AREA if echelle < 1 else cv2.INTER_CUBIC)
                    self.verifier(agrandie, attendu, couleur, echelle)

    def test_plusieurs_joueurs(self):
        """L'icône rouge recopiée à 6 autres endroits, dont deux presque collées."""
        source = self.cartes[2]
        carte = source.copy()
        icone = source[331:358, 297:324]
        fond = source[331:358, 337:364]          # le même sol, à côté, sans icône
        masque = np.abs(icone.astype(int) - fond.astype(int)).sum(axis=2) > 40
        cibles = [(150, 230), (500, 560), (530, 560), (250, 150), (600, 260), (60, 300)]
        for x, y in cibles:
            morceau = carte[y - 13:y + 14, x - 13:x + 14]
            morceau[masque] = icone[masque]
        detections = detecter_cercles(carte)
        attendues = cibles + [(310, 344)]
        self.assertEqual(len(detections), len(attendues))
        for x, y in attendues:
            self.assertTrue(any(np.hypot(d.x - x, d.y - y) < 5 for d in detections), (x, y))

    def test_pourquoi_pas_l_ancienne_methode(self):
        """La méthode de la minimap voit des dizaines de fausses icônes sur la grande carte."""
        modele = ModeleSol(*self.cartes[0].shape[1::-1])
        for carte in self.cartes:
            modele.ajouter(carte)
        fausses = sum(len(detecter_joueurs(carte, modele)) - 1 for carte in self.cartes)
        self.assertGreater(fausses, 10)


class TestSynthetique(unittest.TestCase):
    """Sur une carte dessinée : seuls les cercles « icône » sont gardés."""

    def setUp(self):
        self.carte = np.full((600, 600, 3), 70, np.uint8)              # sol gris foncé, comme le jeu
        rng = np.random.default_rng(1)
        # un « visage » : de grandes taches claires et sombres (pas du bruit fin)
        taches = rng.choice(np.array([25, 225], np.uint8), (4, 4, 3))
        self.portrait = cv2.resize(taches, (21, 21), interpolation=cv2.INTER_NEAREST)

    def icone(self, x, y, couleur_bgr):
        yy, xx = np.ogrid[-10:11, -10:11]
        dedans = np.hypot(xx, yy) <= 8
        morceau = self.carte[y - 10:y + 11, x - 10:x + 11]
        morceau[dedans] = self.portrait[dedans]
        cv2.circle(self.carte, (x, y), 9, couleur_bgr, 2, cv2.LINE_AA)

    def test_icones_et_decor(self):
        self.icone(100, 100, (60, 60, 230))                               # rouge
        self.icone(300, 300, (200, 190, 40))                              # turquoise
        cv2.circle(self.carte, (450, 150), 10, (230, 230, 230), 2)        # cercle du décor (blanc)
        cv2.circle(self.carte, (450, 150), 7, (30, 30, 30), -1)
        cv2.circle(self.carte, (150, 450), 10, (60, 60, 230), -1)         # aplat rouge, sans portrait
        detections = sorted(detecter_cercles(self.carte), key=lambda d: d.x)
        self.assertEqual([(round(d.x), round(d.y), d.couleur) for d in detections],
                         [(100, 100, "rouge"), (300, 300, "cyan")])

    def test_carte_vide(self):
        self.assertEqual(detecter_cercles(self.carte), [])


if __name__ == "__main__":
    unittest.main()
