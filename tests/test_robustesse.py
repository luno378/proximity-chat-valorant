"""Situations réelles qui faisaient planter ou se tromper le programme (toutes corrigées).

    python -m unittest discover tests -v
"""

import socket
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import proximite.config as config  # noqa: E402
from joueur import PositionJoueur  # noqa: E402
from proximite.detection import ModeleSol  # noqa: E402
from proximite.mumble_link import POSITION_LOIN, est_loin  # noqa: E402
from proximite.reseau import ClientPositions, ServeurPositions, nom_normalise  # noqa: E402
from proximite.suivi import Suivi  # noqa: E402
from proximite.voix import Lissage  # noqa: E402


@dataclass
class D:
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


class DossierConfigTemporaire(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.ancien = (config.DOSSIER_CONFIG, config.FICHIER_COULEURS, config.FICHIER_CALIBRATION)
        racine = Path(self.dossier.name)
        config.DOSSIER_CONFIG = racine
        config.FICHIER_COULEURS = racine / "couleurs.json"
        config.FICHIER_CALIBRATION = racine / "calibration.json"
        config._derniere_couleurs = (None, None)

    def tearDown(self):
        config.DOSSIER_CONFIG, config.FICHIER_COULEURS, config.FICHIER_CALIBRATION = self.ancien
        config._derniere_couleurs = (None, None)
        self.dossier.cleanup()


class TestFichiers(DossierConfigTemporaire):
    def test_couleurs_a_moitie_ecrites_garde_les_precedentes(self):
        config.sauver_couleurs({"vert": [(50, 70)]}, ["vert"])
        self.assertEqual(config.charger_couleurs(), ({"vert": [(50, 70)]}, ["vert"]))
        config.FICHIER_COULEURS.write_text('{"couleurs": {"rouge": [[0,8]', encoding="utf-8")
        self.assertEqual(config.charger_couleurs(), ({"vert": [(50, 70)]}, ["vert"]))  # pas de plantage

    def test_couleurs_mal_formees(self):
        for contenu in ('[]', '{"couleurs": {"rouge": "abc"}}', '{"couleurs": 5}', ''):
            with self.subTest(contenu=contenu):
                config.FICHIER_COULEURS.write_text(contenu, encoding="utf-8")
                config.charger_couleurs()  # ne doit pas lever d'exception

    def test_ecriture_atomique_ne_laisse_pas_de_fichier_provisoire(self):
        config.sauver_couleurs({"vert": [(50, 70)]}, ["vert"])
        self.assertEqual([p.name for p in Path(self.dossier.name).iterdir()], ["couleurs.json"])

    def test_calibration_abimee_message_clair(self):
        config.FICHIER_CALIBRATION.write_text("{abîmé", encoding="utf-8")
        with self.assertRaises(SystemExit) as erreur:
            config.zone_pour_map("ascent")
        self.assertIn("calibration", str(erreur.exception))

    def test_modele_de_sol_abime(self):
        chemin = Path(self.dossier.name) / "sol.npz"
        for contenu in (b"pas un npz", b"PK\x03\x04tronque", b""):
            with self.subTest(contenu=contenu):
                chemin.write_bytes(contenu)
                self.assertEqual(ModeleSol.charger(chemin, 50, 50).nombre, 0)

    def test_sauvegarde_modele_atomique(self):
        modele = ModeleSol(50, 50)
        modele.ajouter(np.full((50, 50, 3), 128, np.uint8))
        chemin = Path(self.dossier.name) / "sol.npz"
        modele.sauver(chemin)
        modele.sauver(chemin)  # remplace sans erreur
        self.assertEqual([p.name for p in Path(self.dossier.name).iterdir()], ["sol.npz"])
        self.assertEqual(ModeleSol.charger(chemin, 50, 50).nombre, 1)


class TestReseauRobuste(unittest.TestCase):
    def test_port_deja_pris_message_clair(self):
        premier = ServeurPositions(0, "127.0.0.1")
        try:
            with self.assertRaises(SystemExit) as erreur:
                ServeurPositions(premier.port, "127.0.0.1")
            self.assertIn("--port", str(erreur.exception))
        finally:
            premier.fermer()

    def test_valeurs_absurdes(self):
        client = ClientPositions.__new__(ClientPositions)
        client.verrou, client.positions, client.loin, client.recu_a = threading.Lock(), {}, set(), 0.0
        client._lire(b'{"positions": {"A": [NaN, 0.5], "B": [Infinity, 0], "C": [7, -3], "D": [0.2, 0.3]}}')
        self.assertEqual(client.positions, {"C": (1.0, 0.0), "D": (0.2, 0.3)})
        client._lire(b'{"positions": {}, "loin": 5}')  # "loin" mal formé : message ignoré
        self.assertEqual(client.positions, {"C": (1.0, 0.0), "D": (0.2, 0.3)})

    def test_noms_annonces_et_loin(self):
        serveur = ServeurPositions(0, "127.0.0.1")
        alice = ClientPositions("127.0.0.1", serveur.port, nom="Alice", attente_reconnexion=0.1)
        muet = ClientPositions("127.0.0.1", serveur.port, attente_reconnexion=0.1)  # ancien joueur.py
        try:
            self.assertTrue(attendre(lambda: sorted(map(str, serveur.noms_connectes())) == ["Alice", "None"]))
            serveur.diffuser({"Bob": (0.5, 0.5)}, loin={"Alice"})
            self.assertTrue(attendre(lambda: alice.dernier_message()[1] == {"Alice"}))
            alice.fermer()
            self.assertTrue(attendre(lambda: serveur.noms_connectes() == [None]))  # départ détecté
        finally:
            alice.fermer()
            muet.fermer()
            serveur.fermer()

    def test_joueur_bloque_ne_gele_pas_longtemps(self):
        serveur = ServeurPositions(0, "127.0.0.1")
        bon = ClientPositions("127.0.0.1", serveur.port, attente_reconnexion=0.1)
        bloque = socket.create_connection(("127.0.0.1", serveur.port))
        bloque.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        try:
            self.assertTrue(attendre(lambda: serveur.nombre_clients() == 2))
            gros = {f"J{i}": (0.5, 0.5) for i in range(500)}
            pire = 0.0
            for _ in range(300):
                debut = time.perf_counter()
                serveur.diffuser(gros)
                pire = max(pire, time.perf_counter() - debut)
                if serveur.nombre_clients() == 1:
                    break
            self.assertEqual(serveur.nombre_clients(), 1)      # le bloqué a été retiré
            self.assertLess(pire, 1.0)                         # gel limité
            serveur.diffuser({"Alice": (0.3, 0.3)})
            self.assertTrue(attendre(lambda: bon.dernieres_positions()[0] == {"Alice": (0.3, 0.3)}))
        finally:
            bloque.close()
            bon.fermer()
            serveur.fermer()


class TestNomsEtSuivi(unittest.TestCase):
    def test_nom_tape_differemment(self):
        for tape in ("alice", " Alice ", "ALICE", "Alice"):
            with self.subTest(tape=tape):
                p = PositionJoueur(tape)
                self.assertEqual(p.mettre_a_jour({"Alice": (0.5, 0.5)}, 0.0, 1.0, 0.02)[1], "vu")
        self.assertEqual(nom_normalise("  Jean   Paul "), "jean paul")

    def test_mis_a_l_ecart_immediatement(self):
        p = PositionJoueur("Alice")
        p.mettre_a_jour({"Alice": (0.5, 0.5)}, 0.0, 1.0, 0.02)
        pos, etat = p.mettre_a_jour({"Alice": (0.5, 0.5)}, 0.0, 1.1, 0.02, loin={"alice"})
        self.assertTrue(est_loin(pos))
        self.assertIn("écart", etat)
        # De retour dans la partie : position directe, sans glisser depuis "loin"
        pos, _ = p.mettre_a_jour({"Alice": (0.25, 0.5)}, 0.0, 1.2, 0.02)
        self.assertEqual(pos[0], 0.25 * 120)

    def test_meme_icone_deux_noms(self):
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.5, 0.5))
        suivi.attribuer("Bob", D(0.5, 0.5))
        # Alice n'est pas effacée : « perdue », elle sera retrouvée ailleurs à son portrait
        self.assertGreater(suivi.pistes["Alice"].absences, suivi.oubli)
        self.assertEqual(list(suivi.positions_estimees()), ["Bob"])
        suivi.attribuer("Alice", D(0.2, 0.2))  # une autre icône : les deux coexistent
        self.assertEqual(sorted(suivi.pistes), ["Alice", "Bob"])

    def test_superposes_puis_separes(self):
        suivi = Suivi()
        suivi.attribuer("Alice", D(0.40, 0.5))
        suivi.attribuer("Bob", D(0.60, 0.5))
        for k in range(10):
            suivi.mettre_a_jour([D(0.40 + 0.01 * k, 0.5), D(0.60 - 0.01 * k, 0.5)])
        for _ in range(5):
            suivi.mettre_a_jour([D(0.5, 0.5)])
        for k in range(1, 8):
            vus = suivi.mettre_a_jour([D(0.5 - 0.02 * k, 0.5), D(0.5 + 0.02 * k, 0.5)])
        self.assertLess(vus["Alice"][0], 0.5)
        self.assertGreater(vus["Bob"][0], 0.5)

    def test_lissage_teleportation(self):
        lisse = Lissage(force=0.6)
        lisse.mettre_a_jour({"A": (0.1, 0.1)})
        self.assertEqual(lisse.mettre_a_jour({"A": (0.9, 0.9)})["A"], (0.9, 0.9))


if __name__ == "__main__":
    unittest.main()
