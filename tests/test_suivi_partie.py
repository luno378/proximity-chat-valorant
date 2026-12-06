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

from proximite.suivi import Suivi, ecart_portraits  # noqa: E402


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


def colles_puis_separes(graine, ressemblance=0.5, s=None):
    """Deux coéquipiers se rejoignent, restent collés, puis repartent d'où ils venaient (la
    position prévue se trompe). Renvoie la part du temps où chacun a le bon nom, après."""
    rng, nrng = random.Random(graine), np.random.default_rng(graine)
    ta = nrng.dirichlet(np.full(108, 0.3))
    tb = ressemblance * ta + (1 - ressemblance) * nrng.dirichlet(np.full(108, 0.3))
    tete = lambda t: 0.7 * t + 0.3 * nrng.dirichlet(np.full(108, 0.3))
    a, b = [0.40, 0.50], [0.60, 0.50]
    s = s or Suivi()
    s.attribuer("A", D(*a, "cyan", portrait=tete(ta)))
    s.attribuer("B", D(*b, "cyan", portrait=tete(tb)))
    bons = total = 0
    for t in range(80):
        if t < 9:
            a[0] += 0.011; b[0] -= 0.011
        elif t >= 20:
            a[0] -= 0.011; b[0] += 0.011
        ecart = math.hypot(a[0] - b[0], a[1] - b[1])
        if ecart < 0.02:   # une seule icône, au portrait mélangé
            dets = [D(a[0] + rng.gauss(0, .002), a[1], "cyan", portrait=tete(0.6 * ta + 0.4 * tb))]
        else:
            m = 0.3 if ecart < 0.035 else 0.0
            dets = [D(a[0] + rng.gauss(0, .002), a[1] + rng.gauss(0, .002), "cyan", portrait=tete((1 - m) * ta + m * tb)),
                    D(b[0] + rng.gauss(0, .002), b[1] + rng.gauss(0, .002), "cyan", portrait=tete((1 - m) * tb + m * ta))]
        rng.shuffle(dets)
        s.mettre_a_jour(dets)
        if t >= 25:
            e = s.positions_estimees()
            total += 2
            bons += "A" in e and math.hypot(e["A"][0] - a[0], e["A"][1] - a[1]) < 0.03
            bons += "B" in e and math.hypot(e["B"][0] - b[0], e["B"][1] - b[1]) < 0.03
    return bons / total


class TestPerduEntenduPlusLongtemps(unittest.TestCase):
    """Un joueur perdu (pas mort) ne devient plus muet au bout de 10 s : sa voix reste à sa
    dernière position pendant ~1 min."""

    def test_perdu_garde_sa_voix(self):
        from proximite.suivi import GARDER_VOIX
        suivi = Suivi()
        suivi.attribuer("Luno", D(0.30, 0.50, "cyan"))
        for _ in range(suivi.oubli + 10):
            suivi.mettre_a_jour([D(0.80, 0.20, "rouge")])
        self.assertNotIn("Luno", suivi.positions_estimees())   # plus affiché « pas loin »...
        self.assertEqual(suivi.positions_voix()["Luno"], (0.30, 0.50))   # ... mais toujours entendu là
        for _ in range(GARDER_VOIX):
            suivi.mettre_a_jour([D(0.80, 0.20, "rouge")])
        self.assertNotIn("Luno", suivi.positions_voix())   # au bout d'une minute : plus de position

    def test_nom_deplace_n_a_plus_de_voix_ici(self):
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.5, 0.5, "cyan"))
        suivi.attribuer("Bob", D(0.5, 0.5, "cyan"))   # l'organisateur corrige : c'était Bob
        self.assertNotIn("Alice", suivi.positions_voix())


class TestMelangeApresContact(unittest.TestCase):
    """« Clove devient Skye » : deux coéquipiers trop collés, puis séparés."""

    def test_noms_remis_a_l_endroit(self):
        # Agents qui se ressemblent un peu : écart de portrait 0,37 à 0,48 (sous le seuil 0,6)
        for ressemblance in (0.3, 0.5):
            scores = [colles_puis_separes(g, ressemblance) for g in range(20)]
            with self.subTest(ressemblance=ressemblance):
                self.assertEqual(sum(x < 0.5 for x in scores), 0, scores)   # avant : 1 et 5 échanges sur 20

    def test_pas_d_echange_entre_joueurs_differents_qui_marchent_ensemble(self):
        """Deux agents différents, côte à côte longtemps : jamais échangés."""
        nrng = np.random.default_rng(3)
        ta, tb = nrng.dirichlet(np.full(108, 0.3)), nrng.dirichlet(np.full(108, 0.3))
        tete = lambda t: 0.7 * t + 0.3 * nrng.dirichlet(np.full(108, 0.3))
        s = Suivi()
        s.attribuer("A", D(0.3, 0.50, "cyan", portrait=tete(ta)))
        s.attribuer("B", D(0.3, 0.54, "cyan", portrait=tete(tb)))
        for t in range(200):
            x = 0.3 + 0.002 * t
            s.mettre_a_jour([D(x, 0.50, "cyan", portrait=tete(ta)), D(x, 0.54, "cyan", portrait=tete(tb))])
            self.assertEqual(s.echanges, [])
        self.assertLess(abs(s.pistes["A"].ny - 0.50), 0.01)

    def test_message_quand_les_noms_sont_remis(self):
        s = Suivi()
        nrng = np.random.default_rng(5)
        ta = nrng.dirichlet(np.full(108, 0.3))
        tb = 0.5 * ta + 0.5 * nrng.dirichlet(np.full(108, 0.3))   # agents qui se ressemblent
        self.assertLess(ecart_portraits(ta, tb), 0.6)              # (la position seule décide)
        s.attribuer("A", D(0.50, 0.5, "cyan", portrait=ta))
        s.attribuer("B", D(0.53, 0.5, "cyan", portrait=tb))
        vus_echanges = []
        for _ in range(5):   # l'icône de gauche a la tête de B, celle de droite celle de A
            s.mettre_a_jour([D(0.50, 0.5, "cyan", portrait=tb), D(0.56, 0.5, "cyan", portrait=ta)])
            vus_echanges += s.echanges
        self.assertEqual(vus_echanges, [("A", "B")])
        self.assertAlmostEqual(s.pistes["A"].nx, 0.56, places=2)


class TestObjetsPoses(unittest.TestCase):
    """Tourelle, caméra, piège... : une icône d'objet ne doit jamais prendre le nom d'un joueur."""

    def portraits(self, ecart_voulu):
        rng = np.random.default_rng(3)
        a, b = rng.dirichlet(np.full(108, 0.3)), rng.dirichlet(np.full(108, 0.3))
        meilleur = min((abs(ecart_portraits(a, m * a + (1 - m) * b) - ecart_voulu), m)
                       for m in np.linspace(0, 1, 201))[1]
        return a, meilleur * a + (1 - meilleur) * b

    def test_joueur_cache_ne_prend_pas_la_tourelle(self):
        # Le pire cas : la tourelle « ressemble » un peu à l'agent (écart entre 0,45 et 0,6)
        tete, tourelle = self.portraits(0.53)
        self.assertTrue(0.45 < ecart_portraits(tete, tourelle) < 0.6)
        suivi = Suivi()
        suivi.attribuer("Killjoy", D(0.50, 0.50, "cyan", portrait=tete))
        for _ in range(12):   # elle pose sa tourelle à côté et reste là
            vus = suivi.mettre_a_jour([D(0.50, 0.50, "cyan", portrait=tete),
                                       D(0.56, 0.50, "cyan", portrait=tourelle)])
            self.assertEqual(vus["Killjoy"], (0.50, 0.50))
        for _ in range(8):    # son icône disparaît (cachée, ratée) : la tourelle reste seule
            vus = suivi.mettre_a_jour([D(0.56, 0.50, "cyan", portrait=tourelle)])
            self.assertNotIn("Killjoy", vus)
        vus = suivi.mettre_a_jour([D(0.53, 0.51, "cyan", portrait=tete),
                                   D(0.56, 0.50, "cyan", portrait=tourelle)])
        self.assertEqual(vus["Killjoy"], (0.53, 0.51))   # retrouvée dès qu'elle réapparaît

    def test_joueur_place_sur_un_objet(self):
        # L'organisateur place un joueur sur une icône prise pour un objet : c'est lui qui décide
        suivi = Suivi()
        for _ in range(10):
            suivi.mettre_a_jour([D(0.3, 0.3, "rouge")])
        self.assertEqual(len(suivi.objets), 1)
        suivi.attribuer("Alice", D(0.3, 0.3, "rouge"))
        self.assertEqual(suivi.objets, [])
        self.assertIn("Alice", suivi.mettre_a_jour([D(0.302, 0.3, "rouge")]))

    def test_objets_oublies(self):
        suivi = Suivi()
        for k in range(100):   # beaucoup d'objets qui apparaissent et disparaissent
            suivi.mettre_a_jour([D(0.1 + 0.008 * k, 0.5, "rouge")])
        self.assertLessEqual(len(suivi.objets), 50)
        for _ in range(10):
            suivi.mettre_a_jour([])
        self.assertEqual(suivi.objets, [])


class TestPetitsCas(unittest.TestCase):
    def test_icone_jaune_ne_change_pas_l_equipe(self):
        # Le jaune (spike, joueur suivi) n'est pas une équipe : le joueur rouge reste rouge
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.5, 0.5, "rouge"))
        self.assertIn("Alice", suivi.mettre_a_jour([D(0.505, 0.5, "jaune")]))
        self.assertEqual(suivi.pistes["Alice"].couleur, "rouge")
        self.assertIn("Alice", suivi.mettre_a_jour([D(0.51, 0.5, "rouge")]))
        suivi.attribuer("Bob", D(0.2, 0.2, "jaune"))
        self.assertEqual(suivi.pistes["Bob"].couleur, "inconnue")

    def test_sept_joueurs_colles_rapide(self):
        # 7 joueurs collés et 10 icônes qui se disputent : la recherche doit rester rapide
        suivi = Suivi()
        for k in range(7):
            suivi.attribuer(f"J{k}", D(0.5 + 0.011 * k, 0.5, "rouge"))
        icones = [D(0.5 + 0.007 * k, 0.501, "rouge") for k in range(10)]
        debut = time.perf_counter()
        vus = suivi.mettre_a_jour(icones)
        self.assertLess(time.perf_counter() - debut, 0.3)
        self.assertEqual(len(vus), 7)


if __name__ == "__main__":
    unittest.main()
