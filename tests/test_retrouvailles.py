"""Joueurs perdus puis retrouvés : morts, nouvelle manche (téléporté au spawn), changement d'équipe.

C'est ce qui ratait dans la partie à 4 : dès que quelqu'un mourait ou changeait d'équipe, le
programme ne le retrouvait plus (ou mettait son nom sur l'icône d'un autre).
"""

import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.controle import Controle  # noqa: E402
from proximite.suivi import ELAN, Suivi, ecart_portraits  # noqa: E402


@dataclass
class D:
    nx: float
    ny: float
    couleur: str
    direction: float | None = None
    portrait: object = None


class Tetes:
    """Un « visage » d'agent par joueur ; chaque capture le voit un peu différemment."""

    def __init__(self, noms, graine=1):
        self.rng = np.random.default_rng(graine)
        self.ref = {n: self.rng.dirichlet(np.full(108, 0.3)) for n in noms}

    def __call__(self, nom):
        return 0.85 * self.ref[nom] + 0.15 * self.rng.dirichlet(np.full(108, 0.3))


class TestRetrouvailles(unittest.TestCase):
    def setUp(self):
        self.tete = Tetes(["Alice", "Bob", "Chloe", "Inconnu"])
        self.suivi = Suivi()

    def icone(self, nom, x, y, couleur):
        return D(x, y, couleur, portrait=self.tete(nom))

    def apprendre(self, positions, fois=5):
        """Place les joueurs et les fait voir quelques captures (le portrait s'apprend)."""
        for nom, (x, y, c) in positions.items():
            self.suivi.attribuer(nom, self.icone(nom, x, y, c))
        for _ in range(fois):
            self.suivi.mettre_a_jour([self.icone(n, x, y, c) for n, (x, y, c) in positions.items()])

    def test_les_portraits_de_test_ressemblent_au_vrai_jeu(self):
        # même agent ~0,2-0,5, agents différents 0,6+ (comme mesuré sur de vraies captures)
        meme = ecart_portraits(self.tete("Alice"), self.tete("Alice"))
        autre = ecart_portraits(self.tete("Alice"), self.tete("Bob"))
        self.assertLess(meme, 0.5)
        self.assertGreater(autre, 0.6)

    def test_nouvelle_manche_teleporte_au_spawn(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan")})
        for _ in range(20):                       # mort / disparue
            self.suivi.mettre_a_jour([])
        vus = {}
        for _ in range(6):                        # réapparaît à l'autre bout de la carte
            vus = self.suivi.mettre_a_jour([self.icone("Alice", 0.85, 0.15, "cyan")])
        self.assertEqual(vus.get("Alice"), (0.85, 0.15))

    def test_changement_d_equipe(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan")})
        for _ in range(ELAN + 2):
            self.suivi.mettre_a_jour([])
        for _ in range(6):                        # mi-temps : elle est rouge, de l'autre côté
            vus = self.suivi.mettre_a_jour([self.icone("Alice", 0.75, 0.80, "rouge")])
        self.assertIn("Alice", vus)
        self.assertEqual(self.suivi.pistes["Alice"].couleur, "rouge")

    def test_deux_perdus_deux_icones_les_bons_noms(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan"), "Bob": (0.35, 0.30, "cyan")})
        for _ in range(20):
            self.suivi.mettre_a_jour([])
        for _ in range(6):                        # au spawn, dans l'autre ordre
            vus = self.suivi.mettre_a_jour([self.icone("Bob", 0.80, 0.80, "cyan"),
                                            self.icone("Alice", 0.85, 0.80, "cyan")])
        self.assertEqual(vus, {"Bob": (0.80, 0.80), "Alice": (0.85, 0.80)})

    def test_un_autre_agent_ne_prend_pas_son_nom(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan")})
        for _ in range(20):
            self.suivi.mettre_a_jour([])
        for _ in range(10):
            vus = self.suivi.mettre_a_jour([self.icone("Inconnu", 0.80, 0.80, "cyan")])
        self.assertNotIn("Alice", vus)

    def test_mort_ne_vole_pas_l_icone_d_un_coequipier(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan"), "Bob": (0.50, 0.30, "cyan")})
        bob_x = 0.50
        for _ in range(30):                       # Alice morte ; Bob passe pile où elle est tombée
            bob_x = max(0.30, bob_x - 0.01)
            vus = self.suivi.mettre_a_jour([self.icone("Bob", bob_x, 0.30, "cyan")], morts=["alice"])
            self.assertNotIn("Alice", vus)
            self.assertIn("Bob", vus)

    def test_mauvais_placement_corrige_sans_rien_effacer(self):
        self.apprendre({"Alice": (0.30, 0.30, "cyan")})
        # Le suivi s'est trompé : « Alice » est sur l'icône de Bob, la vraie Alice est ailleurs
        self.suivi.pistes["Alice"].nx, self.suivi.pistes["Alice"].ny = 0.70, 0.70
        self.suivi.attribuer("Bob", self.icone("Bob", 0.70, 0.70, "cyan"))   # l'organisateur corrige
        self.assertIn("Alice", self.suivi.pistes)                              # Alice n'est pas effacée
        for _ in range(8):                        # ... et elle est retrouvée sur sa vraie icône
            vus = self.suivi.mettre_a_jour([self.icone("Alice", 0.30, 0.30, "cyan"),
                                            self.icone("Bob", 0.70, 0.70, "cyan")])
        self.assertEqual(vus, {"Alice": (0.30, 0.30), "Bob": (0.70, 0.70)})


    def test_couleur_mal_lue_sur_un_cone(self):
        # Vu en vraie partie : l'icône cyan d'un joueur immobile sur un cône turquoise est lue
        # rouge une capture sur deux. Il ne doit ni disparaître, ni changer d'équipe.
        self.apprendre({"Alice": (0.58, 0.10, "cyan")})
        for k in range(20):
            vus = self.suivi.mettre_a_jour([self.icone("Alice", 0.58, 0.10, "rouge" if k % 2 else "cyan")])
            self.assertIn("Alice", vus)
        self.assertEqual(self.suivi.pistes["Alice"].couleur, "cyan")


class TestMortsEtManches(unittest.TestCase):
    """Le suivi et les croix ensemble, comme dans observateur.py."""

    def setUp(self):
        self.tete = Tetes(["Alice", "Bob"], graine=3)
        self.suivi = Suivi()
        self.controle = Controle(["Alice", "Bob"])
        self.icone = lambda n, x, y, c: D(x, y, c, portrait=self.tete(n))

    def capture(self, icones, croix=()):
        morts = [n for n, e in self.controle.instantane()["etats"].items() if e == "mort"]
        vus = self.suivi.mettre_a_jour(icones, morts)
        return vus, self.controle.morts_vues([D(x, y, c) for x, y, c in croix], self.suivi.pistes, vus)

    def test_croix_au_dernier_endroit_vu_puis_nouvelle_manche(self):
        self.suivi.attribuer("Alice", self.icone("Alice", 0.40, 0.40, "cyan"))
        self.suivi.attribuer("Bob", self.icone("Bob", 0.60, 0.40, "cyan"))
        x = 0.40
        for _ in range(5):                        # Alice court vers la droite
            x += 0.01
            self.capture([self.icone("Alice", x, 0.40, "cyan"), self.icone("Bob", 0.60, 0.40, "cyan")])
        # Elle meurt : plus d'icône, et la croix n'apparaît qu'un peu après, là où elle est tombée
        for _ in range(3):
            self.capture([self.icone("Bob", 0.60, 0.40, "cyan")])
        for _ in range(4):   # mort confirmée si on ne la revoit pas pendant ~1 s
            self.capture([self.icone("Bob", 0.60, 0.40, "cyan")], croix=[(x, 0.40, "cyan")])
        self.assertEqual(self.controle.etats, {"Alice": "mort", "Bob": "vivant"})
        # La croix reste ; Bob se promène dessus : il ne devient pas Alice, Alice ne revient pas
        for k in range(20):
            vus, _ = self.capture([self.icone("Bob", 0.60 - 0.01 * k, 0.40, "cyan")], croix=[(x, 0.40, "cyan")])
            self.assertNotIn("Alice", vus)
        # Nouvelle manche : plus de croix ; 10 s plus tard Alice est vivante, et retrouvée au spawn
        messages = []
        for _ in range(45):
            messages += self.capture([self.icone("Bob", 0.20, 0.80, "cyan")])[1]
        self.assertEqual(self.controle.etats["Alice"], "vivant")
        self.assertTrue(any("nouvelle manche" in m for m in messages))
        for _ in range(6):
            vus, _ = self.capture([self.icone("Bob", 0.20, 0.80, "cyan"), self.icone("Alice", 0.25, 0.80, "cyan")])
        self.assertEqual(vus.get("Alice"), (0.25, 0.80))
        self.assertEqual(vus.get("Bob"), (0.20, 0.80))


if __name__ == "__main__":
    unittest.main()
