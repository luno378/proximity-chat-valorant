"""Agents choisis dans le panneau (« Luno joue Skye ») : reconnus sur la carte à l'icône de l'agent."""

import http.client
import json
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from proximite.agents import empreinte_agent, fichier_icone, liste_agents  # noqa: E402
from proximite.controle import Controle  # noqa: E402
from proximite.grande_carte import empreinte_portrait  # noqa: E402
from proximite.panneau import Panneau  # noqa: E402
from proximite.suivi import Suivi, ecart_portraits  # noqa: E402

DONNEES = Path(__file__).resolve().parent / "donnees"
# Deux icônes découpées dans une vraie partie (grande carte de Breeze) : centre et rayon du cercle
VRAIES = {"skye": (24.5, 23.5, 9.4), "gekko": (23.5, 24.5, 11.0)}


def vraie_icone(agent):
    image = cv2.imdecode(np.fromfile(str(DONNEES / f"icone_{agent}.png"), np.uint8), cv2.IMREAD_COLOR)
    return empreinte_portrait(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), *VRAIES[agent])


@dataclass
class D:
    nx: float
    ny: float
    couleur: str
    direction: float | None = None
    portrait: object = None


class TestIcones(unittest.TestCase):
    def test_liste(self):
        agents = liste_agents()
        self.assertGreaterEqual(len(agents), 25)
        self.assertEqual((agents["skye"], agents["kayo"]), ("Skye", "KAY/O"))
        self.assertIsNotNone(empreinte_agent("skye"))

    def test_pas_n_importe_quel_fichier(self):
        for mauvais in ("../config/calibration", "..\\agents", "skye.png", "", "agents"):
            self.assertIsNone(fichier_icone(mauvais))
            self.assertIsNone(empreinte_agent(mauvais))

    @unittest.skipUnless((DONNEES / "icone_skye.png").exists(), "icônes de test absentes")
    def test_reconnait_les_vrais_agents_parmi_tous(self):
        for vrai in VRAIES:
            with self.subTest(agent=vrai):
                ecarts = sorted((ecart_portraits(vraie_icone(vrai), empreinte_agent(a)), a) for a in liste_agents())
                self.assertEqual(ecarts[0][1], vrai)
                self.assertLess(ecarts[0][0], 0.40)                 # reconnu
                self.assertGreater(ecarts[1][0] - ecarts[0][0], 0.08)   # nettement


class Tetes:
    """Portraits « vus » proches de l'icône de l'agent (comme sur la vraie carte)."""

    def __init__(self, graine=5):
        self.rng = np.random.default_rng(graine)

    def __call__(self, agent):
        return 0.85 * empreinte_agent(agent) + 0.15 * self.rng.dirichlet(np.full(108, 0.3))


class TestSuiviAvecAgents(unittest.TestCase):
    def setUp(self):
        self.tete = Tetes()
        self.suivi = Suivi()
        for nom, agent in (("Luno", "skye"), ("Mael", "jett"), ("Star", "sova")):
            self.suivi.definir_agent(nom, empreinte_agent(agent))
        self.icone = lambda agent, x, y, c="cyan": D(x, y, c, portrait=self.tete(agent))

    def test_place_tout_seul(self):
        for _ in range(6):
            vus = self.suivi.mettre_a_jour([self.icone("skye", 0.3, 0.3), self.icone("jett", 0.6, 0.6),
                                            self.icone("reyna", 0.8, 0.2)])   # Reyna : personne
        self.assertEqual(vus, {"Luno": (0.3, 0.3), "Mael": (0.6, 0.6)})
        self.assertTrue(self.suivi.pistes["Luno"].fixe)

    def test_message_de_placement(self):
        places = []
        for _ in range(4):
            self.suivi.mettre_a_jour([self.icone("sova", 0.5, 0.5, "rouge")])
            places += self.suivi.places_seuls
        self.assertEqual(places, ["Star"])

    def test_mauvais_clic_ne_brouille_pas_la_reference(self):
        # L'organisateur place Luno (Skye) sur l'icône de Jett par erreur
        self.suivi.attribuer("Luno", self.icone("jett", 0.6, 0.6))
        self.assertLess(ecart_portraits(self.suivi.pistes["Luno"].portrait, empreinte_agent("skye")), 0.01)
        # Le portrait vu pendant la partie ne change pas sa référence
        for _ in range(20):
            self.suivi.mettre_a_jour([self.icone("jett", 0.6, 0.6)])
        self.assertLess(ecart_portraits(self.suivi.pistes["Luno"].portrait, empreinte_agent("skye")), 0.01)

    def test_colles_puis_separes_les_bons_noms(self):
        self.suivi.attribuer("Luno", self.icone("skye", 0.40, 0.50))
        self.suivi.attribuer("Mael", self.icone("jett", 0.46, 0.50))
        # Ils se rapprochent, se croisent (une seule icône visible), puis repartent chacun de l'autre côté
        for k in range(6):
            self.suivi.mettre_a_jour([self.icone("skye", 0.40 + 0.01 * k, 0.50), self.icone("jett", 0.46 - 0.01 * k, 0.50)])
        for _ in range(3):
            self.suivi.mettre_a_jour([self.icone("skye", 0.43, 0.50)])
        for k in range(12):
            vus = self.suivi.mettre_a_jour([self.icone("skye", 0.46 + 0.01 * k, 0.50),
                                            self.icone("jett", 0.40 - 0.01 * k, 0.50)])
        self.assertEqual(vus["Luno"][0], 0.46 + 0.01 * 11)
        self.assertEqual(vus["Mael"][0], 0.40 - 0.01 * 11)

    def test_oublier_l_agent(self):
        self.suivi.definir_agent("Star", None)
        for _ in range(5):
            vus = self.suivi.mettre_a_jour([self.icone("sova", 0.5, 0.5)])
        self.assertNotIn("Star", vus)


class TestControleEtPanneau(unittest.TestCase):
    def setUp(self):
        self.controle = Controle(["Luno", "Mael"])
        self.suivi = Suivi()

    def test_commande_agent(self):
        self.assertIsNone(self.controle.envoyer({"action": "agent", "nom": "luno", "agent": "skye"}))
        self.assertIsNotNone(self.controle.envoyer({"action": "agent", "nom": "Luno", "agent": "../x"}))
        self.assertIsNotNone(self.controle.envoyer({"action": "agent", "nom": "Inconnu", "agent": "skye"}))
        self.assertEqual(self.controle.traiter(self.suivi, []), ["Luno joue Skye"])
        self.assertEqual(self.controle.instantane()["agents"], {"Luno": "skye"})
        self.assertIn("Luno", self.suivi.agents)
        self.controle.envoyer({"action": "agent", "nom": "Luno", "agent": None})
        self.controle.traiter(self.suivi, [])
        self.assertEqual((self.controle.instantane()["agents"], self.suivi.agents), ({}, {}))
        self.controle.envoyer({"action": "agent", "nom": "Mael", "agent": "jett"})
        self.controle.envoyer({"action": "supprimer", "nom": "Mael"})
        self.controle.traiter(self.suivi, [])
        self.assertEqual(self.controle.instantane()["agents"], {})

    def test_panneau_sert_les_icones(self):
        panneau = Panneau(self.controle, 0)
        try:
            def get(chemin):
                c = http.client.HTTPConnection("127.0.0.1", panneau.port, timeout=5)
                c.request("GET", chemin)
                r = c.getresponse()
                resultat = r.status, r.getheader("Content-Type"), r.read()
                c.close()
                return resultat
            code, _, corps = get("/agents.json")
            self.assertEqual((code, json.loads(corps)["skye"]), (200, "Skye"))
            code, type_, corps = get("/agents/skye.png")
            self.assertEqual((code, type_, corps[:4]), (200, "image/png", b"\x89PNG"))
            for mauvais in ("/agents/..%2Fagents.png", "/agents/../config/turn.png", "/agents/inconnu.png"):
                self.assertEqual(get(mauvais)[0], 404, mauvais)
            self.assertIn(b"agents-lignes", get("/")[2])
        finally:
            panneau.fermer()


if __name__ == "__main__":
    unittest.main()
