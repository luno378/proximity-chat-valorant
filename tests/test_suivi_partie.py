"""Une partie simulée : joueurs qui marchent, se croisent, se collent, icônes ratées, fausses icônes.

Le suivi doit garder le bon nom sur la bonne icône (grâce à la position prévue ET au portrait
de l'agent), et garder une position « pas loin » pour un joueur qu'on ne voit plus.
"""

import math
import random
import sys
import time
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.suivi import Suivi  # noqa: E402


@dataclass
class D:
    nx: float
    ny: float
    couleur: str
    direction: float | None = None
    portrait: object = None


def partie(graine, n=4, captures=300, ratees=0.12, fausses=0.08, portraits=True):
    """Renvoie la part du temps où chaque joueur est placé à moins de 5 m de sa vraie position."""
    rng, nrng = random.Random(graine), np.random.default_rng(graine)
    joueurs = {f"J{k}": [0.45 + 0.03 * k, 0.5, rng.uniform(0, 6.28), "rouge" if k % 2 else "cyan"]
               for k in range(n)}
    tetes = {nom: nrng.dirichlet(np.full(108, 0.3)) for nom in joueurs}

    def tete(nom):   # le portrait vu change un peu d'une capture à l'autre
        return 0.7 * tetes[nom] + 0.3 * nrng.dirichlet(np.full(108, 0.3)) if portraits else None

    suivi = Suivi()
    for nom, (x, y, _, couleur) in joueurs.items():
        suivi.attribuer(nom, D(x, y, couleur, portrait=tete(nom)))
    bons = total = 0
    for t in range(captures):
        for numero, j in enumerate(joueurs.values()):   # ~5 m/s, s'arrête parfois, tourne
            if rng.random() < 0.05:
                j[2] += rng.uniform(-2, 2)
            vitesse = 0 if (t // 40 + numero) % 5 == 0 else 0.011
            j[0] += math.cos(j[2]) * vitesse
            j[1] += math.sin(j[2]) * vitesse
            if not (0.1 < j[0] < 0.9 and 0.1 < j[1] < 0.9):
                j[2] += math.pi
                j[0], j[1] = min(0.9, max(0.1, j[0])), min(0.9, max(0.1, j[1]))
        detections, caches, noms = [], set(), list(joueurs)
        for i, a in enumerate(noms):
            if a in caches:
                continue
            for b in noms[i + 1:]:            # collés : une seule icône visible
                if math.hypot(joueurs[a][0] - joueurs[b][0], joueurs[a][1] - joueurs[b][1]) < 0.02:
                    caches.add(b)
            if rng.random() < ratees:
                continue
            detections.append(D(joueurs[a][0] + rng.gauss(0, 0.002), joueurs[a][1] + rng.gauss(0, 0.002),
                                joueurs[a][3], portrait=tete(a)))
        if rng.random() < fausses:
            detections.append(D(rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.9), rng.choice(["rouge", "cyan"]),
                                portrait=nrng.dirichlet(np.full(108, 0.3)) if portraits else None))
        rng.shuffle(detections)
        suivi.mettre_a_jour(detections)
        estimees = suivi.positions_estimees()
        for nom, j in joueurs.items():
            total += 1
            bons += nom in estimees and math.hypot(estimees[nom][0] - j[0], estimees[nom][1] - j[1]) < 0.04
    return bons / total


class TestPartieSimulee(unittest.TestCase):
    def test_quatre_joueurs(self):
        scores = [partie(g) for g in range(6)]
        self.assertGreater(sum(scores) / len(scores), 0.93, scores)

    def test_six_joueurs(self):
        scores = [partie(g, n=6) for g in range(4)]
        self.assertGreater(sum(scores) / len(scores), 0.90, scores)

    def test_huit_joueurs(self):
        """Partie à 8 (minimum visé) : mesuré 99,8 % en moyenne."""
        scores = [partie(g, n=8) for g in range(4)]
        self.assertGreater(sum(scores) / len(scores), 0.95, scores)

    def test_le_portrait_aide(self):
        avec = sum(partie(g, n=6) for g in range(4))
        sans = sum(partie(g, n=6, portraits=False) for g in range(4))
        self.assertGreater(avec, sans)

    def test_assez_rapide_a_dix(self):
        debut = time.perf_counter()
        partie(0, n=10, captures=100)
        self.assertLess((time.perf_counter() - debut) / 100, 0.02)   # < 20 ms par capture


class TestPasLoin(unittest.TestCase):
    def test_perdu_reste_pas_loin_puis_retrouve(self):
        suivi = Suivi()
        suivi.attribuer("Luno", D(0.30, 0.50, "cyan"))
        for k in range(1, 6):                     # il marche vers la droite
            suivi.mettre_a_jour([D(0.30 + 0.01 * k, 0.50, "cyan")])
        for _ in range(3):                        # plus vu (fumée...) : il continue sur sa lancée
            self.assertEqual(suivi.mettre_a_jour([]), {})
        x, _ = suivi.positions_estimees()["Luno"]
        self.assertAlmostEqual(x, 0.38, delta=0.01)
        for _ in range(20):                       # longtemps : il reste là (pas d'élan infini)
            suivi.mettre_a_jour([])
        self.assertIn("Luno", suivi.positions_estimees())
        self.assertLess(suivi.positions_estimees()["Luno"][0], 0.41)
        # Une fausse icône au bout de la carte n'est pas lui ; sa vraie icône, un peu plus loin, oui
        self.assertEqual(suivi.mettre_a_jour([D(0.90, 0.10, "cyan")]), {})
        suivi.mettre_a_jour([D(0.45, 0.52, "cyan"), D(0.90, 0.10, "cyan")])
        vus = suivi.mettre_a_jour([D(0.46, 0.52, "cyan"), D(0.90, 0.10, "cyan")])
        self.assertIn("Luno", vus)
        self.assertAlmostEqual(vus["Luno"][0], 0.46)

    def test_cache_sous_un_coequipier_marche_avec_lui(self):
        suivi = Suivi()
        suivi.attribuer("Luno", D(0.50, 0.50, "cyan"))
        suivi.attribuer("Ami", D(0.51, 0.50, "cyan"))
        suivi.mettre_a_jour([D(0.50, 0.50, "cyan"), D(0.51, 0.50, "cyan")])
        for k in range(1, 10):                    # collés : une seule icône, ils marchent ensemble
            suivi.mettre_a_jour([D(0.51, 0.50 + 0.01 * k, "cyan")])
        estimees = suivi.positions_estimees()
        self.assertAlmostEqual(estimees["Luno"][1], 0.59, delta=0.02)
        self.assertAlmostEqual(estimees["Ami"][1], 0.59, delta=0.02)


if __name__ == "__main__":
    unittest.main()
