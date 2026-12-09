"""Moteur de position du logiciel joueur : états, suivi, sauts, carte perdue."""

import unittest

import cv2
import numpy as np

from logiciel.moteur import CONFIRMER_SAUT, FIGE, MoteurPosition
from logiciel.recalage import Recaleur, decouper_disque
from tests.test_recalage_centre import fausse_carte

ECHELLE = 0.75
COTE_REF = 160
MPP = 0.2   # mètres par pixel de la fausse carte


class TestMoteurPosition(unittest.TestCase):
    def setUp(self):
        self.freq = fausse_carte()
        self.signee = np.where(self.freq > 0.5, 1.0, -1.0).astype(np.float32)
        self.cote = int(COTE_REF * ECHELLE)
        self.moteur = MoteurPosition(Recaleur(self.freq, ECHELLE, self.cote), MPP)

    def disque(self, x, y):
        grand = COTE_REF + 3
        morceau = decouper_disque(self.signee, x, y, grand)
        morceau[morceau == 0] = -1.0
        petit = cv2.resize(morceau, None, fx=ECHELLE, fy=ECHELLE, interpolation=cv2.INTER_AREA)
        return decouper_disque(petit, (petit.shape[1] - 1) / 2, (petit.shape[0] - 1) / 2, self.cote)

    def vide(self):
        return -np.ones((self.cote, self.cote), np.float32)

    def assertPres(self, r, x, y, tol=0.8):
        self.assertIsNotNone(r.x, r)
        self.assertLess(np.hypot(r.x - x * MPP, r.y - y * MPP), tol, r)

    def test_marche_puis_suivi(self):
        t = 0.0
        for k in range(12):
            x, y = 120 + 4 * k, 150
            r = self.moteur.traiter(self.disque(x, y), t)
            self.assertEqual(r.etat, "ok", (k, r))
            self.assertPres(r, x, y)
            t += 0.25

    def test_carte_perdue_figee_puis_loin_puis_retrouvee(self):
        self.moteur.traiter(self.disque(250, 220), 0.0)
        r = self.moteur.traiter(self.vide(), 1.0)
        self.assertEqual(r.etat, "fige")
        self.assertPres(r, 250, 220)                       # ancienne position gardée
        r = self.moteur.traiter(self.vide(), FIGE + 0.5)
        self.assertEqual(r.etat, "loin")
        self.assertIsNone(r.x)
        r = self.moteur.traiter(self.disque(120, 150), FIGE + 1.0)   # retour en jeu ailleurs
        self.assertEqual(r.etat, "ok")                     # pas besoin de confirmer après « loin »
        self.assertPres(r, 120, 150)

    def test_saut_confirme(self):
        self.moteur.traiter(self.disque(250, 220), 0.0)
        etats = []
        for k in range(CONFIRMER_SAUT):
            r = self.moteur.traiter(self.disque(90, 300), 0.25 * (k + 1))
            etats.append(r.etat)
        self.assertEqual(etats[:-1], ["douteux"] * (CONFIRMER_SAUT - 1))
        self.assertEqual(r.etat, "ok")
        self.assertPres(r, 90, 300)

    def test_une_image_trompeuse_ne_fait_pas_sauter(self):
        self.moteur.traiter(self.disque(250, 220), 0.0)
        r = self.moteur.traiter(self.disque(90, 300), 0.25)       # une seule image ailleurs
        self.assertNotEqual(r.etat, "ok")
        self.assertPres(r, 250, 220)                               # on garde l'ancienne position
        r = self.moteur.traiter(self.disque(251, 220), 0.5)        # et le suivi reprend
        self.assertEqual(r.etat, "ok")
        self.assertPres(r, 251, 220)

    def test_demarrage_sans_carte(self):
        r = self.moteur.traiter(self.vide(), 0.0)
        self.assertEqual(r.etat, "cherche")
        self.assertIsNone(r.x)


if __name__ == "__main__":
    unittest.main()
