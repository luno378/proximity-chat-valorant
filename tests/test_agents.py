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


class TestSpikeSurLePortrait(unittest.TestCase):
    """Le porteur du spike : l'icône jaune du spike est dessinée sur son portrait."""

    @unittest.skipUnless((DONNEES / "icone_clove_spike.png").exists(), "icône de test absente")
    def test_le_spike_ne_cache_plus_l_agent(self):
        # Vraie capture : maxwellcat (Clove) porte le spike, qui est dessiné sur son portrait
        from proximite.grande_carte import masque_spike
        vignette = cv2.imdecode(np.fromfile(str(DONNEES / "icone_clove_spike.png"), np.uint8), cv2.IMREAD_COLOR)
        carte = np.full((695, 730, 3), 90, np.uint8)   # posée sur une image à la taille de la carte
        carte[300:360, 300:360] = vignette
        hsv = cv2.cvtColor(carte, cv2.COLOR_BGR2HSV)
        x, y, r = 329.5, 330.5, 13.2
        brut = ecart_portraits(empreinte_portrait(hsv, x, y, r), empreinte_agent("clove"))
        sans_spike = ecart_portraits(empreinte_portrait(hsv, x, y, r, masque_spike(hsv)), empreinte_agent("clove"))
        self.assertGreater(brut, 0.6)        # avant : « ce n'est pas Clove »
        self.assertLess(sans_spike, 0.6)     # sans le spike : plus rejetée

    def test_portrait_presque_tout_cache(self):
        hsv = np.zeros((40, 40, 3), np.uint8)
        self.assertIsNone(empreinte_portrait(hsv, 20, 20, 10, np.ones((40, 40), np.uint8)))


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
        places, vus = [], []
        for _ in range(10):   # au spawn, loin du milieu de la carte
            vus.append("Star" in self.suivi.mettre_a_jour([self.icone("sova", 0.85, 0.15, "rouge")]))
            places += self.suivi.places_seuls
        self.assertEqual(places, ["Star"])
        premiere = vus.index(True)
        self.assertTrue(all(vus[premiere:]), vus)   # et il reste vu ensuite (pas de « saut » depuis le milieu)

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

    def test_colle_sur_la_mauvaise_icone_puis_remis(self):
        # Luno (Skye) est sur une icône sans tête lisible (le spike posé par terre) qui ne bouge
        # pas, pendant que sa vraie icône est ailleurs : il est remis dessus en moins d'une seconde
        self.suivi.attribuer("Luno", self.icone("skye", 0.47, 0.87))
        spike_par_terre = D(0.47, 0.87, "jaune", portrait=None)
        corriges = []
        for k in range(6):
            vus = self.suivi.mettre_a_jour([spike_par_terre, self.icone("skye", 0.60, 0.79)])
            corriges += self.suivi.corriges
        self.assertEqual(vus.get("Luno"), (0.60, 0.79))
        self.assertEqual(corriges, ["Luno"])

    def test_pas_de_correction_si_c_est_bien_lui(self):
        self.suivi.attribuer("Luno", self.icone("skye", 0.30, 0.30))
        for _ in range(6):   # une autre Skye (l'autre équipe) ailleurs : Luno ne bouge pas
            vus = self.suivi.mettre_a_jour([self.icone("skye", 0.30, 0.30), self.icone("skye", 0.70, 0.70, "rouge")])
        self.assertEqual(vus.get("Luno"), (0.30, 0.30))

    def test_agents_qui_se_ressemblent(self):
        # Jett et Clove ont des couleurs proches (0,46). Star (Jett) a disparu une seconde ;
        # l'icône de Nagisa (Clove) passe là où on l'a vue : Star ne la prend pas
        self.suivi.definir_agent("Nagisa", empreinte_agent("clove"))
        self.suivi.attribuer("Mael", self.icone("jett", 0.50, 0.50))
        self.suivi.attribuer("Nagisa", self.icone("clove", 0.80, 0.80))
        for _ in range(3):
            self.suivi.mettre_a_jour([self.icone("clove", 0.80, 0.80)])   # Mael caché quelque part
        for k in range(10):
            vus = self.suivi.mettre_a_jour([self.icone("clove", 0.52 + 0.001 * k, 0.50)])
            self.assertNotIn("Mael", vus)
        self.assertIn("Nagisa", vus)

    def test_pas_sur_l_icone_d_un_joueur_hors_salon(self):
        # Vu en vraie partie : Luno (Skye) disparaît, un Gekko (pas dans le salon, même couleur)
        # passe là où on l'a vu. Avant, Luno le prenait (0,49 < 0,6) ; plus maintenant
        self.suivi.attribuer("Luno", self.icone("skye", 0.50, 0.50))
        self.suivi.mettre_a_jour([])
        for k in range(10):
            vus = self.suivi.mettre_a_jour([self.icone("gekko", 0.51 + 0.002 * k, 0.50)])
            self.assertNotIn("Luno", vus)
        vus = self.suivi.mettre_a_jour([self.icone("gekko", 0.53, 0.50), self.icone("skye", 0.50, 0.52)])
        self.assertEqual(vus.get("Luno"), (0.50, 0.52))   # sa vraie icône revient : retrouvé

    def test_oublier_l_agent(self):
        self.suivi.definir_agent("Star", None)
        for _ in range(5):
            vus = self.suivi.mettre_a_jour([self.icone("sova", 0.5, 0.5)])
        self.assertNotIn("Star", vus)


class TestZoneDeLaCarte(unittest.TestCase):
    """La zone de la carte vient de l'image de référence : elle ne rétrécit plus (bug de la partie
    du 5 décembre : 14 % de la carte, les joueurs au spawn étaient jetés)."""

    def test_zone_couvre_toute_la_carte(self):
        from proximite.capture import lire_image
        from proximite.config import fichier_reference, zone_pour_map
        from proximite.grande_carte import zone_depuis_reference
        reference = fichier_reference("breeze")
        if not reference.exists():
            self.skipTest("pas de référence pour Breeze")
        zone = zone_pour_map("breeze")
        z = zone_depuis_reference(lire_image(reference), zone["largeur"], zone["hauteur"])
        self.assertGreater(z.mean(), 0.5)
        h, l = z.shape
        for nx, ny in ((0.58, 0.10), (0.60, 0.12), (0.45, 0.85), (0.10, 0.25), (0.85, 0.45)):   # spawns, sites
            self.assertTrue(z[int(ny * h), int(nx * l)], (nx, ny))
        self.assertIsNone(zone_depuis_reference(np.zeros((0, 0, 3), np.uint8), 10, 10))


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
