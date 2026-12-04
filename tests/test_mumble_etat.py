"""Le panneau sait si Mumble est lancé chez chaque joueur.

    python -m unittest discover tests -v
"""

import json
import socket
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from joueur import SurveillanceMumble, mumble_lance  # noqa: E402
from proximite.controle import Controle  # noqa: E402
from proximite.panneau import resumer_partie  # noqa: E402
from proximite.reseau import ClientPositions, ServeurPositions  # noqa: E402


def attendre(condition, delai=3.0):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.02)
    return False


class TestEtatMumbleReseau(unittest.TestCase):
    def setUp(self):
        self.serveur = ServeurPositions(0, "127.0.0.1")
        self.clients = []

    def tearDown(self):
        for c in self.clients:
            c.fermer()
        self.serveur.fermer()

    def client(self, **options):
        c = ClientPositions("127.0.0.1", self.serveur.port, attente_reconnexion=0.1, **options)
        self.clients.append(c)
        return c

    def test_etat_transmis_et_mis_a_jour(self):
        alice = self.client(nom="Alice")
        self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Alice": None}))
        alice.signaler_mumble(False)
        self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Alice": False}))
        alice.signaler_mumble(True)
        self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Alice": True}))

    def test_etat_connu_avant_la_connexion(self):
        bob = ClientPositions("127.0.0.1", 1, attente_reconnexion=0.1, nom="Bob")  # personne au port 1
        self.clients.append(bob)
        bob.signaler_mumble(True)   # pas connecté : retenu pour plus tard, sans erreur
        bob.adresse = ("127.0.0.1", self.serveur.port)
        self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Bob": True}))

    def test_messages_bizarres_ignores(self):
        brut = socket.create_connection(("127.0.0.1", self.serveur.port))
        try:
            brut.sendall(b'[1, 2]\n{"nom": "Zoe", "mumble": "oui"}\n"texte"\nnull\n')
            self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Zoe": None}))
            brut.sendall(json.dumps({"mumble": False}).encode() + b"\n")   # sans nom : garde Zoe
            self.assertTrue(attendre(lambda: self.serveur.etats_mumble() == {"Zoe": False}))
            self.assertEqual(self.serveur.nombre_clients(), 1)              # toujours connecté
        finally:
            brut.close()


class TestSurveillance(unittest.TestCase):
    def test_signale_les_changements(self):
        reponses = iter([True, False, False, True])
        recu = []

        class FauxClient:
            def signaler_mumble(self, etat):
                recu.append(etat)

        surveillance = SurveillanceMumble(FauxClient(), lambda: next(reponses, True), periode=0.01)
        self.assertTrue(attendre(lambda: len(recu) >= 4))
        surveillance.actif = False
        self.assertEqual(recu[:4], [True, False, False, True])

    @unittest.skipUnless(sys.platform == "win32", "Windows seulement")
    def test_detection_processus(self):
        self.assertTrue(mumble_lance("explorer.exe"))          # toujours là sous Windows
        self.assertFalse(mumble_lance("plorer.exe"))           # le nom entier, pas un morceau
        self.assertFalse(mumble_lance("nexistepas-1234.exe"))


class TestPanneauMumble(unittest.TestCase):
    def test_resume(self):
        controle = Controle(["Alice", "Bob", "Chloe"])
        etat = resumer_partie(controle, ["alice", "Bob"], {}, {}, "", mumble={"alice": False, "Bob": True})
        lignes = {l["nom"]: l["mumble"] for l in etat["liste"]}
        self.assertEqual(lignes, {"Alice": False, "Bob": True, "Chloe": None})


if __name__ == "__main__":
    unittest.main()
