"""Tests de la partie Mumble : suivi des joueurs, réseau, mémoire partagée, programme joueur.

    python -m unittest discover tests -v
"""

import ctypes
import math
import mmap
import sys
import time
import unittest
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from joueur import NORD, Orientation, PositionJoueur  # noqa: E402
from proximite.mumble_link import POSITION_LOIN, est_loin, position_loin, LinkedMem, MumbleLink, vers_metres  # noqa: E402
from proximite.reseau import ClientPositions, ServeurPositions  # noqa: E402
from proximite.suivi import Suivi  # noqa: E402


@dataclass
class D:  # une détection minimale
    nx: float
    ny: float
    couleur: str = "rouge"


def attendre(condition, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.02)
    return False


class TestSuivi(unittest.TestCase):
    def test_suit_un_joueur_qui_bouge(self):
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.1, 0.1))
        for k in range(1, 20):
            vus = suivi.mettre_a_jour([D(0.1 + 0.02 * k, 0.1)])
            self.assertIn("Alice", vus)
        self.assertAlmostEqual(vus["Alice"][0], 0.48)

    def test_deux_joueurs_qui_se_croisent_de_pres(self):
        """Deux joueurs sur la même ligne, en sens inverse : les noms ne s'échangent pas."""
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.2, 0.50))
        suivi.attribuer("Bob", D(0.8, 0.52))
        for k in range(1, 31):
            a, b = 0.2 + 0.02 * k, 0.8 - 0.02 * k
            vus = suivi.mettre_a_jour([D(b, 0.52), D(a, 0.50)])  # ordre mélangé exprès
            self.assertAlmostEqual(vus["Alice"][0], a, msg=f"étape {k}")
            self.assertAlmostEqual(vus["Bob"][0], b, msg=f"étape {k}")

    def test_couleur_respectee(self):
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.5, 0.5, "rouge"))
        vus = suivi.mettre_a_jour([D(0.51, 0.5, "cyan")])
        self.assertNotIn("Alice", vus)
        self.assertEqual(len(suivi.sans_nom), 1)

    def test_saut_impossible_refuse_puis_retrouve(self):
        suivi = Suivi(deplacement_max=0.05)
        suivi.attribuer("Alice", D(0.1, 0.1))
        self.assertNotIn("Alice", suivi.mettre_a_jour([D(0.9, 0.9)]))   # téléportation : non
        self.assertIn("Alice", suivi.mettre_a_jour([D(0.16, 0.1)]))     # perdue 1 fois : rayon plus grand
        self.assertIn("Alice", suivi.positions_connues())

    def test_oubli(self):
        suivi = Suivi(oubli=2)
        suivi.attribuer("Alice", D(0.1, 0.1))
        for _ in range(3):
            suivi.mettre_a_jour([])
        self.assertNotIn("Alice", suivi.positions_connues())


class TestPositionJoueur(unittest.TestCase):
    def test_saut_puis_lissage(self):
        p = PositionJoueur("Alice", taille_carte=100, vitesse=10)
        pos, etat = p.mettre_a_jour({"Alice": (0.5, 0.5)}, 0.0, 10.0, 0.02)
        self.assertEqual(pos, (50.0, 0.0, 50.0))   # première fois : directement
        self.assertEqual(etat, "vu")
        pos, _ = p.mettre_a_jour({"Alice": (0.6, 0.5)}, 0.0, 10.02, 0.02)
        self.assertGreater(pos[0], 50.0)
        self.assertLess(pos[0], 60.0)               # lissé, pas de saut
        for k in range(200):
            pos, _ = p.mettre_a_jour({"Alice": (0.6, 0.5)}, 0.0, 10.04 + 0.02 * k, 0.02)
        self.assertAlmostEqual(pos[0], 60.0, places=3)

    def test_absent_loin_de_tout(self):
        p = PositionJoueur("Alice", delai_absence=1.0)
        self.assertTrue(est_loin(p.mettre_a_jour({}, float("inf"), 0.0, 0.02)[0]))
        p.mettre_a_jour({"Alice": (0.5, 0.5)}, 0.0, 1.0, 0.02)
        pos, etat = p.mettre_a_jour({}, 0.1, 1.5, 0.02)       # perdu depuis peu : garde
        self.assertFalse(est_loin(pos))
        self.assertIn("perdu", etat)
        self.assertTrue(est_loin(p.mettre_a_jour({}, 0.1, 2.5, 0.02)[0]))
        # Message trop vieux (observateur figé) : loin de tout aussi
        self.assertTrue(est_loin(p.mettre_a_jour({"Alice": (0.5, 0.5)}, 5.0, 9.0, 0.02)[0]))

    def test_loin_pas_au_meme_endroit(self):
        """Morts / mode Silence : deux joueurs « loin » ne doivent pas s'entendre (Mumble : distance)."""
        a, b = PositionJoueur("Alice"), PositionJoueur("Bob")
        pa = a.mettre_a_jour({}, 0.0, 1.0, 0.02, loin={"alice", "bob"})[0]
        pb = b.mettre_a_jour({}, 0.0, 1.0, 0.02, loin={"alice", "bob"})[0]
        self.assertTrue(est_loin(pa) and est_loin(pb))
        self.assertGreater(math.dist(pa, pb), 40)
        self.assertEqual(position_loin(" alice "), position_loin("Alice"))   # toujours le même point

    def test_jamais_zero(self):
        """(0,0,0) = "pas de position" pour Mumble = entendu par tous : on ne doit jamais l'envoyer."""
        self.assertNotEqual(POSITION_LOIN, (0.0, 0.0, 0.0))

    def test_conversion(self):
        self.assertEqual(vers_metres(0.0, 0.0, 100), (0.0, 0.0, 100.0))   # haut-gauche = nord-ouest
        self.assertEqual(vers_metres(1.0, 1.0, 100), (100.0, 0.0, 0.0))   # bas-droite = sud-est


class TestReseau(unittest.TestCase):
    def test_diffusion_et_reconnexion(self):
        serveur = ServeurPositions(port=0, hote="127.0.0.1")
        client = ClientPositions("127.0.0.1", serveur.port, attente_reconnexion=0.1)
        try:
            self.assertTrue(attendre(lambda: serveur.nombre_clients() == 1))
            serveur.diffuser({"Alice": (0.25, 0.5), "Bob": (0.75, 0.125)})
            self.assertTrue(attendre(lambda: client.dernieres_positions()[0]))
            positions, age = client.dernieres_positions()
            self.assertEqual(positions, {"Alice": (0.25, 0.5), "Bob": (0.75, 0.125)})
            self.assertLess(age, 1.0)
            # L'observateur redémarre sur le même port : le joueur se reconnecte tout seul
            port = serveur.port
            serveur.fermer()
            self.assertTrue(attendre(lambda: not client.connecte))
            serveur = ServeurPositions(port=port, hote="127.0.0.1")
            self.assertTrue(attendre(lambda: serveur.nombre_clients() == 1, 5.0))
            serveur.diffuser({"Alice": (0.5, 0.5)})
            self.assertTrue(attendre(lambda: client.dernieres_positions()[0] == {"Alice": (0.5, 0.5)}))
        finally:
            client.fermer()
            serveur.fermer()

    def test_message_abime_ignore(self):
        client = ClientPositions.__new__(ClientPositions)
        client.positions, client.recu_a = {"x": (0, 0)}, 0.0
        import threading
        client.verrou = threading.Lock()
        client._lire(b"{pas du json")
        client._lire(b'{"positions": {"A": [1]}}')
        self.assertEqual(client.positions, {"x": (0, 0)})


@unittest.skipUnless(sys.platform == "win32", "MumbleLink : Windows seulement")
class TestOrientation(unittest.TestCase):
    def marcher(self, orientation, depart, pas, n, dt=0.02):
        x, z = depart
        for _ in range(n):
            x, z = x + pas[0], z + pas[1]
            devant = orientation.mettre_a_jour((x, 0.0, z), dt)
        return devant, (x, z)

    def test_suit_la_marche(self):
        o = Orientation()
        devant, _ = self.marcher(o, (50, 50), (0.05, 0.0), 200)   # vers l'est (+x)
        self.assertAlmostEqual(devant[0], 1.0, places=2)
        # Face à l'est, un joueur au nord est à GAUCHE : droite = haut x devant = (devant.z, 0, -devant.x)
        droite = (devant[2], 0.0, -devant[0])
        self.assertLess(droite[2], -0.99)   # la droite pointe vers le sud

    def test_immobile_et_tremblement(self):
        o = Orientation()
        devant, (x, z) = self.marcher(o, (50, 50), (0.05, 0.0), 200)
        for k in range(300):  # petit tremblement de la détection : ne doit pas faire tourner
            devant = o.mettre_a_jour((x + 0.4 * (-1) ** k, 0.0, z + 0.3 * (-1) ** (k // 2)), 0.02)
        self.assertGreater(devant[0], 0.99)

    def test_demi_tour_sans_nan(self):
        o = Orientation()
        _, depart = self.marcher(o, (50, 50), (0.0, 0.05), 200)   # vers le nord
        for n in (1, 3, 10, 400):
            devant, _ = self.marcher(o, depart, (0.0, -0.05), n)
            self.assertAlmostEqual(math.hypot(devant[0], devant[2]), 1.0, places=6)
        self.assertLess(devant[2], -0.99)                          # face au sud

    def test_loin_remet_au_nord(self):
        o = Orientation()
        self.marcher(o, (50, 50), (0.05, 0.0), 200)
        self.assertEqual(o.mettre_a_jour(position_loin('Alice'), 0.02), NORD)
        self.assertEqual(o.mettre_a_jour((10.0, 0.0, 10.0), 0.02), NORD)  # réapparition : pas de saut


class TestMumbleLink(unittest.TestCase):
    def test_structure_et_ecriture(self):
        self.assertEqual(ctypes.sizeof(LinkedMem), 5460)  # taille de la struct C officielle
        nom = f"MumbleLinkTest{time.time_ns()}"
        lien = MumbleLink("Alice", "partie|120", nom_memoire=nom)
        lecteur = mmap.mmap(-1, ctypes.sizeof(LinkedMem), tagname=nom)  # "Mumble"
        try:
            lien.ecrire((10.0, 0.0, 20.0))
            vue = LinkedMem.from_buffer_copy(lecteur)
            self.assertEqual(vue.uiVersion, 2)
            self.assertEqual(list(vue.fAvatarPosition), [10.0, 0.0, 20.0])
            self.assertEqual(list(vue.fCameraPosition), [10.0, 0.0, 20.0])
            self.assertEqual(list(vue.fAvatarTop), [0.0, 1.0, 0.0])
            self.assertEqual(vue.identity, "Alice")
            self.assertEqual(bytes(vue.context[:vue.context_len]), b"partie|120")
            lien.ecrire((10.5, 0.0, 20.0))
            self.assertEqual(LinkedMem.from_buffer_copy(lecteur).uiTick, vue.uiTick + 1)
            # Si Mumble remet la zone à zéro, on réécrit les infos
            ctypes.memset(ctypes.addressof(LinkedMem.from_buffer(lecteur)), 0, ctypes.sizeof(LinkedMem))
            lien.ecrire((11.0, 0.0, 20.0))
            vue = LinkedMem.from_buffer_copy(lecteur)
            self.assertEqual((vue.uiVersion, vue.identity), (2, "Alice"))
            self.assertEqual(bytes(vue.context[:vue.context_len]), b"partie|120")
            self.assertEqual(vue.uiTick, 1)  # reparti de 0
        finally:
            lien.fermer()
            self.assertEqual(LinkedMem.from_buffer_copy(lecteur).uiVersion, 0)
            lecteur.close()

    def test_limites(self):
        with self.assertRaises(ValueError):
            MumbleLink("x" * 300, "c", nom_memoire=f"T{time.time_ns()}")
        with self.assertRaises(ValueError):
            MumbleLink("x", "c" * 300, nom_memoire=f"T{time.time_ns()}")


if __name__ == "__main__":
    unittest.main()
